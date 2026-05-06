from decimal import Decimal
from decimal import InvalidOperation

from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import Field
from pydantic import field_validator
from pydantic import model_validator


class OcrResult(
    BaseModel,
):
    rawText: str
    lines: list[str] = Field(
        default_factory=list,
    )


class NormalizedDocument(
    BaseModel,
):
    rawText: str
    cleanedText: str
    cleanedLines: list[str] = Field(
        default_factory=list,
    )


class DeterministicExtraction(
    BaseModel,
):
    documentTypeCandidate: str | None = None
    documentTypeConfidence: str | None = None

    issueDate: str | None = None
    issueDateConfidence: str | None = None

    currency: str | None = None
    currencyConfidence: str | None = None

    totalGross: str | None = None
    totalGrossConfidence: str | None = None


class ParsedItem(
    BaseModel,
):
    model_config = ConfigDict(
        populate_by_name=True,
    )

    name: str
    amount: Decimal | None = None
    unit: str | None = None
    category: str | None = None
    quantity: Decimal | None = None
    unitNet: Decimal | None = None
    unitGross: Decimal | None = None
    lineNet: Decimal | None = None
    vatAmount: Decimal | None = None
    vatRate: str | None = None
    sourceLine: str | None = None
    confidence: float | None = None

    @model_validator(
        mode="before",
    )
    @classmethod
    def _mapLegacyFields(
        cls,
        value: object,
    ) -> object:
        if not isinstance(
            value,
            dict,
        ):
            return value

        normalizedValue = dict(
            value,
        )

        if (
            "sourceLine" not in normalizedValue
            or normalizedValue["sourceLine"] is None
        ):
            normalizedValue["sourceLine"] = (
                normalizedValue.get(
                    "rawLine",
                )
                or normalizedValue.get(
                    "sourceText",
                )
            )

        if (
            "amount" not in normalizedValue
            or normalizedValue["amount"] is None
        ):
            normalizedValue["amount"] = normalizedValue.get(
                "lineGross",
            )

        return normalizedValue

    @field_validator(
        "amount",
        "quantity",
        "unitNet",
        "unitGross",
        "lineNet",
        "vatAmount",
        mode="before",
    )
    @classmethod
    def _coerceDecimal(
        cls,
        value: object,
    ) -> Decimal | None | object:
        if value is None or isinstance(
            value,
            Decimal,
        ):
            return value

        if isinstance(
            value,
            (int, float),
        ):
            return Decimal(
                str(value),
            )

        if not isinstance(
            value,
            str,
        ):
            return value

        normalizedValue = value.strip()
        if not normalizedValue:
            return None

        normalizedValue = normalizedValue.replace(
            " ",
            "",
        )
        if "," in normalizedValue:
            normalizedValue = normalizedValue.replace(
                ".",
                "",
            ).replace(
                ",",
                ".",
            )

        try:
            return Decimal(
                normalizedValue,
            )
        except InvalidOperation:
            return value

    @property
    def lineGross(
        self,
    ) -> Decimal | None:
        return self.amount

    @property
    def rawLine(
        self,
    ) -> str | None:
        return self.sourceLine

    @property
    def sourceText(
        self,
    ) -> str | None:
        return self.sourceLine


class ParsedDocument(
    BaseModel,
):
    documentType: str | None = None
    issueDate: str | None = None
    vendorName: str | None = None
    currency: str | None = None
    totalGross: str | None = None
    items: list[ParsedItem] = Field(
        default_factory=list,
    )
