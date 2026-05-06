from app.core.extract.vendorExtractor import VendorExtractor
from app.core.models.pipelineModels import NormalizedDocument


def testVendorExtractedFromReceipt() -> None:
    extractor = VendorExtractor()
    document = NormalizedDocument(
        rawText="Paragon fiskalny\nACME Market\nSuma 19,99",
        cleanedText="Paragon fiskalny\nACME Market\nSuma 19,99",
        cleanedLines=[
            "Paragon fiskalny",
            "ACME Market",
            "Suma 19,99",
        ],
    )

    result = extractor.extract(
        document,
    )

    assert result == (
        "ACME Market",
        "high",
    )


def testVendorExtractedFromInvoice() -> None:
    extractor = VendorExtractor()
    document = NormalizedDocument(
        rawText="Faktura VAT\nSprzedawca\nBlue Ocean Services",
        cleanedText="Faktura VAT\nSprzedawca\nBlue Ocean Services",
        cleanedLines=[
            "Faktura VAT",
            "Sprzedawca",
            "Blue Ocean Services",
        ],
    )

    result = extractor.extract(
        document,
    )

    assert result == (
        "Blue Ocean Services",
        "high",
    )


def testSkipLinesWithParagon() -> None:
    extractor = VendorExtractor()
    document = NormalizedDocument(
        rawText="Paragon fiskalny\nParagon Bistro\nGreen Cafe",
        cleanedText="Paragon fiskalny\nParagon Bistro\nGreen Cafe",
        cleanedLines=[
            "Paragon fiskalny",
            "Paragon Bistro",
            "Green Cafe",
        ],
    )

    result = extractor.extract(
        document,
    )

    assert result == (
        "Green Cafe",
        "high",
    )


def testSkipLinesWithDigits() -> None:
    extractor = VendorExtractor()
    document = NormalizedDocument(
        rawText="Store 24\nMarket Plaza",
        cleanedText="Store 24\nMarket Plaza",
        cleanedLines=[
            "Store 24",
            "Market Plaza",
        ],
    )

    result = extractor.extract(
        document,
    )

    assert result == (
        "Market Plaza",
        "high",
    )


def testReturnNoneWhenNoVendorFound() -> None:
    extractor = VendorExtractor()
    document = NormalizedDocument(
        rawText="Paragon fiskalny\nNIP\nData\n123456",
        cleanedText="Paragon fiskalny\nNIP\nData\n123456",
        cleanedLines=[
            "Paragon fiskalny",
            "NIP",
            "Data",
            "123456",
        ],
    )

    result = extractor.extract(
        document,
    )

    assert result == (
        None,
        "low",
    )


def testCleansLeadingAndTrailingPunctuation() -> None:
    extractor = VendorExtractor()
    document = NormalizedDocument(
        rawText="Paragon fiskalny\n/ACTION/\nSuma 19,99",
        cleanedText="Paragon fiskalny\n/ACTION/\nSuma 19,99",
        cleanedLines=[
            "Paragon fiskalny",
            "/ACTION/",
            "Suma 19,99",
        ],
    )

    result = extractor.extract(
        document,
    )

    assert result == (
        "ACTION",
        "high",
    )
