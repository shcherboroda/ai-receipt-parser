from io import BytesIO

from app.core.models.pipelineModels import OcrResult


class OcrService:
    OCR_LANGUAGE = "pol+eng"

    def extractFromImage(
        self,
        filePath: str,
    ) -> OcrResult:
        from PIL import Image
        import pytesseract
        from pytesseract import TesseractNotFoundError

        try:
            with Image.open(
                filePath,
            ) as image:
                rawText = pytesseract.image_to_string(
                    image,
                    lang=self.OCR_LANGUAGE,
                )
        except TesseractNotFoundError as error:
            raise RuntimeError(
                "Tesseract OCR is not installed or not available on PATH.",
            ) from error

        return self._buildResult(
            rawText,
            filePath,
        )

    def extractFromPdf(
        self,
        filePath: str,
    ) -> OcrResult:
        import fitz
        from PIL import Image
        import pytesseract
        from pytesseract import TesseractNotFoundError

        pageTexts: list[str] = []

        try:
            with fitz.open(
                filePath,
            ) as document:
                for page in document:
                    pixmap = page.get_pixmap(
                        matrix=fitz.Matrix(
                            2,
                            2,
                        ),
                        alpha=False,
                    )
                    image = Image.open(
                        BytesIO(
                            pixmap.tobytes(
                                "png",
                            ),
                        ),
                    )
                    try:
                        pageText = pytesseract.image_to_string(
                            image,
                            lang=self.OCR_LANGUAGE,
                        )
                    finally:
                        image.close()

                    if pageText.strip():
                        pageTexts.append(
                            pageText.strip(),
                        )
        except TesseractNotFoundError as error:
            raise RuntimeError(
                "Tesseract OCR is not installed or not available on PATH.",
            ) from error

        rawText = "\n".join(
            pageTexts,
        )

        return self._buildResult(
            rawText,
            filePath,
        )

    def _buildResult(
        self,
        rawText: str,
        filePath: str,
    ) -> OcrResult:
        normalizedText = rawText.strip()
        lines = [
            line.strip()
            for line in normalizedText.splitlines()
            if line.strip()
        ]

        if not lines:
            raise ValueError(
                f"OCR produced no text for file: {filePath}",
            )

        return OcrResult(
            rawText=normalizedText,
            lines=lines,
        )
