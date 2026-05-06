import re

from app.core.models.pipelineModels import NormalizedDocument


class CurrencyExtractor:
    def extract(
        self,
        document: NormalizedDocument,
    ) -> tuple[str | None, str | None]:
        cleanedText = document.cleanedText
        detectedCurrencies: set[str] = set()

        symbolicMarkers = {
            "PLN": [
                "zł",
            ],
            "EUR": [
                "€",
            ],
            "USD": [
                "$",
            ],
        }
        textualMarkers = {
            "PLN": [
                "pln",
                "zl",
            ],
            "EUR": [
                "eur",
            ],
            "USD": [
                "usd",
            ],
        }

        for currencyValue, markers in symbolicMarkers.items():
            if any(
                marker in cleanedText
                for marker in markers
            ):
                detectedCurrencies.add(
                    currencyValue,
                )

        for currencyValue, markers in textualMarkers.items():
            if any(
                re.search(
                    rf"\b{re.escape(marker)}\b",
                    cleanedText,
                    flags=re.IGNORECASE,
                )
                for marker in markers
            ):
                detectedCurrencies.add(
                    currencyValue,
                )

        if len(detectedCurrencies) == 1:
            return (
                next(
                    iter(detectedCurrencies),
                ),
                "high",
            )

        return (
            None,
            "low",
        )
