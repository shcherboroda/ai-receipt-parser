from app.core.extract.totalExtractor import TotalExtractor
from app.core.models.pipelineModels import NormalizedDocument


def testExtractsTotalFromKeywordLineWithCommaDecimal() -> None:
    extractor = TotalExtractor()
    document = NormalizedDocument(
        rawText="Suma 19,99",
        cleanedText="Suma 19,99",
        cleanedLines=[
            "Suma 19,99",
        ],
    )

    result = extractor.extract(
        document,
    )

    assert result == (
        "19.99",
        "high",
    )


def testExtractsTotalFromKeywordLineWithDotDecimal() -> None:
    extractor = TotalExtractor()
    document = NormalizedDocument(
        rawText="Total 19.99",
        cleanedText="Total 19.99",
        cleanedLines=[
            "Total 19.99",
        ],
    )

    result = extractor.extract(
        document,
    )

    assert result == (
        "19.99",
        "high",
    )


def testChoosesLargestAmountFromKeywordLine() -> None:
    extractor = TotalExtractor()
    document = NormalizedDocument(
        rawText="Razem netto 10,00 brutto 12,50",
        cleanedText="Razem netto 10,00 brutto 12,50",
        cleanedLines=[
            "Razem netto 10,00 brutto 12,50",
        ],
    )

    result = extractor.extract(
        document,
    )

    assert result == (
        "12.50",
        "high",
    )


def testFallbackExtractsLargestAmountFromBottomLines() -> None:
    extractor = TotalExtractor()
    document = NormalizedDocument(
        rawText="Item A\nItem B\nSubtotal 10,00\nTax 2,00\n12,00",
        cleanedText="Item A\nItem B\nSubtotal 10,00\nTax 2,00\n12,00",
        cleanedLines=[
            "Item A",
            "Item B",
            "Subtotal 10,00",
            "Tax 2,00",
            "12,00",
        ],
    )

    result = extractor.extract(
        document,
    )

    assert result == (
        "12.00",
        "medium",
    )


def testReturnsLowWhenNoAmountExists() -> None:
    extractor = TotalExtractor()
    document = NormalizedDocument(
        rawText="Store Name\nThank you",
        cleanedText="Store Name\nThank you",
        cleanedLines=[
            "Store Name",
            "Thank you",
        ],
    )

    result = extractor.extract(
        document,
    )

    assert result == (
        None,
        "low",
    )


def testNormalizesSpaceSeparatedThousands() -> None:
    extractor = TotalExtractor()
    document = NormalizedDocument(
        rawText="Do zapłaty 1 234,56",
        cleanedText="Do zapłaty 1 234,56",
        cleanedLines=[
            "Do zapłaty 1 234,56",
        ],
    )

    result = extractor.extract(
        document,
    )

    assert result == (
        "1234.56",
        "high",
    )


def testKeywordExtractionWinsOverFallback() -> None:
    extractor = TotalExtractor()
    document = NormalizedDocument(
        rawText="Total 19,99\nLine\n999,99",
        cleanedText="Total 19,99\nLine\n999,99",
        cleanedLines=[
            "Total 19,99",
            "Line",
            "999,99",
        ],
    )

    result = extractor.extract(
        document,
    )

    assert result == (
        "19.99",
        "high",
    )


def testSkipsPtuVatTaxLinesAndUsesDoZaplaty() -> None:
    extractor = TotalExtractor()
    document = NormalizedDocument(
        rawText=(
            "SPRZEDAZ OPODATKOWANA PTU A 90,46\n"
            "VAT A 90,46\n"
            "DO ZAPŁATY 269,85"
        ),
        cleanedText=(
            "SPRZEDAZ OPODATKOWANA PTU A 90,46\n"
            "VAT A 90,46\n"
            "DO ZAPŁATY 269,85"
        ),
        cleanedLines=[
            "SPRZEDAZ OPODATKOWANA PTU A 90,46",
            "VAT A 90,46",
            "DO ZAPŁATY 269,85",
        ],
    )

    result = extractor.extract(
        document,
    )

    assert result == (
        "269.85",
        "high",
    )


def testPrefersStrongTotalLikeLineOverWeakLine() -> None:
    extractor = TotalExtractor()
    document = NormalizedDocument(
        rawText="Należność 19,99\nSUMA PLN 269,85",
        cleanedText="Należność 19,99\nSUMA PLN 269,85",
        cleanedLines=[
            "Należność 19,99",
            "SUMA PLN 269,85",
        ],
    )

    result = extractor.extract(
        document,
    )

    assert result == (
        "269.85",
        "high",
    )
