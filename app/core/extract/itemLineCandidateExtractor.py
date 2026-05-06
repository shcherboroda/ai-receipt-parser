import re


_MARKER_TRANSLATION_TABLE = str.maketrans(
    {
        "ą": "a",
        "ć": "c",
        "ę": "e",
        "ł": "l",
        "ń": "n",
        "ó": "o",
        "ś": "s",
        "ź": "z",
        "ż": "z",
    },
)
_BLOCKED_LINE_MARKERS = [
    "sprzedaz",
    "opodatkowana",
    "ptu",
    "vat",
    "tax",
    "karta",
    "card",
    "gotowka",
    "cash",
    "blik",
    "terminal",
    "suma",
    "razem",
    "do zaplaty",
    "total",
    "subtotal",
    "brutto",
    "kwota",
    "naleznosc",
    "paragon",
    "faktura",
    "nip",
    "data",
    "sprzedawca",
    "nabywca",
    "rozliczenie",
    "suma ptu",
    "kwota ptu",
    "sprzedaz opodatkowana",
    "nr ",
]


class ItemLineCandidateExtractor:
    def extract(
        self,
        cleanedLines: list[str],
    ) -> list[str]:
        candidateLines: list[str] = []

        for line in cleanedLines:
            normalizedLine = line.strip()
            if not normalizedLine:
                continue

            loweredLine = normalizedLine.lower()
            if self._shouldRejectAsNonItemLine(
                loweredLine,
            ):
                continue

            lettersCount = sum(
                1
                for character in normalizedLine
                if character.isalpha()
            )
            if lettersCount < 2:
                continue

            candidateLines.append(
                normalizedLine,
            )

        return candidateLines

    def _shouldRejectAsNonItemLine(
        self,
        loweredLine: str,
    ) -> bool:
        markerLine = self._normalizeForMarkerMatch(
            loweredLine,
        )

        if any(
            marker in markerLine
            for marker in _BLOCKED_LINE_MARKERS
        ):
            return True

        return self._looksLikeSummaryTaxVariant(
            markerLine,
        )

    def _normalizeForMarkerMatch(
        self,
        line: str,
    ) -> str:
        normalizedLine = line.translate(
            _MARKER_TRANSLATION_TABLE,
        )
        normalizedLine = re.sub(
            r"\s+",
            " ",
            normalizedLine,
        )
        return normalizedLine.strip()

    def _looksLikeSummaryTaxVariant(
        self,
        markerLine: str,
    ) -> bool:
        tokens = markerLine.split()

        return (
            any(
                token in {
                    "suma",
                    "suna",
                }
                for token in tokens
            )
            and any(
                token in {
                    "ptu",
                    "piu",
                }
                for token in tokens
            )
        )
