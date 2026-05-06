import pytest

from app.core.ingest.documentReader import DocumentReader
from app.core.ingest.fileTypeDetector import FileType
from app.core.models.pipelineModels import OcrResult


class StubFileTypeDetector:
    def __init__(
        self,
        detectedType: str,
    ) -> None:
        self.detectedType = detectedType

    def detect(
        self,
        fileName: str,
    ) -> str:
        return self.detectedType


class StubPdfTextExtractor:
    def __init__(
        self,
        result: OcrResult | None,
    ) -> None:
        self.result = result
        self.calls: list[str] = []

    def extract(
        self,
        filePath: str,
    ) -> OcrResult | None:
        self.calls.append(
            filePath,
        )
        return self.result


class StubOcrService:
    def __init__(
        self,
        imageResult: OcrResult,
        pdfResult: OcrResult,
    ) -> None:
        self.imageResult = imageResult
        self.pdfResult = pdfResult
        self.imageCalls: list[str] = []
        self.pdfCalls: list[str] = []

    def extractFromImage(
        self,
        filePath: str,
    ) -> OcrResult:
        self.imageCalls.append(
            filePath,
        )
        return self.imageResult

    def extractFromPdf(
        self,
        filePath: str,
    ) -> OcrResult:
        self.pdfCalls.append(
            filePath,
        )
        return self.pdfResult


def testReadsImageThroughOcrService() -> None:
    reader = DocumentReader()
    imageResult = OcrResult(
        rawText="from image",
        lines=[
            "from image",
        ],
    )
    pdfResult = OcrResult(
        rawText="from pdf ocr",
        lines=[
            "from pdf ocr",
        ],
    )
    ocrService = StubOcrService(
        imageResult=imageResult,
        pdfResult=pdfResult,
    )

    reader.fileTypeDetector = StubFileTypeDetector(
        FileType.IMAGE,
    )
    reader.pdfTextExtractor = StubPdfTextExtractor(
        None,
    )
    reader.ocrService = ocrService

    result = reader.read(
        "/tmp/receipt.png",
    )

    assert result == imageResult
    assert ocrService.imageCalls == [
        "/tmp/receipt.png",
    ]
    assert ocrService.pdfCalls == []


def testReadsPdfThroughDirectTextExtractionWhenAvailable() -> None:
    reader = DocumentReader()
    extractedResult = OcrResult(
        rawText="from pdf text",
        lines=[
            "from pdf text",
        ],
    )
    ocrService = StubOcrService(
        imageResult=OcrResult(
            rawText="image",
            lines=[
                "image",
            ],
        ),
        pdfResult=OcrResult(
            rawText="pdf ocr",
            lines=[
                "pdf ocr",
            ],
        ),
    )
    pdfTextExtractor = StubPdfTextExtractor(
        extractedResult,
    )

    reader.fileTypeDetector = StubFileTypeDetector(
        FileType.PDF,
    )
    reader.pdfTextExtractor = pdfTextExtractor
    reader.ocrService = ocrService

    result = reader.read(
        "/tmp/document.pdf",
    )

    assert result == extractedResult
    assert pdfTextExtractor.calls == [
        "/tmp/document.pdf",
    ]
    assert ocrService.pdfCalls == []


def testFallsBackToPdfOcrWhenDirectTextExtractionReturnsNone() -> None:
    reader = DocumentReader()
    ocrResult = OcrResult(
        rawText="ocr fallback",
        lines=[
            "ocr fallback",
        ],
    )
    ocrService = StubOcrService(
        imageResult=OcrResult(
            rawText="image",
            lines=[
                "image",
            ],
        ),
        pdfResult=ocrResult,
    )
    pdfTextExtractor = StubPdfTextExtractor(
        None,
    )

    reader.fileTypeDetector = StubFileTypeDetector(
        FileType.PDF,
    )
    reader.pdfTextExtractor = pdfTextExtractor
    reader.ocrService = ocrService

    result = reader.read(
        "/tmp/scanned.pdf",
    )

    assert result == ocrResult
    assert pdfTextExtractor.calls == [
        "/tmp/scanned.pdf",
    ]
    assert ocrService.pdfCalls == [
        "/tmp/scanned.pdf",
    ]


def testRaisesForUnsupportedFiles() -> None:
    reader = DocumentReader()
    reader.fileTypeDetector = StubFileTypeDetector(
        FileType.UNSUPPORTED,
    )

    with pytest.raises(
        ValueError,
        match="Unsupported file type",
    ):
        reader.read(
            "/tmp/file.bin",
        )
