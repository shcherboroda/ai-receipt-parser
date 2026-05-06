from app.core.detect.documentProfiler import DocumentProfiler
from app.core.models.pipelineModels import NormalizedDocument


def testProfileDetectsInvoice() -> None:
    profiler = DocumentProfiler()
    document = NormalizedDocument(
        rawText="FAKTURA VAT\nNIP 1234567890",
        cleanedText="FAKTURA VAT\nNIP 1234567890",
        cleanedLines=[
            "FAKTURA VAT",
            "NIP 1234567890",
        ],
    )

    result = profiler.profile(
        document,
    )

    assert result == (
        "invoice",
        "high",
    )


def testProfileDetectsReceipt() -> None:
    profiler = DocumentProfiler()
    document = NormalizedDocument(
        rawText="Paragon fiskalny\nTotal 12.50",
        cleanedText="Paragon fiskalny\nTotal 12.50",
        cleanedLines=[
            "Paragon fiskalny",
            "Total 12.50",
        ],
    )

    result = profiler.profile(
        document,
    )

    assert result == (
        "receipt",
        "high",
    )


def testProfileHandlesMixedSignals() -> None:
    profiler = DocumentProfiler()
    document = NormalizedDocument(
        rawText="Faktura\nParagon",
        cleanedText="Faktura\nParagon",
        cleanedLines=[
            "Faktura",
            "Paragon",
        ],
    )

    result = profiler.profile(
        document,
    )

    assert result == (
        "receipt",
        "high",
    )


def testProfilePrefersReceiptWhenParagonAndNipExist() -> None:
    profiler = DocumentProfiler()
    document = NormalizedDocument(
        rawText="Paragon fiskalny\nNIP 1234567890",
        cleanedText="Paragon fiskalny\nNIP 1234567890",
        cleanedLines=[
            "Paragon fiskalny",
            "NIP 1234567890",
        ],
    )

    result = profiler.profile(
        document,
    )

    assert result == (
        "receipt",
        "high",
    )


def testProfileReturnsUnknownForUnclassifiedDocument() -> None:
    profiler = DocumentProfiler()
    document = NormalizedDocument(
        rawText="Store Name\nCoffee 9.99",
        cleanedText="Store Name\nCoffee 9.99",
        cleanedLines=[
            "Store Name",
            "Coffee 9.99",
        ],
    )

    result = profiler.profile(
        document,
    )

    assert result == (
        None,
        "low",
    )
