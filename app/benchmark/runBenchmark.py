import argparse
import json
import re
import time
from datetime import UTC
from datetime import datetime
from pathlib import Path
from statistics import mean

from app.benchmark.costEstimator import estimateCost
from app.core.config import settings
from app.core.extract.itemLinePreparser import ItemLinePreparser
from app.core.ingest.documentReader import DocumentReader
from app.core.llm.geminiClient import GeminiClient
from app.core.llm.llmEnricher import LlmEnricher
from app.core.llm.llmFactory import buildLlmClient
from app.core.llm.prompts import buildBenchmarkExtractionPrompt
from app.core.llm.prompts import buildEnrichmentPrompt
from app.core.models.pipelineModels import ParsedItem
from app.core.pipeline.documentPipeline import DocumentPipeline

_ITEM_LINE_PREPARSER = ItemLinePreparser()


def runBenchmark(
    filePath: str,
    providers: list[str] | None = None,
    iterations: int = 1,
    outputPath: str | None = None,
    allowedCategories: list[str] | None = None,
) -> dict[str, object]:
    if iterations < 1:
        raise ValueError(
            "iterations must be at least 1",
        )

    benchmarkModes = _resolveBenchmarkModes(
        providers,
    )
    destination = Path(
        outputPath,
    ) if outputPath is not None else Path(
        "benchmarkResults",
    ) / Path(
        f"benchmark-{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}.json",
    )
    sourcePath = Path(
        filePath,
    )
    benchmarkResults: dict[str, object] = {
        "createdAt": datetime.now(
            UTC,
        ).isoformat(),
        "filePath": str(
            sourcePath.resolve(),
        ),
        "iterations": iterations,
        "providers": [],
    }
    benchmarkResults["outputPath"] = str(
        destination.resolve(),
    )

    documentReader = DocumentReader()
    ocrResult = documentReader.read(
        str(sourcePath),
    )

    for benchmarkMode in benchmarkModes:
        providerRuns: list[dict[str, object]] = []
        providerError: str | None = None
        providerName = _resolveProviderName(
            benchmarkMode,
        )
        geminiClient: GeminiClient | None = None
        llmEnricher: LlmEnricher | None = None

        try:
            if _isGeminiBenchmarkMode(
                benchmarkMode,
            ):
                pipeline = DocumentPipeline(
                    llmEnabled=False,
                )
                geminiClientCandidate = buildLlmClient(
                    providerName="gemini",
                )
                if not isinstance(
                    geminiClientCandidate,
                    GeminiClient,
                ):
                    raise RuntimeError(
                        "Gemini benchmark modes require GeminiClient.",
                    )
                geminiClient = geminiClientCandidate
            else:
                pipeline = DocumentPipeline(
                    llmEnricher=LlmEnricher(
                        buildLlmClient(
                            providerName=providerName,
                        ),
                    ),
                    llmEnabled=True,
                )
                llmEnricher = pipeline.llmEnricher
        except Exception as err:
            providerError = str(
                err,
            )
            providerRuns.extend(
                [
                    _buildFailedRunResult(
                        runIndex=runIndex + 1,
                        err=err,
                    )
                    for runIndex in range(
                        iterations,
                    )
                ],
            )
        else:
            for runIndex in range(
                iterations,
            ):
                startTime = time.perf_counter()
                try:
                    if _isGeminiBenchmarkMode(
                        benchmarkMode,
                    ):
                        context = pipeline.parse(
                            ocrResult=ocrResult,
                            allowedCategories=allowedCategories,
                            sourceFileName=sourcePath.name,
                        )
                        assert geminiClient is not None
                        rawResponse = _runGeminiBenchmarkExtraction(
                            geminiClient=geminiClient,
                            context=context,
                            filePath=str(
                                sourcePath,
                            ),
                            benchmarkMode=benchmarkMode,
                        )
                        parsedItems = _parseBenchmarkExtractionResponse(
                            rawResponse=rawResponse,
                            allowedCategories=context.allowedCategories,
                        )
                        context.shouldUseLlm = True
                        context.llmRawResponse = rawResponse
                        context.parsedDocument.items = parsedItems
                        context.notes.append(
                            "llm enrichment applied",
                        )
                    else:
                        context = pipeline.parse(
                            ocrResult=ocrResult,
                            allowedCategories=allowedCategories,
                            sourceFileName=sourcePath.name,
                        )
                except Exception as err:
                    providerRuns.append(
                        _buildFailedRunResult(
                            runIndex=runIndex + 1,
                            err=err,
                            latencyMs=(
                                time.perf_counter() - startTime
                            ) * 1000,
                        ),
                    )
                    continue

                latencyMs = (
                    time.perf_counter() - startTime
                ) * 1000
                prompt = _buildPromptFromContext(
                    context,
                    benchmarkMode,
                )
                preflightUsage = (
                    _extractGeminiPreflightUsage(
                        geminiClient,
                    )
                    if geminiClient is not None
                    else _extractPreflightUsage(
                        llmEnricher,
                    )
                )
                usageMetadata = (
                    _extractGeminiUsageMetadata(
                        geminiClient,
                    )
                    if geminiClient is not None
                    else _extractUsageMetadata(
                        llmEnricher,
                    )
                )

                providerRuns.append(
                    {
                        "runIndex": runIndex + 1,
                        "success": True,
                        "errorType": None,
                        "errorMessage": None,
                        "latencyMs": round(
                            latencyMs,
                            3,
                        ),
                        "costEstimate": estimateCost(
                            providerName=providerName,
                            inputText=prompt,
                            outputText=context.llmRawResponse,
                            preflightUsage=preflightUsage,
                            usageMetadata=usageMetadata,
                        ),
                        "inputTokensPreflight": (
                            preflightUsage.get(
                                "inputTokensPreflight",
                            )
                            if preflightUsage is not None
                            else None
                        ),
                        "inputTokensActual": (
                            usageMetadata.get(
                                "inputTokensActual",
                            )
                            if usageMetadata is not None
                            else None
                        ),
                        "outputTokensActual": (
                            usageMetadata.get(
                                "outputTokensActual",
                            )
                            if usageMetadata is not None
                            else None
                        ),
                        "totalTokensActual": (
                            usageMetadata.get(
                                "totalTokensActual",
                            )
                            if usageMetadata is not None
                            else None
                        ),
                        "thoughtsTokensActual": (
                            usageMetadata.get(
                                "thoughtsTokensActual",
                            )
                            if usageMetadata is not None
                            else None
                        ),
                        "cachedContentTokensActual": (
                            usageMetadata.get(
                                "cachedContentTokensActual",
                            )
                            if usageMetadata is not None
                            else None
                        ),
                        "preflightUsage": preflightUsage,
                        "usageMetadata": usageMetadata,
                        "candidateItemLines": list(
                            context.candidateItemLines,
                        ),
                        "candidateItems": list(
                            context.candidateItems,
                        ),
                        "parsedDocument": context.parsedDocument.model_dump(),
                        "llmRawResponse": context.llmRawResponse,
                        "notes": list(
                            context.notes,
                        ),
                    },
                )

        providerResult: dict[str, object] = {
            "provider": providerName,
            "mode": _resolveModeName(
                benchmarkMode,
            ),
            "modelName": _resolveModelName(
                providerName,
            ),
            "runs": providerRuns,
        }
        if providerRuns:
            successfulRuns = [
                run
                for run in providerRuns
                if run["success"]
            ]
            providerResult["summary"] = {
                "totalRuns": len(
                    providerRuns,
                ),
                "successfulRuns": len(
                    successfulRuns,
                ),
                "failedRuns": len(
                    providerRuns,
                ) - len(
                    successfulRuns,
                ),
                "averageLatencyMs": (
                    round(
                        mean(
                            run["latencyMs"]
                            for run in successfulRuns
                        ),
                        3,
                    )
                    if successfulRuns
                    else None
                ),
                "minLatencyMs": (
                    min(
                        run["latencyMs"]
                        for run in successfulRuns
                    )
                    if successfulRuns
                    else None
                ),
                "maxLatencyMs": (
                    max(
                        run["latencyMs"]
                        for run in successfulRuns
                    )
                    if successfulRuns
                    else None
                ),
            }
        if providerError is not None:
            providerResult["error"] = providerError

        providersList = benchmarkResults["providers"]
        assert isinstance(
            providersList,
            list,
        )
        providersList.append(
            providerResult,
        )

    destination.parent.mkdir(
        parents=True,
        exist_ok=True,
    )
    destination.write_text(
        json.dumps(
            benchmarkResults,
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return benchmarkResults


def _buildFailedRunResult(
    runIndex: int,
    err: Exception,
    latencyMs: float | None = None,
) -> dict[str, object]:
    return {
        "runIndex": runIndex,
        "success": False,
        "errorType": type(
            err,
        ).__name__,
        "errorMessage": str(
            err,
        ),
        "latencyMs": (
            round(
                latencyMs,
                3,
            )
            if latencyMs is not None
            else None
        ),
        "costEstimate": None,
        "inputTokensPreflight": None,
        "inputTokensActual": None,
        "outputTokensActual": None,
        "totalTokensActual": None,
        "thoughtsTokensActual": None,
        "cachedContentTokensActual": None,
        "preflightUsage": None,
        "usageMetadata": None,
        "candidateItemLines": [],
        "candidateItems": [],
        "parsedDocument": None,
        "llmRawResponse": None,
        "notes": [],
    }


def _extractGeminiUsageMetadata(
    geminiClient: GeminiClient | None,
) -> dict[str, int] | None:
    if geminiClient is None:
        return None

    return geminiClient.lastUsageMetadata


def _extractGeminiPreflightUsage(
    geminiClient: GeminiClient | None,
) -> dict[str, int] | None:
    if geminiClient is None:
        return None

    return geminiClient.lastPreflightUsage


def _extractUsageMetadata(
    llmEnricher: LlmEnricher | None,
) -> dict[str, int] | None:
    if llmEnricher is None:
        return None

    llmClient = llmEnricher.llmClient
    if not isinstance(
        llmClient,
        GeminiClient,
    ):
        return None

    return llmClient.lastUsageMetadata


def _extractPreflightUsage(
    llmEnricher: LlmEnricher | None,
) -> dict[str, int] | None:
    if llmEnricher is None:
        return None

    llmClient = llmEnricher.llmClient
    if not isinstance(
        llmClient,
        GeminiClient,
    ):
        return None

    return llmClient.lastPreflightUsage


def _resolveBenchmarkModes(
    providers: list[str] | None,
) -> list[str]:
    if providers is not None:
        return [
            _normalizeBenchmarkMode(
                provider,
            )
            for provider in providers
            if provider.strip()
        ]

    resolvedModes = [
        "ollama_text",
    ]
    if settings.geminiApiKey.strip():
        resolvedModes.extend(
            [
                "gemini_text_only",
                "gemini_image_only",
                "gemini_image_text",
            ],
        )

    return list(
        dict.fromkeys(
            resolvedModes,
        ),
    )


def _normalizeBenchmarkMode(
    value: str,
) -> str:
    normalizedValue = value.strip().lower()
    aliases = {
        "ollama": "ollama_text",
        "ollama_text": "ollama_text",
        "gemini": "gemini_text_only",
        "gemini_text": "gemini_text_only",
        "gemini_text_only": "gemini_text_only",
        "gemini_image": "gemini_image_text",
        "gemini_image_only": "gemini_image_only",
        "gemini_image_text": "gemini_image_text",
    }

    if normalizedValue not in aliases:
        raise ValueError(
            f"Unsupported benchmark mode: {value}",
        )

    return aliases[normalizedValue]


def _resolveProviderName(
    benchmarkMode: str,
) -> str:
    if benchmarkMode.startswith(
        "gemini",
    ):
        return "gemini"

    return "ollama"


def _resolveModeName(
    benchmarkMode: str,
) -> str:
    if benchmarkMode == "gemini_text_only":
        return "text-only"
    if benchmarkMode == "gemini_image_only":
        return "image-only"
    if benchmarkMode == "gemini_image_text":
        return "image+text"

    return "text"


def _resolveModelName(
    providerName: str,
) -> str:
    if providerName == "gemini":
        return settings.geminiModelName

    return settings.ollamaModelName


def _buildPromptFromContext(
    context: object,
    benchmarkMode: str,
) -> str | None:
    ocrResult = getattr(
        context,
        "ocrResult",
        None,
    )
    normalizedDocument = getattr(
        context,
        "normalizedDocument",
        None,
    )
    deterministicExtraction = getattr(
        context,
        "deterministicExtraction",
        None,
    )
    if normalizedDocument is None or deterministicExtraction is None:
        return None

    ocrText = (
        ocrResult.rawText
        if ocrResult is not None
        else normalizedDocument.cleanedText
    )
    ocrLines = (
        ocrResult.lines
        if ocrResult is not None
        else normalizedDocument.cleanedLines
    )

    if benchmarkMode == "gemini_text_only":
        return buildBenchmarkExtractionPrompt(
            inputMode="text-only",
            allowedCategories=getattr(
                context,
                "allowedCategories",
                [],
            ),
            ocrText=ocrText,
            ocrLines=ocrLines,
        )

    if benchmarkMode == "gemini_image_only":
        return buildBenchmarkExtractionPrompt(
            inputMode="image-only",
            allowedCategories=getattr(
                context,
                "allowedCategories",
                [],
            ),
        )

    if benchmarkMode == "gemini_image_text":
        return buildBenchmarkExtractionPrompt(
            inputMode="image+text",
            allowedCategories=getattr(
                context,
                "allowedCategories",
                [],
            ),
            ocrText=ocrText,
            ocrLines=ocrLines,
        )

    return buildEnrichmentPrompt(
        cleanedText=normalizedDocument.cleanedText,
        deterministicFields={
            "documentType": deterministicExtraction.documentTypeCandidate,
            "issueDate": deterministicExtraction.issueDate,
            "currency": deterministicExtraction.currency,
            "totalGross": deterministicExtraction.totalGross,
        },
        candidateItems=getattr(
            context,
            "candidateItems",
            [],
        )
        or _ITEM_LINE_PREPARSER.preparse(
            getattr(
                context,
                "candidateItemLines",
                [],
            ),
        ),
        allowedCategories=getattr(
            context,
            "allowedCategories",
            [],
        ),
    )


def _runGeminiBenchmarkExtraction(
    geminiClient: GeminiClient,
    context: object,
    filePath: str,
    benchmarkMode: str,
) -> str:
    prompt = _buildPromptFromContext(
        context,
        benchmarkMode,
    )
    if prompt is None:
        raise RuntimeError(
            "Gemini image mode requires prompt context.",
        )

    if benchmarkMode == "gemini_text_only":
        return geminiClient.generate(
            prompt,
        )

    return geminiClient.generateFromImage(
        prompt=prompt,
        filePath=filePath,
    )


def _parseBenchmarkExtractionResponse(
    rawResponse: str,
    allowedCategories: list[str],
) -> list[ParsedItem]:
    sanitizedResponse = rawResponse.strip()
    fencedMatch = re.match(
        r"^```(?:json)?\s*(.*?)\s*```$",
        sanitizedResponse,
        flags=re.IGNORECASE | re.DOTALL,
    )
    if fencedMatch is not None:
        sanitizedResponse = fencedMatch.group(
            1,
        ).strip()

    try:
        parsed = json.loads(
            sanitizedResponse,
        )
    except json.JSONDecodeError as err:
        raise RuntimeError(
            "Gemini benchmark extraction returned invalid JSON.",
        ) from err

    if not isinstance(
        parsed,
        dict,
    ):
        raise RuntimeError(
            "Gemini benchmark extraction response must be a JSON object.",
        )

    rawItems = parsed.get(
        "items",
    )
    if not isinstance(
        rawItems,
        list,
    ):
        return []

    parsedItems: list[ParsedItem] = []
    for rawItem in rawItems:
        if not isinstance(
            rawItem,
            dict,
        ):
            continue

        name = _toOptionalString(
            rawItem.get(
                "name",
            ),
        )
        if name is None:
            continue

        category = _toOptionalString(
            rawItem.get(
                "category",
            ),
        )
        if not allowedCategories or category not in allowedCategories:
            category = None

        parsedItems.append(
            ParsedItem(
                name=name,
                amount=_normalizeModelAmount(
                    rawItem.get(
                        "amount",
                    ),
                ),
                category=category,
                rawLine=_toOptionalString(
                    rawItem.get(
                        "rawLine",
                    ),
                ),
                sourceText=_toOptionalString(
                    rawItem.get(
                        "sourceText",
                    ),
                ),
                confidence=_toOptionalConfidence(
                    rawItem.get(
                        "confidence",
                    ),
                ),
            ),
        )

    return parsedItems


def _normalizeModelAmount(
    value: object,
) -> str | None:
    normalizedValue = _toOptionalString(
        value,
    )
    if normalizedValue is None:
        return None

    compactValue = normalizedValue.replace(
        " ",
        "",
    )
    if "," in compactValue and "." in compactValue:
        compactValue = compactValue.replace(
            ".",
            "",
        )

    return compactValue.replace(
        ",",
        ".",
    )


def _toOptionalString(
    value: object,
) -> str | None:
    if not isinstance(
        value,
        str,
    ):
        return None

    normalizedValue = value.strip()
    if not normalizedValue:
        return None

    return normalizedValue


def _toOptionalConfidence(
    value: object,
) -> float | None:
    if isinstance(
        value,
        bool,
    ):
        return None

    if isinstance(
        value,
        int | float,
    ):
        numericValue = float(
            value,
        )
    elif isinstance(
        value,
        str,
    ):
        try:
            numericValue = float(
                value.strip(),
            )
        except ValueError:
            return None
    else:
        return None

    if numericValue < 0 or numericValue > 1:
        return None

    return numericValue


def _isGeminiBenchmarkMode(
    benchmarkMode: str,
) -> bool:
    return benchmarkMode in {
        "gemini_text_only",
        "gemini_image_only",
        "gemini_image_text",
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "filePath",
    )
    parser.add_argument(
        "--provider",
        action="append",
        dest="providers",
        default=None,
    )
    parser.add_argument(
        "--iterations",
        type=int,
        default=1,
    )
    parser.add_argument(
        "--output",
        dest="outputPath",
        default=None,
    )
    parser.add_argument(
        "--allowed-category",
        action="append",
        dest="allowedCategories",
        default=None,
    )
    args = parser.parse_args()

    runBenchmark(
        filePath=args.filePath,
        providers=args.providers,
        iterations=args.iterations,
        outputPath=args.outputPath,
        allowedCategories=args.allowedCategories,
    )


if __name__ == "__main__":
    main()
