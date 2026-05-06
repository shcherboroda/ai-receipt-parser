import json
import re

from app.core.extract.itemLinePreparser import ItemLinePreparser
from app.core.llm.baseClient import BaseLlmClient
from app.core.llm.categorySemantics import VISIBLE_FINISH_ITEM_KEYWORDS
from app.core.llm.prompts import buildEnrichmentPrompt
from app.core.models.pipelineContext import PipelineContext
from app.core.models.pipelineModels import ParsedItem

_BLOCKED_ITEM_FRAGMENTS = [
    "ptu",
    "suma ptu",
    "sprzedaż opodatkowana",
    "sprzedaz opodatkowana",
    "do zapłaty",
    "do zaplaty",
    "karta",
    "card",
    "blik",
    "gotowka",
    "gotówka",
    "terminal",
    "suma",
    "razem",
    "total",
    "subtotal",
    "vat",
    "tax",
]
class LlmEnricher:
    def __init__(
        self,
        llmClient: BaseLlmClient,
    ) -> None:
        self.llmClient = llmClient
        self.lastRawResponse: str | None = None

    def enrich(
        self,
        context: PipelineContext,
    ) -> dict[str, str | list[ParsedItem] | None]:
        self.lastRawResponse = None
        normalizedDocument = context.normalizedDocument
        deterministicExtraction = context.deterministicExtraction

        if normalizedDocument is None:
            raise RuntimeError(
                "LLM enrichment requires normalizedDocument.",
            )
        if deterministicExtraction is None:
            raise RuntimeError(
                "LLM enrichment requires deterministicExtraction.",
            )

        candidateItemHints = self._resolveCandidateItems(
            context,
        )

        prompt = buildEnrichmentPrompt(
            cleanedText=normalizedDocument.cleanedText,
            deterministicFields={
                "documentType": deterministicExtraction.documentTypeCandidate,
                "issueDate": deterministicExtraction.issueDate,
                "currency": deterministicExtraction.currency,
                "totalGross": deterministicExtraction.totalGross,
            },
            candidateItems=candidateItemHints,
            allowedCategories=context.allowedCategories,
        )

        rawResponse = self.llmClient.generate(
            prompt,
        )
        result = self._parseResponseWithDiagnostics(
            rawResponse,
            context.allowedCategories,
            candidateItemHints,
        )
        self._appendReceiptCategoryDiagnostics(
            context,
            result["diagnostics"],
        )
        return {
            "vendorName": result["vendorName"],
            "items": result["items"],
            "llmRawResponse": result["llmRawResponse"],
        }

    def _resolveCandidateItems(
        self,
        context: PipelineContext,
    ) -> list[dict[str, str | None]]:
        if context.candidateItems:
            return context.candidateItems

        return ItemLinePreparser().preparse(
            context.candidateItemLines,
        )

    def parseResponse(
        self,
        rawResponse: str,
        allowedCategories: list[str],
        candidateItemHints: list[dict[str, str | None]] | None = None,
    ) -> dict[str, str | list[ParsedItem] | None]:
        result = self._parseResponseWithDiagnostics(
            rawResponse,
            allowedCategories,
            candidateItemHints,
        )

        return {
            "vendorName": result["vendorName"],
            "items": result["items"],
            "llmRawResponse": result["llmRawResponse"],
        }

    def _parseResponseWithDiagnostics(
        self,
        rawResponse: str,
        allowedCategories: list[str],
        candidateItemHints: list[dict[str, str | None]] | None = None,
    ) -> dict[str, object]:
        self.lastRawResponse = rawResponse
        sanitizedResponse = self._sanitizeRawResponse(
            rawResponse,
        )

        try:
            parsed = json.loads(
                sanitizedResponse,
            )
        except json.JSONDecodeError as err:
            raise RuntimeError(
                "LLM enrichment returned invalid JSON.",
            ) from err

        if not isinstance(
            parsed,
            dict,
        ):
            raise RuntimeError(
                "LLM enrichment response must be a JSON object.",
            )

        vendorName = None
        items, diagnostics = self._parseItems(
            parsed.get(
                "items",
            ),
            allowedCategories,
            [] if candidateItemHints is None else candidateItemHints,
        )

        return {
            "vendorName": vendorName,
            "items": items,
            "llmRawResponse": rawResponse,
            "diagnostics": diagnostics,
        }

    def _parseItems(
        self,
        value: object,
        allowedCategories: list[str],
        candidateItemHints: list[dict[str, str | None]],
    ) -> tuple[list[ParsedItem], list[str]]:
        if not isinstance(
            value,
            list,
        ):
            return [], []

        candidateMap = self._buildCandidateMap(
            candidateItemHints,
        )
        parsedItems: list[ParsedItem] = []
        diagnostics: list[str] = []
        normalizedAllowedCategories = {
            normalizedCategory
            for normalizedCategory in (
                self._normalizeCategory(
                    category,
                )
                for category in allowedCategories
            )
            if normalizedCategory is not None
        }
        usedCandidateIds: set[str] = set()
        for rawItem in value:
            if not isinstance(
                rawItem,
                dict,
            ):
                continue

            candidateId = self._toOptionalString(
                rawItem.get(
                    "candidateId",
                ),
            )
            if candidateId is None:
                continue

            accepted = rawItem.get(
                "accepted",
            )
            if accepted is not True:
                continue

            name = self._toOptionalString(
                rawItem.get(
                    "cleanedName",
                ),
            )
            if name is None:
                continue

            category = self._toOptionalString(
                rawItem.get(
                    "category",
                ),
            )

            matchedCandidate = self._matchCandidate(
                candidateId=candidateId,
                candidateMap=candidateMap,
                usedCandidateIds=usedCandidateIds,
            )
            if matchedCandidate is None:
                continue
            if self._shouldRejectItemName(
                name,
            ):
                continue

            resolvedCategory = self._normalizeCategory(
                category,
            )
            fallbackReason = self._resolveReceiptCategoryFallback(
                itemName=name,
                resolvedCategory=resolvedCategory,
                normalizedAllowedCategories=normalizedAllowedCategories,
            )
            if fallbackReason is not None:
                resolvedCategory = "materiały widoczne"

            if not normalizedAllowedCategories:
                diagnostics.append(
                    "ocr debug: "
                    f"candidateId={candidateId} "
                    f"enrichmentCategory={category or 'null'} "
                    "finalCategory=null reason=allowedCategories is empty"
                )
                resolvedCategory = None
            elif (
                resolvedCategory is None
                or resolvedCategory not in normalizedAllowedCategories
            ):
                diagnostics.append(
                    "ocr debug: "
                    f"candidateId={candidateId} "
                    f"enrichmentCategory={category or 'null'} "
                    "finalCategory=null reason=category not in allowedCategories"
                )
                resolvedCategory = None
            else:
                diagnostic = (
                    "ocr debug: "
                    f"candidateId={candidateId} "
                    f"enrichmentCategory={category or 'null'} "
                    f"finalCategory={resolvedCategory}"
                )
                if fallbackReason is not None:
                    diagnostic = (
                        f"{diagnostic} fallbackReason={fallbackReason}"
                    )
                diagnostics.append(
                    diagnostic,
                )

            usedCandidateIds.add(
                candidateId,
            )
            parsedItems.append(
                ParsedItem(
                    name=self._cleanItemName(
                        name,
                    ),
                    amount=matchedCandidate["amountCandidate"],
                    category=resolvedCategory,
                    rawLine=matchedCandidate["rawLine"],
                    sourceText=matchedCandidate["rawLine"],
                    confidence=None,
                ),
            )

        return parsedItems, diagnostics

    def _buildCandidateMap(
        self,
        candidateItemHints: list[dict[str, str | None]],
    ) -> list[dict[str, str | None]]:
        candidates: list[dict[str, str | None]] = []

        for hint in candidateItemHints:
            candidateId = self._toOptionalString(
                hint.get(
                    "candidateId",
                ),
            )
            rawLine = self._toOptionalString(
                hint.get(
                    "rawLine",
                ),
            )
            nameCandidate = self._toOptionalString(
                hint.get(
                    "nameCandidate",
                ),
            )
            amountCandidate = self._toOptionalString(
                hint.get(
                    "amountCandidate",
                ),
            )
            if candidateId is None or rawLine is None or nameCandidate is None:
                continue
            if self._shouldRejectItemName(
                nameCandidate,
            ):
                continue

            candidates.append(
                {
                    "candidateId": candidateId,
                    "rawLine": rawLine,
                    "nameCandidate": nameCandidate,
                    "amountCandidate": amountCandidate,
                },
            )

        return candidates

    def _matchCandidate(
        self,
        candidateId: str,
        candidateMap: list[dict[str, str | None]],
        usedCandidateIds: set[str],
    ) -> dict[str, str | None] | None:
        for candidate in candidateMap:
            currentCandidateId = candidate.get(
                "candidateId",
            )
            if not isinstance(
                currentCandidateId,
                str,
            ) or currentCandidateId in usedCandidateIds:
                continue
            if currentCandidateId == candidateId:
                return candidate

        return None

    def _shouldRejectItemName(
        self,
        name: str,
    ) -> bool:
        normalizedName = self._normalizeText(
            name,
        )
        if len(
            normalizedName,
        ) < 3:
            return True
        if not any(
            character.isalpha()
            for character in name
        ):
            return True
        if re.fullmatch(
            r"[\W\d_]+",
            normalizedName,
        ) is not None:
            return True

        return any(
            fragment in normalizedName
            for fragment in _BLOCKED_ITEM_FRAGMENTS
        )

    def _cleanItemName(
        self,
        name: str,
    ) -> str:
        return re.sub(
            r"\s+",
            " ",
            name,
        ).strip()

    def _normalizeText(
        self,
        value: str,
    ) -> str:
        loweredValue = value.lower()
        return re.sub(
            r"[^\w\s]",
            " ",
            loweredValue,
        ).strip()

    def _toOptionalString(
        self,
        value: object,
    ) -> str | None:
        if value is None:
            return None

        if not isinstance(
            value,
            str,
        ):
            return None

        normalized = value.strip()
        if not normalized:
            return None

        return normalized

    def _normalizeCategory(
        self,
        value: str | None,
    ) -> str | None:
        if value is None:
            return None

        normalized = value.strip().lower()
        if not normalized:
            return None

        return normalized

    def _appendReceiptCategoryDiagnostics(
        self,
        context: PipelineContext,
        diagnostics: object,
    ) -> None:
        if (
            context.deterministicExtraction is None
            or context.deterministicExtraction.documentTypeCandidate != "receipt"
            or not isinstance(
                diagnostics,
                list,
            )
        ):
            return

        for diagnostic in diagnostics:
            if isinstance(
                diagnostic,
                str,
            ):
                context.notes.append(
                    diagnostic,
                )

    def _resolveReceiptCategoryFallback(
        self,
        itemName: str,
        resolvedCategory: str | None,
        normalizedAllowedCategories: set[str],
    ) -> str | None:
        if "materiały widoczne" not in normalizedAllowedCategories:
            return None
        if resolvedCategory not in {
            None,
            "inne",
        }:
            return None

        normalizedName = self._normalizeText(
            itemName,
        )
        for keyword in VISIBLE_FINISH_ITEM_KEYWORDS:
            if keyword in normalizedName:
                return f"visible furnishing keyword '{keyword}'"

        return None

    def _sanitizeRawResponse(
        self,
        rawResponse: str,
    ) -> str:
        sanitized = rawResponse.strip()

        fencedMatch = re.match(
            r"^```(?:json)?\s*(.*?)\s*```$",
            sanitized,
            flags=re.IGNORECASE | re.DOTALL,
        )
        if fencedMatch is not None:
            sanitized = fencedMatch.group(
                1,
            ).strip()

        return sanitized
