from dataclasses import dataclass
from decimal import Decimal
from datetime import datetime, timezone

from app.core.models.pipelineContext import PipelineContext
from app.core.models.pipelineModels import ParsedItem

TARGET_CATEGORIES = [
    "materiały widoczne",
    "materiały niewidoczne",
    "usługi",
    "robocizna",
    "inne",
]


@dataclass(slots=True)
class ExportRow:
    category: str
    values: dict[str, str | float | Decimal | None]


class ExcelRowMapper:
    DEFAULT_CATEGORY = "inne"

    def mapRows(
        self,
        context: PipelineContext,
        createdAt: datetime | None = None,
    ) -> list[ExportRow]:
        if context.parsedDocument is None:
            return []

        timestamp = self._formatTimestamp(
            createdAt,
        )
        parseMode = self._resolveParseMode(
            context,
        )

        items = context.parsedDocument.items or [
            ParsedItem(
                name=context.parsedDocument.documentType or "document",
                amount=context.parsedDocument.totalGross,
                lineGross=context.parsedDocument.totalGross,
                category=self.DEFAULT_CATEGORY,
                rawLine=None,
                sourceText=context.ocrResult.rawText if context.ocrResult else None,
                confidence=None,
            ),
        ]

        rows: list[ExportRow] = []
        for item in items:
            category = self._normalizeCategory(
                item.category,
            )
            rows.append(
                ExportRow(
                    category=category,
                    values={
                        "issueDate": context.parsedDocument.issueDate,
                        "vendorName": context.parsedDocument.vendorName,
                        "documentType": context.parsedDocument.documentType,
                        "currency": context.parsedDocument.currency,
                        "documentTotalGross": context.parsedDocument.totalGross,
                        "itemName": item.name,
                        "quantity": item.quantity,
                        "unit": item.unit,
                        "unitGross": item.unitGross,
                        "itemAmount": item.lineGross or item.amount,
                        "itemCategory": category,
                        "sourceFileName": context.sourceFileName,
                        "rawLine": item.rawLine,
                        "sourceText": item.sourceText,
                        "confidence": item.confidence,
                        "parseMode": parseMode,
                        "createdAt": timestamp,
                    },
                ),
            )

        return rows

    def _normalizeCategory(
        self,
        category: str | None,
    ) -> str:
        if category is None:
            return self.DEFAULT_CATEGORY

        normalizedCategory = category.strip().lower()
        if normalizedCategory in TARGET_CATEGORIES:
            return normalizedCategory

        return self.DEFAULT_CATEGORY

    def _resolveParseMode(
        self,
        context: PipelineContext,
    ) -> str:
        if "structured invoice parsed" in context.notes:
            return "structured-invoice"
        if "llm category assignment applied" in context.notes:
            return "llm-category"
        if "llm enrichment applied" in context.notes:
            return "llm"
        return "deterministic"

    def _formatTimestamp(
        self,
        createdAt: datetime | None,
    ) -> str:
        timestamp = createdAt or datetime.now(
            timezone.utc,
        )
        return timestamp.isoformat()
