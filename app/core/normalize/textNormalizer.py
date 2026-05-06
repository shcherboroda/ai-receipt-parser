import re

from app.core.models.pipelineModels import NormalizedDocument
from app.core.models.pipelineModels import OcrResult


class TextNormalizer:
    def normalize(
        self,
        ocrResult: OcrResult,
    ) -> NormalizedDocument:
        sourceLines = ocrResult.lines

        if not sourceLines:
            sourceLines = ocrResult.rawText.splitlines()

        cleanedLines: list[str] = []

        for rawLine in sourceLines:
            trimmedLine = rawLine.strip()
            collapsedLine = re.sub(
                r"\s+",
                " ",
                trimmedLine,
            )

            if not collapsedLine:
                continue

            cleanedLines.append(
                collapsedLine,
            )

        cleanedText = "\n".join(
            cleanedLines,
        )

        return NormalizedDocument(
            rawText=ocrResult.rawText,
            cleanedText=cleanedText,
            cleanedLines=cleanedLines,
        )
