from app.core.models.pipelineModels import OcrResult
from app.core.pipeline.documentPipeline import DocumentPipeline


def _buildPipelineWithoutLlm() -> DocumentPipeline:
    pipeline = DocumentPipeline()
    pipeline.llmEnricher = None
    return pipeline


def testBuildsContextCorrectlyFromOcrInput() -> None:
    pipeline = _buildPipelineWithoutLlm()
    ocrResult = OcrResult(
        rawText="  Paragon fiskalny  \n  Green Cafe  \n  Data: 15.03.2026  \n  Latte 19,99  \n  Suma 19,99 PLN  ",
        lines=[],
    )

    result = pipeline.parse(
        ocrResult=ocrResult,
        documentId="doc-123",
        sourceFileName="receipt.jpg",
    )

    assert result.documentId == "doc-123"
    assert result.sourceFileName == "receipt.jpg"
    assert result.ocrResult == ocrResult
    assert result.allowedCategories == []
    assert result.normalizedDocument is not None
    assert result.normalizedDocument.cleanedLines == [
        "Paragon fiskalny",
        "Green Cafe",
        "Data: 15.03.2026",
        "Latte 19,99",
        "Suma 19,99 PLN",
    ]
    assert result.deterministicExtraction is not None
    assert result.notes == [
        "normalized document",
        "profiled document type",
        "extracted issue date",
        "extracted currency",
        "extracted total",
        "extracted vendor",
        "collected candidate item lines",
        "preparsed candidate items",
        "ocr debug: candidate item lines selected = 2",
    ]
    assert result.shouldUseLlm is False
    assert result.llmRawResponse is None
    assert result.candidateItemLines == [
        "Green Cafe",
        "Latte 19,99",
    ]
    assert result.candidateItems == [
        {
            "candidateId": "candidate-1",
            "rawLine": "Green Cafe",
            "nameCandidate": "Green Cafe",
            "amountCandidate": None,
        },
        {
            "candidateId": "candidate-2",
            "rawLine": "Latte 19,99",
            "nameCandidate": "Latte",
            "amountCandidate": "19.99",
        },
    ]


def testProducesParsedDocumentWithDeterministicFieldsAndFallbackVendor() -> None:
    pipeline = _buildPipelineWithoutLlm()
    ocrResult = OcrResult(
        rawText="Paragon fiskalny\nGreen Cafe\nData: 15.03.2026\nLatte 19,99\nSuma 19,99 PLN",
        lines=[
            "Paragon fiskalny",
            "Green Cafe",
            "Data: 15.03.2026",
            "Latte 19,99",
            "Suma 19,99 PLN",
        ],
    )

    result = pipeline.parse(
        ocrResult=ocrResult,
    )

    assert result.deterministicExtraction is not None
    assert result.deterministicExtraction.documentTypeCandidate == "receipt"
    assert result.deterministicExtraction.issueDate == "2026-03-15"
    assert result.deterministicExtraction.currency == "PLN"
    assert result.deterministicExtraction.totalGross == "19.99"

    assert result.parsedDocument is not None
    assert result.parsedDocument.documentType == "receipt"
    assert result.parsedDocument.issueDate == "2026-03-15"
    assert result.parsedDocument.currency == "PLN"
    assert result.parsedDocument.totalGross == "19.99"
    assert result.parsedDocument.vendorName == "Green Cafe"
    assert result.parsedDocument.items == []


def testWorksWhenNoFieldsAreFound() -> None:
    pipeline = _buildPipelineWithoutLlm()
    ocrResult = OcrResult(
        rawText="12345\n67890",
        lines=[
            "12345",
            "67890",
        ],
    )

    result = pipeline.parse(
        ocrResult=ocrResult,
    )

    assert result.deterministicExtraction is not None
    assert result.deterministicExtraction.documentTypeCandidate is None
    assert result.deterministicExtraction.issueDate is None
    assert result.deterministicExtraction.currency is None
    assert result.deterministicExtraction.totalGross is None
    assert result.deterministicExtraction.documentTypeConfidence == "low"
    assert result.deterministicExtraction.issueDateConfidence == "low"
    assert result.deterministicExtraction.currencyConfidence == "low"
    assert result.deterministicExtraction.totalGrossConfidence == "low"

    assert result.parsedDocument is not None
    assert result.parsedDocument.documentType is None
    assert result.parsedDocument.issueDate is None
    assert result.parsedDocument.vendorName is None
    assert result.parsedDocument.currency is None
    assert result.parsedDocument.totalGross is None
    assert result.parsedDocument.items == []


def testAppliesLlmEnrichmentWhenSuccessful(
) -> None:
    class StubLlmEnricher:
        def enrich(
            self,
            context: object,
        ) -> dict[str, object]:
            assert context is not None
            return {
                "vendorName": "ACTION",
                "items": [
                    {
                        "name": "Baton proteinowy",
                        "amount": "8.99",
                        "category": "groceries",
                    },
                ],
                "llmRawResponse": '{"vendorName":"ACTION","items":[{"name":"Baton proteinowy","amount":"8.99","category":"groceries"}]}',
            }

    pipeline = DocumentPipeline()
    pipeline.llmEnricher = StubLlmEnricher()

    result = pipeline.parse(
        ocrResult=OcrResult(
            rawText="Paragon fiskalny\n/ACTION\nBaton 8,99\nSuma 8,99",
            lines=[
                "Paragon fiskalny",
                "/ACTION",
                "Baton 8,99",
                "Suma 8,99",
            ],
        ),
        allowedCategories=[
            "groceries",
            "travel",
        ],
    )

    assert result.shouldUseLlm is True
    assert result.parsedDocument is not None
    assert result.parsedDocument.vendorName == "ACTION"
    assert [
        {
            "name": item.name,
            "amount": str(item.amount) if item.amount is not None else None,
            "category": item.category,
            "sourceLine": item.sourceLine,
            "confidence": item.confidence,
        }
        for item in result.parsedDocument.items
    ] == [
        {
            "name": "Baton proteinowy",
            "amount": "8.99",
            "category": "groceries",
            "sourceLine": None,
            "confidence": None,
        },
    ]
    assert result.llmRawResponse == (
        '{"vendorName":"ACTION","items":[{"name":"Baton proteinowy","amount":"8.99","category":"groceries"}]}'
    )
    assert "llm enrichment applied" in result.notes


def testKeepsDeterministicValuesAndEmptyItemsWhenLlmFails(
) -> None:
    class StubFailingLlmEnricher:
        def __init__(
            self,
        ) -> None:
            self.lastRawResponse = '{"vendorName":"Cafe","items":[{"name":"Latte","amount":"19.99","category":"meals"}]}'

        def enrich(
            self,
            context: object,
        ) -> dict[str, object]:
            raise RuntimeError(
                "boom",
            )

    pipeline = DocumentPipeline()
    pipeline.llmEnricher = StubFailingLlmEnricher()

    result = pipeline.parse(
        ocrResult=OcrResult(
            rawText="Paragon fiskalny\nGreen Cafe\nLatte 19,99\nSuma 19,99",
            lines=[
                "Paragon fiskalny",
                "Green Cafe",
                "Latte 19,99",
                "Suma 19,99",
            ],
        ),
        allowedCategories=[
            "meals",
        ],
    )

    assert result.shouldUseLlm is True
    assert result.parsedDocument is not None
    assert result.parsedDocument.vendorName == "Green Cafe"
    assert result.parsedDocument.items == []
    assert result.llmRawResponse == (
        '{"vendorName":"Cafe","items":[{"name":"Latte","amount":"19.99","category":"meals"}]}'
    )
    assert "llm enrichment failed: boom" in result.notes


def testKeepsDeterministicVendorWhenLlmReturnsNullVendor(
) -> None:
    class StubLlmEnricher:
        def enrich(
            self,
            context: object,
        ) -> dict[str, object]:
            return {
                "vendorName": None,
                "items": [
                    {
                        "name": "Latte",
                        "amount": "19.99",
                        "category": "meals",
                    },
                ],
                "llmRawResponse": '{"vendorName":null,"items":[{"name":"Latte","amount":"19.99","category":"meals"}]}',
            }

    pipeline = DocumentPipeline()
    pipeline.llmEnricher = StubLlmEnricher()

    result = pipeline.parse(
        ocrResult=OcrResult(
            rawText="Paragon fiskalny\nGreen Cafe\nLatte 19,99\nSuma 19,99",
            lines=[
                "Paragon fiskalny",
                "Green Cafe",
                "Latte 19,99",
                "Suma 19,99",
            ],
        ),
        allowedCategories=[
            "meals",
        ],
    )

    assert result.parsedDocument is not None
    assert result.parsedDocument.vendorName == "Green Cafe"
    assert [
        {
            "name": item.name,
            "amount": str(item.amount) if item.amount is not None else None,
            "category": item.category,
            "sourceLine": item.sourceLine,
            "confidence": item.confidence,
        }
        for item in result.parsedDocument.items
    ] == [
        {
            "name": "Latte",
            "amount": "19.99",
            "category": "meals",
            "sourceLine": None,
            "confidence": None,
        },
    ]
