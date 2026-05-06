import re


_MONEY_PATTERN = re.compile(
    r"(?<!\d)(?:\d{1,3}(?:[ .]\d{3})*|\d+)[.,]\d{2,3}(?!\d)",
)


class ItemLinePreparser:
    def preparse(
        self,
        candidateLines: list[str],
    ) -> list[dict[str, str | None]]:
        parsedHints: list[dict[str, str | None]] = []

        for line in candidateLines:
            parsedHint = self._preparseLine(
                line,
                len(
                    parsedHints,
                ) + 1,
            )
            if parsedHint is None:
                continue

            parsedHints.append(
                parsedHint,
            )

        return parsedHints

    def _preparseLine(
        self,
        line: str,
        candidateIndex: int,
    ) -> dict[str, str | None] | None:
        normalizedLine = line.strip()
        if not normalizedLine:
            return None

        amountMatches = list(
            _MONEY_PATTERN.finditer(
                normalizedLine,
            ),
        )
        if not amountMatches:
            return {
                "candidateId": f"candidate-{candidateIndex}",
                "rawLine": normalizedLine,
                "nameCandidate": normalizedLine,
                "amountCandidate": None,
            }

        amountMatch = amountMatches[-1]
        selectedToken = amountMatch.group(
            0,
        )
        amountCandidate = self._normalizeAmount(
            selectedToken,
        )
        nameCandidate = normalizedLine[
            :amountMatch.start()
        ].strip(
            " -xX*:\t",
        )
        if (
            len(
                amountMatches,
            ) > 1
            and self._hasThreeDecimalPlaces(
                selectedToken,
            )
        ):
            nameCandidate = re.sub(
                r"(?:\s+\d+[.,]\d{2,3})+$",
                "",
                nameCandidate,
            ).strip()
        nameCandidate = re.sub(
            r"^\d+\s+",
            "",
            nameCandidate,
            count=1,
        ).strip()

        if not nameCandidate:
            nameCandidate = normalizedLine

        parsedHint = {
            "candidateId": f"candidate-{candidateIndex}",
            "rawLine": normalizedLine,
            "nameCandidate": nameCandidate,
            "amountCandidate": amountCandidate,
        }
        if (
            len(
                amountMatches,
            ) > 1
            and self._hasThreeDecimalPlaces(
                selectedToken,
            )
        ):
            parsedHint["numericTokens"] = ", ".join(
                match.group(
                    0,
                )
                for match in amountMatches
            )
            parsedHint["selectedAmountToken"] = selectedToken
            parsedHint["selectedAmountReason"] = (
                "used trailing OCR-fuzzy token with 3 decimals and trimmed it to 2 decimals"
            )

        return parsedHint

    def _hasThreeDecimalPlaces(
        self,
        value: str,
    ) -> bool:
        separatorIndex = max(
            value.rfind(
                ",",
            ),
            value.rfind(
                ".",
            ),
        )
        if separatorIndex < 0:
            return False

        decimalPart = value[
            separatorIndex + 1:
        ]
        return len(
            decimalPart,
        ) == 3

    def _normalizeAmount(
        self,
        value: str,
    ) -> str:
        compactValue = value.replace(
            " ",
            "",
        )
        separatorIndex = max(
            compactValue.rfind(
                ",",
            ),
            compactValue.rfind(
                ".",
            ),
        )
        if separatorIndex < 0:
            return compactValue

        integerPart = compactValue[
            :separatorIndex
        ].replace(
            ".",
            "",
        ).replace(
            ",",
            "",
        )
        decimalPart = compactValue[
            separatorIndex + 1:
        ]
        if len(
            decimalPart,
        ) > 2:
            decimalPart = decimalPart[:2]

        return f"{integerPart}.{decimalPart}"
