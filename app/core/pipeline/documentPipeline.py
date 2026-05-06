from app.core.detect.documentProfiler import DocumentProfiler
from app.core.extract.currencyExtractor import CurrencyExtractor
from app.core.extract.dateExtractor import DateExtractor
from app.core.extract.itemLineCandidateExtractor import ItemLineCandidateExtractor
from app.core.extract.itemLinePreparser import ItemLinePreparser
from app.core.extract.totalExtractor import TotalExtractor
from app.core.extract.vendorExtractor import VendorExtractor
from app.core.llm.llmEnricher import LlmEnricher
from app.core.llm.llmFactory import buildLlmClient
from app.core.models.pipelineContext import PipelineContext
from app.core.models.pipelineModels import DeterministicExtraction
from app.core.models.pipelineModels import OcrResult
from app.core.models.pipelineModels import ParsedDocument
from app.core.models.pipelineModels import ParsedItem
from app.core.normalize.textNormalizer import TextNormalizer


class DocumentPipeline:
    def __init__(
        self,
        llmEnricher: LlmEnricher | None = None,
        llmEnabled: bool | None = None,
    ) -> None:
        self.textNormalizer = TextNormalizer()
        self.documentProfiler = DocumentProfiler()
        self.dateExtractor = DateExtractor()
        self.currencyExtractor = CurrencyExtractor()
        self.totalExtractor = TotalExtractor()
        self.vendorExtractor = VendorExtractor()
        self.itemLineCandidateExtractor = ItemLineCandidateExtractor()
        self.itemLinePreparser = ItemLinePreparser()
        self.llmEnabled = llmEnabled
        self.llmEnricher = llmEnricher or LlmEnricher(
            buildLlmClient(),
        )

    def parse(
        self,
        ocrResult: OcrResult,
        allowedCategories: list[str] | None = None,
        documentId: str | None = None,
        sourceFileName: str | None = None,
    ) -> PipelineContext:
        context = PipelineContext(
            documentId=documentId,
            sourceFileName=sourceFileName,
            ocrResult=ocrResult,
            allowedCategories=[] if allowedCategories is None else list(allowedCategories),
            deterministicExtraction=DeterministicExtraction(),
            shouldUseLlm=False,
        )

        context.normalizedDocument = self.textNormalizer.normalize(
            ocrResult,
        )
        context.notes.append(
            "normalized document",
        )

        (
            context.deterministicExtraction.documentTypeCandidate,
            context.deterministicExtraction.documentTypeConfidence,
        ) = self.documentProfiler.profile(
            context.normalizedDocument,
        )
        context.notes.append(
            "profiled document type",
        )

        (
            context.deterministicExtraction.issueDate,
            context.deterministicExtraction.issueDateConfidence,
        ) = self.dateExtractor.extract(
            context.normalizedDocument,
        )
        context.notes.append(
            "extracted issue date",
        )

        (
            context.deterministicExtraction.currency,
            context.deterministicExtraction.currencyConfidence,
        ) = self.currencyExtractor.extract(
            context.normalizedDocument,
        )
        context.notes.append(
            "extracted currency",
        )

        (
            context.deterministicExtraction.totalGross,
            context.deterministicExtraction.totalGrossConfidence,
        ) = self.totalExtractor.extract(
            context.normalizedDocument,
        )
        context.notes.append(
            "extracted total",
        )

        vendorName: str | None = None

        if context.normalizedDocument is not None:
            (
                vendorName,
                _,
            ) = self.vendorExtractor.extract(
                context.normalizedDocument,
            )
        if vendorName is not None:
            context.notes.append(
                "extracted vendor",
            )

        if context.normalizedDocument is not None:
            context.candidateItemLines = self.itemLineCandidateExtractor.extract(
                context.normalizedDocument.cleanedLines,
            )
        if context.candidateItemLines:
            context.notes.append(
                "collected candidate item lines",
            )
            context.candidateItems = self.itemLinePreparser.preparse(
                context.candidateItemLines,
            )
            if context.candidateItems:
                context.notes.append(
                    "preparsed candidate items",
                )
                self._appendReceiptCandidateDiagnostics(
                    context,
                )

        # VendorExtractor is only a fallback source; stable fields remain deterministic.
        context.parsedDocument = ParsedDocument(
            documentType=context.deterministicExtraction.documentTypeCandidate,
            issueDate=context.deterministicExtraction.issueDate,
            vendorName=vendorName,
            currency=context.deterministicExtraction.currency,
            totalGross=context.deterministicExtraction.totalGross,
            items=[],
        )

        shouldAttemptLlm = (
            (
                True
                if self.llmEnabled is None
                else self.llmEnabled
            )
            and
            self.llmEnricher is not None
            and
            context.normalizedDocument is not None
            and
            (
                bool(
                    context.candidateItems,
                )
                or bool(
                    context.candidateItemLines,
                )
            )
        )

        if shouldAttemptLlm:
            context.shouldUseLlm = True

            try:
                llmResult = self.llmEnricher.enrich(
                    context,
                )
            except Exception as err:
                context.llmRawResponse = getattr(
                    self.llmEnricher,
                    "lastRawResponse",
                    None,
                )
                context.parsedDocument.items = []
                errorMessage = str(
                    err,
                ).strip()
                context.notes.append(
                    (
                        f"llm enrichment failed: {errorMessage}"
                        if errorMessage
                        else "llm enrichment failed"
                    ),
                )
            else:
                context.llmRawResponse = llmResult.get(
                    "llmRawResponse",
                )
                llmVendorName = llmResult.get(
                    "vendorName",
                )
                llmItems = llmResult.get(
                    "items",
                )

                # The LLM may refine vendorName, but only with an explicit non-null value.
                if llmVendorName is not None:
                    context.parsedDocument.vendorName = llmVendorName
                if isinstance(
                    llmItems,
                    list,
                ):
                    context.parsedDocument.items = [
                        item
                        if isinstance(
                            item,
                            ParsedItem,
                        )
                        else ParsedItem.model_validate(
                            item,
                        )
                        for item in llmItems
                    ]

                context.notes.append(
                    "llm enrichment applied",
                )

        return context

    def _appendReceiptCandidateDiagnostics(
        self,
        context: PipelineContext,
    ) -> None:
        if (
            context.deterministicExtraction is None
            or context.deterministicExtraction.documentTypeCandidate != "receipt"
        ):
            return

        context.notes.append(
            f"ocr debug: candidate item lines selected = {len(context.candidateItemLines)}",
        )
        for candidate in context.candidateItems:
            rawLine = candidate.get(
                "rawLine",
            )
            numericTokens = candidate.get(
                "numericTokens",
            )
            selectedAmount = candidate.get(
                "amountCandidate",
            )
            selectedReason = candidate.get(
                "selectedAmountReason",
            )
            if (
                not isinstance(
                    rawLine,
                    str,
                )
                or not isinstance(
                    numericTokens,
                    str,
                )
                or not isinstance(
                    selectedAmount,
                    str,
                )
                or not isinstance(
                    selectedReason,
                    str,
                )
            ):
                continue

            context.notes.append(
                "ocr debug: "
                f"line='{rawLine}' "
                f"numericTokens=[{numericTokens}] "
                f"selectedAmount={selectedAmount} "
                f"reason={selectedReason}"
            )
