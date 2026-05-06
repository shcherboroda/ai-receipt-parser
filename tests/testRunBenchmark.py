import json

from app.benchmark import runBenchmark as runBenchmarkModule
from app.core.models.pipelineContext import PipelineContext
from app.core.models.pipelineModels import DeterministicExtraction
from app.core.models.pipelineModels import NormalizedDocument
from app.core.models.pipelineModels import OcrResult
from app.core.models.pipelineModels import ParsedDocument
from app.core.models.pipelineModels import ParsedItem


def testRunBenchmarkIncludesCandidateDebugFields(
    tmp_path,
    monkeypatch,
) -> None:
    class StubDocumentReader:
        def read(
            self,
            filePath: str,
        ) -> OcrResult:
            assert filePath.endswith(
                "receipt.txt",
            )
            return OcrResult(
                rawText="Latte 19,99",
                lines=[
                    "Latte 19,99",
                ],
            )

    class StubLlmEnricher:
        def __init__(
            self,
            llmClient: object,
        ) -> None:
            self.llmClient = llmClient

    class StubPipeline:
        def __init__(
            self,
            llmEnricher: object | None = None,
            llmEnabled: bool | None = None,
        ) -> None:
            self.llmEnricher = llmEnricher
            self.llmEnabled = llmEnabled

        def parse(
            self,
            ocrResult: OcrResult,
            allowedCategories: list[str] | None = None,
            documentId: str | None = None,
            sourceFileName: str | None = None,
        ) -> PipelineContext:
            return PipelineContext(
                ocrResult=ocrResult,
                normalizedDocument=NormalizedDocument(
                    rawText="Latte 19,99",
                    cleanedText="Latte 19,99",
                    cleanedLines=[
                        "Latte 19,99",
                    ],
                ),
                deterministicExtraction=DeterministicExtraction(
                    documentTypeCandidate="receipt",
                    currency="PLN",
                    totalGross="19.99",
                ),
                parsedDocument=ParsedDocument(
                    documentType="receipt",
                    issueDate=None,
                    vendorName="Cafe",
                    currency="PLN",
                    totalGross="19.99",
                    items=[
                        ParsedItem(
                            name="Latte",
                            amount="19.99",
                            category=None,
                        ),
                    ],
                ),
                candidateItemLines=[
                    "Latte 19,99",
                ],
                candidateItems=[
                    {
                        "candidateId": "candidate-1",
                        "rawLine": "Latte 19,99",
                        "nameCandidate": "Latte",
                        "amountCandidate": "19.99",
                    },
                ],
                llmRawResponse=None,
                notes=[
                    "collected candidate item lines",
                    "preparsed candidate items",
                ],
            )

    monkeypatch.setattr(
        runBenchmarkModule,
        "DocumentReader",
        StubDocumentReader,
    )
    monkeypatch.setattr(
        runBenchmarkModule,
        "DocumentPipeline",
        StubPipeline,
    )
    monkeypatch.setattr(
        runBenchmarkModule,
        "buildLlmClient",
        lambda providerName: object(),
    )
    monkeypatch.setattr(
        runBenchmarkModule,
        "LlmEnricher",
        StubLlmEnricher,
    )

    outputPath = tmp_path / "benchmark.json"
    result = runBenchmarkModule.runBenchmark(
        filePath=str(
            tmp_path / "receipt.txt",
        ),
        providers=[
            "ollama",
        ],
        iterations=1,
        outputPath=str(
            outputPath,
        ),
    )

    run = result["providers"][0]["runs"][0]
    assert run["candidateItemLines"] == [
        "Latte 19,99",
    ]
    assert run["candidateItems"] == [
        {
            "candidateId": "candidate-1",
            "rawLine": "Latte 19,99",
            "nameCandidate": "Latte",
            "amountCandidate": "19.99",
        },
    ]

    savedResult = json.loads(
        outputPath.read_text(
            encoding="utf-8",
        ),
    )
    savedRun = savedResult["providers"][0]["runs"][0]
    assert savedRun["candidateItemLines"] == run["candidateItemLines"]
    assert savedRun["candidateItems"] == run["candidateItems"]


def testNormalizeBenchmarkModeSupportsGeminiModalityAliases() -> None:
    assert runBenchmarkModule._normalizeBenchmarkMode(
        "gemini_text",
    ) == "gemini_text_only"
    assert runBenchmarkModule._normalizeBenchmarkMode(
        "gemini_image",
    ) == "gemini_image_text"
    assert runBenchmarkModule._normalizeBenchmarkMode(
        "gemini_image_only",
    ) == "gemini_image_only"


def testBuildPromptFromContextOmitsOcrTextInImageOnlyMode() -> None:
    context = PipelineContext(
        normalizedDocument=NormalizedDocument(
            rawText="raw",
            cleanedText="Baton 5,99",
            cleanedLines=[
                "Baton 5,99",
            ],
        ),
        deterministicExtraction=DeterministicExtraction(
            documentTypeCandidate="receipt",
        ),
        allowedCategories=[
            "groceries",
        ],
    )

    imageOnlyPrompt = runBenchmarkModule._buildPromptFromContext(
        context,
        "gemini_image_only",
    )
    imageAndTextPrompt = runBenchmarkModule._buildPromptFromContext(
        context,
        "gemini_image_text",
    )

    assert imageOnlyPrompt is not None
    assert '"ocrText"' not in imageOnlyPrompt
    assert imageAndTextPrompt is not None
    assert '"ocrText": "Baton 5,99"' in imageAndTextPrompt


def testParseBenchmarkExtractionResponseCarriesProvenanceAndConfidence() -> None:
    result = runBenchmarkModule._parseBenchmarkExtractionResponse(
        rawResponse=(
            '{"vendorName":null,"items":['
            '{"name":"Baton","amount":"5,99","category":"groceries","rawLine":"Baton 5,99","sourceText":"Baton 5,99","confidence":0.82},'
            '{"name":"Karta","amount":"5,99","category":"invalid","rawLine":null,"sourceText":"Karta","confidence":"2.0"}'
            ']}'
        ),
        allowedCategories=[
            "groceries",
        ],
    )

    assert [
        item.model_dump()
        for item in result
    ] == [
        {
            "name": "Baton",
            "amount": "5.99",
            "quantity": None,
            "unit": None,
            "unitGross": None,
            "lineGross": None,
            "category": "groceries",
            "rawLine": "Baton 5,99",
            "sourceText": "Baton 5,99",
            "confidence": 0.82,
        },
        {
            "name": "Karta",
            "amount": "5.99",
            "quantity": None,
            "unit": None,
            "unitGross": None,
            "lineGross": None,
            "category": None,
            "rawLine": None,
            "sourceText": "Karta",
            "confidence": None,
        },
    ]
