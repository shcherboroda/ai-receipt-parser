from app.core.llm.llmEnricher import LlmEnricher
from app.core.models.pipelineContext import PipelineContext
from app.core.models.pipelineModels import DeterministicExtraction
from app.core.models.pipelineModels import NormalizedDocument


class StubOllamaClient:
    def __init__(
        self,
        rawResponse: str,
    ) -> None:
        self.rawResponse = rawResponse
        self.prompts: list[str] = []

    def generate(
        self,
        prompt: str,
    ) -> str:
        self.prompts.append(
            prompt,
        )
        return self.rawResponse


def _buildContext(
    allowedCategories: list[str],
) -> PipelineContext:
    return PipelineContext(
        normalizedDocument=NormalizedDocument(
            rawText="raw",
            cleanedText="Paragon fiskalny\nACTION\nBaton 5,99\nKarta 5,99",
            cleanedLines=[
                "Paragon fiskalny",
                "ACTION",
                "Baton 5,99",
                "Karta 5,99",
            ],
        ),
        deterministicExtraction=DeterministicExtraction(
            documentTypeCandidate="receipt",
            issueDate="2026-03-19",
            currency="PLN",
            totalGross="5.99",
        ),
        candidateItemLines=[
            "Baton 5,99",
            "Karta 5,99",
        ],
        allowedCategories=allowedCategories,
    )


def _buildFurnitureReceiptContext(
    allowedCategories: list[str],
) -> PipelineContext:
    return PipelineContext(
        normalizedDocument=NormalizedDocument(
            rawText="raw",
            cleanedText="Paragon fiskalny\nACTION\n016624 pufa róż.war tal 269,85\nSuma 269,85",
            cleanedLines=[
                "Paragon fiskalny",
                "ACTION",
                "016624 pufa róż.war tal 269,85",
                "Suma 269,85",
            ],
        ),
        deterministicExtraction=DeterministicExtraction(
            documentTypeCandidate="receipt",
            issueDate="2026-03-19",
            currency="PLN",
            totalGross="269.85",
        ),
        candidateItems=[
            {
                "candidateId": "candidate-1",
                "rawLine": "016624 pufa róż.war tal 269,85",
                "nameCandidate": "pufa róż.war tal",
                "amountCandidate": "269.85",
            },
        ],
        allowedCategories=allowedCategories,
    )


def testEnrichParsesItemsAndClampsCategory() -> None:
    client = StubOllamaClient(
        rawResponse=(
            '{"vendorName":"Action Sp. z o.o.",'
            '"items":['
            '{"candidateId":"candidate-1","accepted":true,"cleanedName":"Baton","category":"groceries"},'
            '{"candidateId":"candidate-2","accepted":true,"cleanedName":"Card payment","category":"invalid"}'
            ']}'
        ),
    )
    enricher = LlmEnricher(
        client,
    )

    result = enricher.enrich(
        _buildContext(
            allowedCategories=[
                "groceries",
                "travel",
            ],
        ),
    )

    assert result["vendorName"] is None
    assert result["llmRawResponse"] == (
        '{"vendorName":"Action Sp. z o.o.",'
        '"items":['
        '{"candidateId":"candidate-1","accepted":true,"cleanedName":"Baton","category":"groceries"},'
        '{"candidateId":"candidate-2","accepted":true,"cleanedName":"Card payment","category":"invalid"}'
        ']}'
    )
    assert [
        {
            "name": item.name,
            "amount": str(item.amount) if item.amount is not None else None,
            "category": item.category,
            "sourceLine": item.sourceLine,
            "confidence": item.confidence,
        }
        for item in result["items"]
    ] == [
        {
            "name": "Baton",
            "amount": "5.99",
            "category": "groceries",
            "sourceLine": "Baton 5,99",
            "confidence": None,
        },
    ]
    assert len(
        client.prompts,
    ) == 1


def testEnrichForcesNullItemCategoriesWhenAllowedCategoriesEmpty() -> None:
    client = StubOllamaClient(
        rawResponse=(
            '{"vendorName":"ACTION",'
            '"items":[{"candidateId":"candidate-1","accepted":true,"cleanedName":"Baton","category":"groceries"}]}'
        ),
    )
    enricher = LlmEnricher(
        client,
    )

    result = enricher.enrich(
        _buildContext(
            allowedCategories=[],
        ),
    )

    assert result["vendorName"] is None
    assert [
        {
            "name": item.name,
            "amount": str(item.amount) if item.amount is not None else None,
            "category": item.category,
            "sourceLine": item.sourceLine,
            "confidence": item.confidence,
        }
        for item in result["items"]
    ] == [
        {
            "name": "Baton",
            "amount": "5.99",
            "category": None,
            "sourceLine": "Baton 5,99",
            "confidence": None,
        },
    ]


def testEnrichNormalizesCategoryBeforeAllowedCategoryMatch() -> None:
    client = StubOllamaClient(
        rawResponse=(
            '{"vendorName":"ACTION",'
            '"items":[{"candidateId":"candidate-1","accepted":true,"cleanedName":"Baton","category":" Groceries "}]}'
        ),
    )
    enricher = LlmEnricher(
        client,
    )

    result = enricher.enrich(
        _buildContext(
            allowedCategories=[
                "groceries",
            ],
        ),
    )

    assert [
        {
            "name": item.name,
            "amount": str(item.amount) if item.amount is not None else None,
            "category": item.category,
            "sourceLine": item.sourceLine,
            "confidence": item.confidence,
        }
        for item in result["items"]
    ] == [
        {
            "name": "Baton",
            "amount": "5.99",
            "category": "groceries",
            "sourceLine": "Baton 5,99",
            "confidence": None,
        },
    ]


def testEnrichRaisesOnInvalidJson() -> None:
    client = StubOllamaClient(
        rawResponse="not json",
    )
    enricher = LlmEnricher(
        client,
    )

    try:
        enricher.enrich(
            _buildContext(
                allowedCategories=[
                    "groceries",
                ],
            ),
        )
        assert False, "Expected RuntimeError for invalid JSON"
    except RuntimeError as err:
        assert "invalid JSON" in str(
            err,
        )


def testEnrichReturnsEmptyItemsWhenMissing() -> None:
    client = StubOllamaClient(
        rawResponse='{"vendorName":"ACTION"}',
    )
    enricher = LlmEnricher(
        client,
    )

    result = enricher.enrich(
        _buildContext(
            allowedCategories=[
                "groceries",
            ],
        ),
    )

    assert result == {
        "vendorName": None,
        "items": [],
        "llmRawResponse": '{"vendorName":"ACTION"}',
    }


def testEnrichParsesJsonWrappedInMarkdownFences() -> None:
    client = StubOllamaClient(
        rawResponse=(
            "```json\n"
            '{"vendorName":"ACTION","items":[{"candidateId":"candidate-1","accepted":true,"cleanedName":"Baton","category":"groceries"}]}\n'
            "```"
        ),
    )
    enricher = LlmEnricher(
        client,
    )

    result = enricher.enrich(
        _buildContext(
            allowedCategories=[
                "groceries",
            ],
        ),
    )

    assert result["vendorName"] is None
    assert [
        {
            "name": item.name,
            "amount": str(item.amount) if item.amount is not None else None,
            "category": item.category,
            "sourceLine": item.sourceLine,
            "confidence": item.confidence,
        }
        for item in result["items"]
    ] == [
        {
            "name": "Baton",
            "amount": "5.99",
            "category": "groceries",
            "sourceLine": "Baton 5,99",
            "confidence": None,
        },
    ]


def testEnrichDropsItemsNotDerivedFromCandidatesOrSummaryLike() -> None:
    client = StubOllamaClient(
        rawResponse=(
            '{"vendorName":null,'
            '"items":['
            '{"candidateId":"candidate-2","accepted":true,"cleanedName":"Sprzedaż opodatkowana","category":"groceries"},'
            '{"candidateId":"candidate-99","accepted":true,"cleanedName":"Invented Product","category":"groceries"}'
            ']}'
        ),
    )
    enricher = LlmEnricher(
        client,
    )

    result = enricher.enrich(
        _buildContext(
            allowedCategories=[
                "groceries",
            ],
        ),
    )

    assert result["items"] == []


def testEnrichUsesOnlyAcceptedExistingCandidateIds() -> None:
    client = StubOllamaClient(
        rawResponse=(
            '{"vendorName":null,'
            '"items":['
            '{"candidateId":"candidate-1","accepted":false,"cleanedName":"Baton","category":"groceries"},'
            '{"candidateId":"candidate-1","accepted":true,"cleanedName":"Baton premium","category":"groceries"}'
            ']}'
        ),
    )
    enricher = LlmEnricher(
        client,
    )

    result = enricher.enrich(
        _buildContext(
            allowedCategories=[
                "groceries",
            ],
        ),
    )

    assert [
        {
            "name": item.name,
            "amount": str(item.amount) if item.amount is not None else None,
            "category": item.category,
            "sourceLine": item.sourceLine,
            "confidence": item.confidence,
        }
        for item in result["items"]
    ] == [
        {
            "name": "Baton premium",
            "amount": "5.99",
            "category": "groceries",
            "sourceLine": "Baton 5,99",
            "confidence": None,
        },
    ]


def testEnrichPromotesReceiptPufaFromInneToVisibleMaterial() -> None:
    client = StubOllamaClient(
        rawResponse=(
            '{"vendorName":"ACTION",'
            '"items":[{"candidateId":"candidate-1","accepted":true,"cleanedName":"pufa róż.war tal","category":"inne"}]}'
        ),
    )
    enricher = LlmEnricher(
        client,
    )

    result = enricher.enrich(
        _buildFurnitureReceiptContext(
            allowedCategories=[
                "materiały widoczne",
                "materiały niewidoczne",
                "usługi",
                "robocizna",
                "inne",
            ],
        ),
    )

    assert [
        {
            "name": item.name,
            "amount": str(item.amount) if item.amount is not None else None,
            "category": item.category,
            "sourceLine": item.sourceLine,
        }
        for item in result["items"]
    ] == [
        {
            "name": "pufa róż.war tal",
            "amount": "269.85",
            "category": "materiały widoczne",
            "sourceLine": "016624 pufa róż.war tal 269,85",
        },
    ]
