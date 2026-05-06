import re

from app.core.models.pipelineModels import NormalizedDocument


class VendorExtractor:
    def extract(
        self,
        document: NormalizedDocument,
    ) -> tuple[str | None, str | None]:
        topLines = document.cleanedLines[:7]

        for index, line in enumerate(topLines):
            if not self._isVendorCandidate(
                line,
            ):
                continue

            cleanedLine = self._cleanVendorName(
                line,
            )
            if not cleanedLine:
                continue

            if index < 3:
                return (
                    cleanedLine,
                    "high",
                )

            return (
                cleanedLine,
                "medium",
            )

        return (
            None,
            "low",
        )

    def _isVendorCandidate(
        self,
        line: str,
    ) -> bool:
        loweredLine = line.lower()
        ignoredKeywords = [
            "paragon",
            "faktura vat",
            "faktura",
            "nip",
            "data",
            "sprzedawca",
            "nabywca",
        ]

        if any(
            keyword in loweredLine
            for keyword in ignoredKeywords
        ):
            return False

        if any(
            character.isdigit()
            for character in line
        ):
            return False

        if not self._hasBusinessLikeCasing(
            line,
        ):
            return False

        return self._hasMostlyAlphabeticCharacters(
            line,
        )

    def _hasMostlyAlphabeticCharacters(
        self,
        line: str,
    ) -> bool:
        lettersCount = sum(
            1
            for character in line
            if character.isalpha()
        )
        significantCharactersCount = sum(
            1
            for character in line
            if not character.isspace()
        )

        if significantCharactersCount == 0:
            return False

        return lettersCount >= significantCharactersCount / 2

    def _hasBusinessLikeCasing(
        self,
        line: str,
    ) -> bool:
        tokens = [
            re.sub(
                r"^[\W_]+|[\W_]+$",
                "",
                token,
                flags=re.UNICODE,
            )
            for token in line.split()
        ]

        for token in tokens:
            if (
                len(token) >= 3
                and token.isalpha()
                and token.islower()
            ):
                return False

        return True

    def _cleanVendorName(
        self,
        line: str,
    ) -> str:
        return re.sub(
            r"^[\W_]+|[\W_]+$",
            "",
            line.strip(),
            flags=re.UNICODE,
        )
