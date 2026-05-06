from app.core.ingest.fileTypeDetector import FileType
from app.core.ingest.fileTypeDetector import FileTypeDetector
from app.core.ingest.ocrService import OcrService
from app.core.ingest.pdfTextExtractor import PdfTextExtractor
from app.core.models.pipelineModels import OcrResult


class DocumentReader:
    def __init__(
        self,
    ) -> None:
        self.fileTypeDetector = FileTypeDetector()
        self.pdfTextExtractor = PdfTextExtractor()
        self.ocrService = OcrService()

    def read(
        self,
        filePath: str,
    ) -> OcrResult:
        fileType = self.fileTypeDetector.detect(
            filePath,
        )

        if fileType == FileType.IMAGE:
            return self.ocrService.extractFromImage(
                filePath,
            )

        if fileType == FileType.PDF:
            extractedText = self.pdfTextExtractor.extract(
                filePath,
            )
            if extractedText is not None:
                return OcrResult(
                    rawText=extractedText,
                    lines=[
                        line.strip()
                        for line in extractedText.splitlines()
                        if line.strip()
                    ],
                )

            return self.ocrService.extractFromPdf(
                filePath,
            )

        raise ValueError(
            f"Unsupported file type for file: {filePath}",
        )
