from datetime import datetime
import re

from app.core.models.pipelineModels import NormalizedDocument


class DateExtractor:
    def extract(
        self,
        document: NormalizedDocument,
    ) -> tuple[str | None, str | None]:
        cleanedText = document.cleanedText
        patterns = [
            r"\b\d{4}-\d{2}-\d{2}\b",
            r"\b\d{2}\.\d{2}\.\d{4}\b",
            r"\b\d{2}/\d{2}/\d{4}\b",
            r"\b\d{2}-\d{2}-\d{4}\b",
            r"\b\d{4}\.\d{2}\.\d{2}\b",
        ]

        candidateMatches: list[tuple[int, str]] = []

        for pattern in patterns:
            for match in re.finditer(
                pattern,
                cleanedText,
            ):
                candidateMatches.append(
                    (
                        match.start(),
                        match.group(0),
                    ),
                )

        candidateMatches.sort(
            key=lambda item: item[0],
        )

        for _, rawValue in candidateMatches:
            normalizedValue = self._normalizeDate(
                rawValue,
            )

            if normalizedValue is None:
                continue

            return (
                normalizedValue,
                "high",
            )

        return (
            None,
            "low",
        )

    def _normalizeDate(
        self,
        rawValue: str,
    ) -> str | None:
        inputFormats = [
            "%Y-%m-%d",
            "%d.%m.%Y",
            "%d/%m/%Y",
            "%d-%m-%Y",
            "%Y.%m.%d",
        ]

        for inputFormat in inputFormats:
            try:
                parsedDate = datetime.strptime(
                    rawValue,
                    inputFormat,
                )
            except ValueError:
                continue

            return parsedDate.strftime(
                "%Y-%m-%d",
            )

        return None
