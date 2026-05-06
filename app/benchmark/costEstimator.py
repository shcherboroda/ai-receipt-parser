from decimal import Decimal
from decimal import ROUND_HALF_UP


_TOKEN_RATES_USD_PER_1K: dict[str, dict[str, Decimal]] = {
    "ollama": {
        "input": Decimal("0"),
        "output": Decimal("0"),
    },
    "gemini": {
        "input": Decimal("0.00025"),
        "output": Decimal("0.00050"),
    },
}


def estimateTokens(
    text: str | None,
) -> int:
    if text is None:
        return 0

    stripped = text.strip()
    if not stripped:
        return 0

    return max(
        1,
        len(stripped) // 4,
    )


def estimateCost(
    providerName: str,
    inputText: str | None,
    outputText: str | None,
    preflightUsage: dict[str, int] | None = None,
    usageMetadata: dict[str, int] | None = None,
) -> dict[str, int | str]:
    normalizedProvider = providerName.strip().lower()
    rates = _TOKEN_RATES_USD_PER_1K.get(
        normalizedProvider,
        _TOKEN_RATES_USD_PER_1K["ollama"],
    )
    estimatedInputTokens = estimateTokens(
        inputText,
    )
    estimatedOutputTokens = estimateTokens(
        outputText,
    )
    inputTokens = estimatedInputTokens
    outputTokens = estimatedOutputTokens
    totalTokens = inputTokens + outputTokens
    tokenSource = "estimated"

    if usageMetadata is not None:
        inputTokens = usageMetadata.get(
            "inputTokensActual",
            inputTokens,
        )
        outputTokens = usageMetadata.get(
            "outputTokensActual",
            outputTokens,
        )
        totalTokens = usageMetadata.get(
            "totalTokensActual",
            inputTokens + outputTokens,
        )
        tokenSource = "actual"
    elif preflightUsage is not None:
        inputTokens = preflightUsage.get(
            "inputTokensPreflight",
            inputTokens,
        )
        totalTokens = inputTokens + outputTokens
        tokenSource = "preflight+estimated"

    inputCost = (
        Decimal(inputTokens)
        / Decimal("1000")
    ) * rates["input"]
    outputCost = (
        Decimal(outputTokens)
        / Decimal("1000")
    ) * rates["output"]
    totalCost = (
        inputCost + outputCost
    ).quantize(
        Decimal("0.000001"),
        rounding=ROUND_HALF_UP,
    )

    return {
        "inputTokens": inputTokens,
        "outputTokens": outputTokens,
        "totalTokens": totalTokens,
        "estimatedInputTokens": estimatedInputTokens,
        "estimatedOutputTokens": estimatedOutputTokens,
        "tokenSource": tokenSource,
        "estimatedCostUsd": format(
            totalCost,
            "f",
        ),
    }
