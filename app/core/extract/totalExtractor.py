import math
import re

from app.core.models.pipelineModels import NormalizedDocument


class TotalExtractor:
    STRONG_KEYWORDS = [
        "do zapłaty",
        "do zaplaty",
        "suma",
        "razem",
        "total",
        "brutto",
    ]
    WEAK_KEYWORDS = [
        "należność",
    ]
    TAX_LINE_KEYWORDS = [
        "ptu",
        "vat",
        "opodatkowana",
    ]

    def extract(
        self,
        document: NormalizedDocument,
    ) -> tuple[str | None, str | None]:
        strongCandidates: list[tuple[int, int, str]] = []
        weakCandidates: list[tuple[int, str]] = []

        for lineIndex, line in enumerate(
            document.cleanedLines,
        ):
            if self._isTaxLine(
                line,
            ):
                continue

            amounts = self._extractAmountsFromLine(
                line,
            )
            if not amounts:
                continue

            strongRank = self._getStrongKeywordRank(
                line,
            )
            if strongRank is not None:
                strongCandidates.append(
                    (
                        strongRank,
                        lineIndex,
                        self._selectLargestAmount(
                            amounts,
                        ),
                    ),
                )
                continue

            if self._containsAnyKeyword(
                line,
                self.WEAK_KEYWORDS,
            ):
                weakCandidates.append(
                    (
                        lineIndex,
                        self._selectLargestAmount(
                            amounts,
                        ),
                    ),
                )

        if strongCandidates:
            strongCandidates.sort(
                key=lambda item: (
                    item[0],
                    item[1],
                ),
            )
            return (
                strongCandidates[0][2],
                "high",
            )

        if weakCandidates:
            weakCandidates.sort(
                key=lambda item: item[0],
            )
            return (
                weakCandidates[0][1],
                "high",
            )

        bottomLines = self._getBottomLines(
            document.cleanedLines,
        )
        fallbackAmounts: list[str] = []

        for line in bottomLines:
            if self._isTaxLine(
                line,
            ):
                continue
            fallbackAmounts.extend(
                self._extractAmountsFromLine(
                    line,
                ),
            )

        if fallbackAmounts:
            return (
                self._selectLargestAmount(
                    fallbackAmounts,
                ),
                "medium",
            )

        return (
            None,
            "low",
        )

    def _containsTotalKeyword(
        self,
        line: str,
    ) -> bool:
        return self._containsAnyKeyword(
            line,
            self.STRONG_KEYWORDS + self.WEAK_KEYWORDS,
        )

    def _containsAnyKeyword(
        self,
        line: str,
        keywords: list[str],
    ) -> bool:
        return any(
            re.search(
                rf"\b{re.escape(keyword)}\b",
                line,
                flags=re.IGNORECASE,
            )
            for keyword in keywords
        )

    def _getStrongKeywordRank(
        self,
        line: str,
    ) -> int | None:
        for index, keyword in enumerate(
            self.STRONG_KEYWORDS,
        ):
            if re.search(
                rf"\b{re.escape(keyword)}\b",
                line,
                flags=re.IGNORECASE,
            ):
                return index

        return None

    def _isTaxLine(
        self,
        line: str,
    ) -> bool:
        loweredLine = line.lower()
        return any(
            keyword in loweredLine
            for keyword in self.TAX_LINE_KEYWORDS
        )

    def _extractAmountsFromLine(
        self,
        line: str,
    ) -> list[str]:
        amountPattern = r"\b\d{1,3}(?: \d{3})*[.,]\d{2}\b|\b\d+[.,]\d{2}\b"
        extractedAmounts: list[str] = []

        for match in re.finditer(
            amountPattern,
            line,
        ):
            normalizedAmount = self._normalizeAmount(
                match.group(0),
            )

            if normalizedAmount is None:
                continue

            extractedAmounts.append(
                normalizedAmount,
            )

        return extractedAmounts

    def _normalizeAmount(
        self,
        rawAmount: str,
    ) -> str | None:
        normalizedAmount = rawAmount.replace(
            " ",
            "",
        ).replace(
            ",",
            ".",
        )

        try:
            float(
                normalizedAmount,
            )
        except ValueError:
            return None

        return normalizedAmount

    def _parseAmountValue(
        self,
        amount: str,
    ) -> float:
        return float(
            amount,
        )

    def _selectLargestAmount(
        self,
        amounts: list[str],
    ) -> str:
        return max(
            amounts,
            key=self._parseAmountValue,
        )

    def _getBottomLines(
        self,
        cleanedLines: list[str],
    ) -> list[str]:
        if not cleanedLines:
            return []

        lineCount = len(
            cleanedLines,
        )
        bottomLineCount = max(
            3,
            math.ceil(
                lineCount * 0.3,
            ),
        )

        return cleanedLines[-bottomLineCount:]
