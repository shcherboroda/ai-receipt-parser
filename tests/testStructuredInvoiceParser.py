from app.core.extract.structuredInvoiceParser import StructuredInvoiceParser
from app.core.models.pipelineModels import OcrResult
from app.core.models.pipelineModels import ParsedItem


class StubCategoryAssigner:
    def __init__(
        self,
    ) -> None:
        self.calls = []
        self.llmClient = self

    def generate(
        self,
        prompt: str,
    ) -> str:
        self.calls.append(
            prompt,
        )
        return (
            '[{"index": 0, "category": "usługi"},'
            '{"index": 1, "category": "usługi"}]'
        )

    def assign(
        self,
        items: list[ParsedItem],
        allowedCategories: list[str],
    ) -> list[ParsedItem]:
        self.calls.append(
            (
                items,
                allowedCategories,
            ),
        )
        return [
            item.model_copy(
                update={
                    "category": "usługi",
                },
            )
            for item in items
        ]


def testStructuredInvoiceParserDetectsSupportedInvoicePdf() -> None:
    parser = StructuredInvoiceParser(
        categoryAssigner=StubCategoryAssigner(),
    )

    assert parser.canParse(
        OcrResult(
            rawText="Faktura VAT\nPozycje\nFarba 2 szt 20,00 40,00",
            lines=[],
        ),
    ) is True


def testStructuredInvoiceParserExtractsTableItemsAndAssignsCategories() -> None:
    categoryAssigner = StubCategoryAssigner()
    parser = StructuredInvoiceParser(
        categoryAssigner=categoryAssigner,
    )

    context = parser.parse(
        OcrResult(
            rawText=(
                "Faktura VAT\n"
                "Bud-Max Sp. z o.o.\n"
                "Data wystawienia 15.03.2026\n"
                "Pozycje\n"
                "1 Farba elewacyjna\n"
                "20,00 20,00 2 szt 23% 40,00 40,00 0,00\n"
                "2 Grunt biały\n"
                "83,00 83,00 1 szt 23% 83,00 83,00 0,00\n"
                "Razem 123,00 PLN"
            ),
            lines=[
                "Faktura VAT",
                "Bud-Max Sp. z o.o.",
                "Data wystawienia 15.03.2026",
                "Pozycje",
                "1 Farba elewacyjna",
                "20,00 20,00 2 szt 23% 40,00 40,00 0,00",
                "2 Grunt biały",
                "83,00 83,00 1 szt 23% 83,00 83,00 0,00",
                "Razem 123,00 PLN",
            ],
        ),
        sourceFileName="invoice.pdf",
        allowedCategories=[
            "materiały widoczne",
            "materiały niewidoczne",
            "usługi",
            "robocizna",
            "inne",
        ],
    )

    assert context.parsedDocument is not None
    assert context.parsedDocument.documentType == "invoice"
    assert context.parsedDocument.issueDate == "2026-03-15"
    assert context.parsedDocument.currency == "PLN"
    assert context.parsedDocument.totalGross == "123.00"
    assert [
        {
            "name": item.name,
            "amount": str(item.amount) if item.amount is not None else None,
            "quantity": str(item.quantity) if item.quantity is not None else None,
            "unit": item.unit,
            "unitGross": str(item.unitGross) if item.unitGross is not None else None,
            "category": item.category,
            "sourceLine": item.sourceLine,
            "confidence": item.confidence,
        }
        for item in context.parsedDocument.items
    ] == [
        {
            "name": "Farba elewacyjna",
            "amount": "40.00",
            "quantity": "2",
            "unit": "szt",
            "unitGross": "20.00",
            "category": "usługi",
            "sourceLine": "1 Farba elewacyjna 20,00 20,00 2 szt 23% 40,00 40,00 0,00",
            "confidence": None,
        },
        {
            "name": "Grunt biały",
            "amount": "83.00",
            "quantity": "1",
            "unit": "szt",
            "unitGross": "83.00",
            "category": "usługi",
            "sourceLine": "2 Grunt biały 83,00 83,00 1 szt 23% 83,00 83,00 0,00",
            "confidence": None,
        },
    ]
    assert "structured invoice parsed" in context.notes
    assert "llm categorization applied" in context.notes


def testStructuredInvoiceParserPromptUsesSharedRenovationCategoryGuidance() -> None:
    parser = StructuredInvoiceParser(
        categoryAssigner=StubCategoryAssigner(),
    )

    prompt = parser._buildKsefCategorizationPrompt(
        [
            ParsedItem(
                name="pufa róż.war tal",
                amount="269.85",
            ),
        ],
    )

    assert "pufa" in prompt
    assert "materiały widoczne" in prompt
    assert "Nie wybieraj 'materiały widoczne'" in prompt
