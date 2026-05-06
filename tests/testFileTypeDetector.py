from app.core.ingest.fileTypeDetector import FileType
from app.core.ingest.fileTypeDetector import FileTypeDetector


def testDetectsImageExtensionsCaseInsensitively() -> None:
    detector = FileTypeDetector()

    assert detector.detect(
        "receipt.JPEG",
    ) == FileType.IMAGE
    assert detector.detect(
        "scan.png",
    ) == FileType.IMAGE
    assert detector.detect(
        "page.TIFF",
    ) == FileType.IMAGE


def testDetectsPdfExtension() -> None:
    detector = FileTypeDetector()

    assert detector.detect(
        "invoice.pdf",
    ) == FileType.PDF


def testReturnsUnsupportedForUnknownExtension() -> None:
    detector = FileTypeDetector()

    assert detector.detect(
        "notes.txt",
    ) == FileType.UNSUPPORTED
