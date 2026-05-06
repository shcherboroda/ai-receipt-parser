import re
import json

from app.core.detect.documentProfiler import DocumentProfiler
from app.core.extract.currencyExtractor import CurrencyExtractor
from app.core.extract.dateExtractor import DateExtractor
from app.core.extract.totalExtractor import TotalExtractor
from app.core.extract.vendorExtractor import VendorExtractor
from app.core.llm.itemCategoryAssigner import ItemCategoryAssigner
from app.core.llm.categorySemantics import ALLOWED_RENOVATION_CATEGORIES
from app.core.llm.categorySemantics import buildAllowedRenovationCategoriesJson
from app.core.llm.categorySemantics import buildRenovationCategoryExamplesJson
from app.core.llm.categorySemantics import buildRenovationCategoryGuidance
from app.core.llm.llmFactory import buildLlmClient
from app.core.models.pipelineContext import PipelineContext
from app.core.models.pipelineModels import DeterministicExtraction
from app.core.models.pipelineModels import OcrResult
from app.core.models.pipelineModels import ParsedDocument
from app.core.models.pipelineModels import ParsedItem
from app.core.normalize.textNormalizer import TextNormalizer

_STOP_MARKERS = {
    "razem",
    "suma",
    "do zapłaty",
    "do zaplaty",
    "wartość netto",
    "wartosc netto",
    "wartość brutto",
    "wartosc brutto",
    "sprzedawca",
    "nabywca",
}
_HEADER_MARKERS = {
    "lp",
    "pozycje",
    "nazwa",
    "ilość",
    "ilosc",
    "jm",
    "cena",
}
_KSEF_CATEGORIZATION_PROMPT_VERSION = "v4"


class StructuredInvoiceParser:
    def __init__(
        self,
        categoryAssigner: ItemCategoryAssigner | None = None,
    ) -> None:
        self.textNormalizer = TextNormalizer()
        self.documentProfiler = DocumentProfiler()
        self.dateExtractor = DateExtractor()
        self.currencyExtractor = CurrencyExtractor()
        self.totalExtractor = TotalExtractor()
        self.vendorExtractor = VendorExtractor()
        if categoryAssigner is not None:
            self.categoryAssigner = categoryAssigner
        else:
            try:
                self.categoryAssigner = ItemCategoryAssigner(
                    buildLlmClient(),
                )
            except Exception:
                self.categoryAssigner = None

    def canParse(
        self,
        ocrResult: OcrResult,
    ) -> bool:
        rawText = ocrResult.rawText.lower()
        return (
            "faktura" in rawText
            and "pozycje" in rawText
        )

    def parse(
        self,
        ocrResult: OcrResult,
        sourceFileName: str | None,
        allowedCategories: list[str],
    ) -> PipelineContext:
        context = PipelineContext(
            sourceFileName=sourceFileName,
            ocrResult=ocrResult,
            allowedCategories=list(allowedCategories),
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
        (
            context.deterministicExtraction.issueDate,
            context.deterministicExtraction.issueDateConfidence,
        ) = self.dateExtractor.extract(
            context.normalizedDocument,
        )
        (
            context.deterministicExtraction.currency,
            context.deterministicExtraction.currencyConfidence,
        ) = self.currencyExtractor.extract(
            context.normalizedDocument,
        )
        (
            context.deterministicExtraction.totalGross,
            context.deterministicExtraction.totalGrossConfidence,
        ) = self.totalExtractor.extract(
            context.normalizedDocument,
        )
        vendorName, _ = self.vendorExtractor.extract(
            context.normalizedDocument,
        )

        parsedItems = self._extractItemsFromPozycjeTable(
            ocrResult.lines,
        )
        parsedItems, categorizationApplied, categorizationDiagnostic = self._categorizeParsedItems(
            parsedItems,
        )
        context.notes.append(
            "structured invoice parsed",
        )
        if categorizationApplied:
            context.notes.append(
                "llm categorization applied",
            )
        else:
            context.notes.append(
                "llm categorization fallback",
            )
        context.notes.append(
            categorizationDiagnostic,
        )
        context.notes.append(
            f"categorizationPromptVersion: {_KSEF_CATEGORIZATION_PROMPT_VERSION}",
        )

        context.parsedDocument = ParsedDocument(
            documentType="invoice",
            issueDate=context.deterministicExtraction.issueDate,
            vendorName=vendorName,
            currency=context.deterministicExtraction.currency,
            totalGross=context.deterministicExtraction.totalGross,
            items=parsedItems,
        )
        return context

    def _categorizeParsedItems(
        self,
        items: list[ParsedItem],
    ) -> tuple[list[ParsedItem], bool, str]:
        fallbackItems = [
            item.model_copy(
                update={
                    "category": "inne",
                },
            )
            for item in items
        ]
        if not items:
            return fallbackItems, False, "llm categorization skipped: no items"
        if (
            self.categoryAssigner is None
            or not hasattr(
                self.categoryAssigner,
                "llmClient",
            )
        ):
            return fallbackItems, False, "llm categorization fallback: llm unavailable"

        prompt = self._buildKsefCategorizationPrompt(
            items,
        )
        try:
            rawResponse = self.categoryAssigner.llmClient.generate(
                prompt,
            )
        except Exception as err:
            return (
                fallbackItems,
                False,
                f"llm categorization fallback: {str(err).strip() or 'request failed'}",
            )

        self.categoryAssigner.lastRawResponse = rawResponse
        try:
            parsed = json.loads(
                rawResponse,
            )
        except json.JSONDecodeError:
            return fallbackItems, False, "llm categorization fallback: invalid json"

        if not isinstance(
            parsed,
            list,
        ):
            return fallbackItems, False, "llm categorization fallback: response is not an array"

        resolvedCategories = {
            index: "inne"
            for index in range(
                len(items),
            )
        }
        seenIndexes: set[int] = set()
        for rawItem in parsed:
            if not isinstance(
                rawItem,
                dict,
            ):
                continue

            index = rawItem.get(
                "index",
            )
            category = rawItem.get(
                "category",
            )
            if not isinstance(
                index,
                int,
            ) or index not in resolvedCategories:
                continue
            if not isinstance(
                category,
                str,
            ):
                continue

            normalizedCategory = category.strip().lower()
            if normalizedCategory not in ALLOWED_RENOVATION_CATEGORIES:
                continue

            resolvedCategories[index] = normalizedCategory
            seenIndexes.add(
                index,
            )

        categorizedItems = [
            item.model_copy(
                update={
                    "category": resolvedCategories.get(
                        index,
                        "inne",
                    ),
                },
            )
            for index, item in enumerate(
                items,
            )
        ]
        if len(
            seenIndexes,
        ) != len(items):
            return categorizedItems, False, "llm categorization fallback: partial response"

        return categorizedItems, True, "llm categorization applied: success"

    def _buildKsefCategorizationPrompt(
        self,
        items: list[ParsedItem],
    ) -> str:
        payload = [
            {
                "index": index,
                "name": item.name,
            }
            for index, item in enumerate(
                items,
            )
        ]
        return (
            f"Wersja promptu kategoryzacji KSeF: {_KSEF_CATEGORIZATION_PROMPT_VERSION}. "
            "Klasyfikujesz pozycje z faktury KSeF dotyczącej remontu mieszkania lub wykończenia wnętrz. "
            "Przypisz każdej pozycji dokładnie jedną kategorię z dozwolonej listy. "
            "Zwróć WYŁĄCZNIE poprawną tablicę JSON. "
            'Każdy element tablicy musi mieć postać {"index": 0, "category": "inne"}. '
            "Nie dodawaj markdown, komentarzy ani dodatkowych kluczy. "
            "Używaj wyłącznie tych kategorii: "
            f"{buildAllowedRenovationCategoriesJson()}. "
            "Zachowaj każdy wejściowy index bez zmian. "
            f"{buildRenovationCategoryGuidance()}"
            "Zwracaj wyłącznie dozwolone kategorie. "
            "Przykłady:\n"
            f"{buildRenovationCategoryExamplesJson()}\n"
            "Wejście:\n"
            f"{json.dumps(payload, ensure_ascii=False)}"
        )

    def _extractItemsFromPozycjeTable(
        self,
        lines: list[str],
    ) -> list[ParsedItem]:
        itemBlocks = self._extractItemBlocksFromPozycjeTable(
            lines,
        )
        parsedItems: list[ParsedItem] = []

        for itemBlock in itemBlocks:
            parsedItem = self._parseItemBlock(
                itemBlock,
            )
            if parsedItem is not None:
                parsedItems.append(
                    parsedItem,
                )

        return parsedItems

    def _extractItemBlocksFromPozycjeTable(
        self,
        lines: list[str],
    ) -> list[list[str]]:
        itemSectionLines = self._extractItemSectionLines(
            lines,
        )
        itemBlocks: list[list[str]] = []
        currentBlock: list[str] = []

        for line in itemSectionLines:
            if self._isItemStartLine(
                line,
            ):
                if currentBlock:
                    itemBlocks.append(
                        currentBlock,
                    )
                currentBlock = [line]
                continue

            if currentBlock:
                currentBlock.append(
                    line,
                )

        if currentBlock:
            itemBlocks.append(
                currentBlock,
            )

        return itemBlocks

    def _extractItemSectionLines(
        self,
        lines: list[str],
    ) -> list[str]:
        inItemsSection = False
        itemSectionLines: list[str] = []

        for line in lines:
            normalizedLine = line.strip()
            loweredLine = normalizedLine.lower()
            if not normalizedLine:
                continue

            if "pozycje" in loweredLine:
                inItemsSection = True
                continue

            if not inItemsSection:
                continue

            if any(
                marker in loweredLine
                for marker in _STOP_MARKERS
            ):
                break
            if any(
                marker in loweredLine
                for marker in _HEADER_MARKERS
            ):
                continue

            itemSectionLines.append(
                normalizedLine,
            )

        return itemSectionLines

    def _parseItemBlock(
        self,
        blockLines: list[str],
    ) -> ParsedItem | None:
        if not blockLines:
            return None

        numericLineIndex = next(
            (
                index
                for index, line in enumerate(
                    blockLines,
                )
                if self._isNumericDetailsLine(
                    line,
                )
            ),
            None,
        )
        if numericLineIndex is None:
            return self._parseInlineItemBlock(
                blockLines,
            )

        nameLines = blockLines[:numericLineIndex]
        numericLine = blockLines[numericLineIndex]
        if not nameLines:
            return None

        normalizedName = self._normalizeItemName(
            nameLines,
        )
        if not normalizedName:
            return None

        numericDetails = self._parseNumericLine(
            numericLine,
        )
        if numericDetails is None:
            return None

        return ParsedItem(
            name=normalizedName,
            amount=numericDetails["lineGross"],
            category=None,
            quantity=numericDetails["quantity"],
            unit=numericDetails["unit"],
            unitNet=numericDetails["unitNet"],
            unitGross=numericDetails["unitGross"],
            lineNet=numericDetails["lineNet"],
            vatAmount=numericDetails["vatAmount"],
            vatRate=numericDetails["vatRate"],
            sourceLine=" ".join(
                blockLines,
            ),
            confidence=None,
        )

    def _parseInlineItemBlock(
        self,
        blockLines: list[str],
    ) -> ParsedItem | None:
        if len(
            blockLines,
        ) != 1:
            return None

        tokens = blockLines[0].split()
        for index in range(
            1,
            len(tokens),
        ):
            numericCandidate = " ".join(
                tokens[index:],
            )
            if not self._isNumericDetailsLine(
                numericCandidate,
            ):
                continue

            nameCandidate = " ".join(
                tokens[:index],
            )
            normalizedName = self._normalizeItemName(
                [nameCandidate],
            )
            if not normalizedName:
                return None

            numericDetails = self._parseNumericLine(
                numericCandidate,
            )
            if numericDetails is None:
                return None

            return ParsedItem(
                name=normalizedName,
                amount=numericDetails["lineGross"],
                category=None,
                quantity=numericDetails["quantity"],
                unit=numericDetails["unit"],
                unitNet=numericDetails["unitNet"],
                unitGross=numericDetails["unitGross"],
                lineNet=numericDetails["lineNet"],
                vatAmount=numericDetails["vatAmount"],
                vatRate=numericDetails["vatRate"],
                sourceLine=blockLines[0],
                confidence=None,
            )

        return None

    def _isItemStartLine(
        self,
        line: str,
    ) -> bool:
        return bool(
            re.match(
                r"^\d+\s+",
                line,
            ),
        )

    def _isNumericDetailsLine(
        self,
        line: str,
    ) -> bool:
        tokens = line.split()
        if len(
            tokens,
        ) < 7:
            return False

        vatTokenIndex = next(
            (
                index
                for index, token in enumerate(
                    tokens,
                )
                if self._isVatRateToken(
                    token,
                )
            ),
            None,
        )
        if vatTokenIndex is None or vatTokenIndex < 4:
            return False

        numericTokensAfterVat = [
            token
            for token in tokens[vatTokenIndex + 1 :]
            if self._isNumericToken(
                token,
            )
        ]
        return (
            self._isNumericToken(
                tokens[0],
            )
            and self._isNumericToken(
                tokens[1],
            )
            and self._isNumericToken(
                tokens[2],
            )
            and not self._isNumericToken(
                tokens[3],
            )
            and len(
                numericTokensAfterVat,
            ) >= 3
        )

    def _normalizeItemName(
        self,
        nameLines: list[str],
    ) -> str:
        cleanedNameLines: list[str] = []

        for index, line in enumerate(
            nameLines,
        ):
            normalizedLine = re.sub(
                r"\s+",
                " ",
                line.strip(),
            )
            if index == 0:
                normalizedLine = re.sub(
                    r"^\d+\s+",
                    "",
                    normalizedLine,
                    count=1,
                ).strip()
            if normalizedLine:
                cleanedNameLines.append(
                    normalizedLine,
                )

        return " ".join(
            cleanedNameLines,
        ).strip()

    def _parseNumericLine(
        self,
        line: str,
    ) -> dict[str, str | None] | None:
        tokens = line.split()
        if len(
            tokens,
        ) < 7:
            return None

        vatTokenIndex = next(
            (
                index
                for index, token in enumerate(
                    tokens,
                )
                if self._isVatRateToken(
                    token,
                )
            ),
            None,
        )
        if vatTokenIndex is None or vatTokenIndex < 4:
            return None

        unitNet = self._normalizeNumber(
            tokens[0],
        )
        unitGross = self._normalizeNumber(
            tokens[1],
        )
        quantity = self._normalizeNumber(
            tokens[2],
        )
        unit = tokens[3]
        vatRate = tokens[vatTokenIndex]

        trailingAmounts = [
            self._normalizeNumber(
                token,
            )
            for token in tokens[vatTokenIndex + 1 :]
            if self._isNumericToken(
                token,
            )
        ]
        if len(
            trailingAmounts,
        ) < 3:
            return None

        return {
            "unitNet": unitNet,
            "unitGross": unitGross,
            "quantity": quantity,
            "unit": unit,
            "vatRate": vatRate,
            "lineNet": trailingAmounts[0],
            "lineGross": trailingAmounts[1],
            "vatAmount": trailingAmounts[2],
        }

    def _isNumericToken(
        self,
        token: str,
    ) -> bool:
        return bool(
            re.fullmatch(
                r"-?\d+(?:[.,]\d+)?",
                token.strip(),
            ),
        )

    def _isVatRateToken(
        self,
        token: str,
    ) -> bool:
        return bool(
            re.fullmatch(
                r"-?\d+(?:[.,]\d+)?%",
                token.strip(),
            ),
        )

    def _normalizeNumber(
        self,
        value: str,
    ) -> str:
        return value.replace(
            ",",
            ".",
        )
