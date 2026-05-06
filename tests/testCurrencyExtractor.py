from app.core.extract.currencyExtractor import CurrencyExtractor
from app.core.models.pipelineModels import NormalizedDocument


def testDetectsPlnFromPln() -> None:
    extractor = CurrencyExtractor()
    document = NormalizedDocument(
        rawText="Total 19.99 PLN",
        cleanedText="Total 19.99 PLN",
        cleanedLines=[
            "Total 19.99 PLN",
        ],
    )

    result = extractor.extract(
        document,
    )

    assert result == (
        "PLN",
        "high",
    )


def testDetectsPlnFromZlotyMarker() -> None:
    extractor = CurrencyExtractor()
    document = NormalizedDocument(
        rawText="Suma 19,99 zł",
        cleanedText="Suma 19,99 zł",
        cleanedLines=[
            "Suma 19,99 zł",
        ],
    )

    result = extractor.extract(
        document,
    )

    assert result == (
        "PLN",
        "high",
    )


def testDetectsEurFromEur() -> None:
    extractor = CurrencyExtractor()
    document = NormalizedDocument(
        rawText="Amount 10.00 EUR",
        cleanedText="Amount 10.00 EUR",
        cleanedLines=[
            "Amount 10.00 EUR",
        ],
    )

    result = extractor.extract(
        document,
    )

    assert result == (
        "EUR",
        "high",
    )


def testDetectsEurFromEuroSymbol() -> None:
    extractor = CurrencyExtractor()
    document = NormalizedDocument(
        rawText="Amount 10.00 €",
        cleanedText="Amount 10.00 €",
        cleanedLines=[
            "Amount 10.00 €",
        ],
    )

    result = extractor.extract(
        document,
    )

    assert result == (
        "EUR",
        "high",
    )


def testDetectsUsdFromUsd() -> None:
    extractor = CurrencyExtractor()
    document = NormalizedDocument(
        rawText="Total 20.00 USD",
        cleanedText="Total 20.00 USD",
        cleanedLines=[
            "Total 20.00 USD",
        ],
    )

    result = extractor.extract(
        document,
    )

    assert result == (
        "USD",
        "high",
    )


def testDetectsUsdFromDollarSign() -> None:
    extractor = CurrencyExtractor()
    document = NormalizedDocument(
        rawText="$ 20.00",
        cleanedText="$ 20.00",
        cleanedLines=[
            "$ 20.00",
        ],
    )

    result = extractor.extract(
        document,
    )

    assert result == (
        "USD",
        "high",
    )


def testReturnsLowWhenNoCurrencyExists() -> None:
    extractor = CurrencyExtractor()
    document = NormalizedDocument(
        rawText="Store Name Total 19.99",
        cleanedText="Store Name Total 19.99",
        cleanedLines=[
            "Store Name Total 19.99",
        ],
    )

    result = extractor.extract(
        document,
    )

    assert result == (
        None,
        "low",
    )


def testReturnsLowWhenMultipleCurrenciesExist() -> None:
    extractor = CurrencyExtractor()
    document = NormalizedDocument(
        rawText="Total 19.99 PLN and 5.00 EUR",
        cleanedText="Total 19.99 PLN and 5.00 EUR",
        cleanedLines=[
            "Total 19.99 PLN and 5.00 EUR",
        ],
    )

    result = extractor.extract(
        document,
    )

    assert result == (
        None,
        "low",
    )


def testDoesNotMatchTextualMarkerInsideLongerWord() -> None:
    extractor = CurrencyExtractor()
    document = NormalizedDocument(
        rawText="The product code is PLNEAST",
        cleanedText="The product code is PLNEAST",
        cleanedLines=[
            "The product code is PLNEAST",
        ],
    )

    result = extractor.extract(
        document,
    )

    assert result == (
        None,
        "low",
    )


def testDoesNotMatchZlInsideLongerWord() -> None:
    extractor = CurrencyExtractor()
    document = NormalizedDocument(
        rawText="Reference azltest value",
        cleanedText="Reference azltest value",
        cleanedLines=[
            "Reference azltest value",
        ],
    )

    result = extractor.extract(
        document,
    )

    assert result == (
        None,
        "low",
    )
