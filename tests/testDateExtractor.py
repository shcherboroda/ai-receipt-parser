from app.core.extract.dateExtractor import DateExtractor
from app.core.models.pipelineModels import NormalizedDocument


def testExtractsIsoDate() -> None:
    extractor = DateExtractor()
    document = NormalizedDocument(
        rawText="Issue date: 2026-03-15",
        cleanedText="Issue date: 2026-03-15",
        cleanedLines=[
            "Issue date: 2026-03-15",
        ],
    )

    result = extractor.extract(
        document,
    )

    assert result == (
        "2026-03-15",
        "high",
    )


def testExtractsDotSeparatedDayMonthYearDate() -> None:
    extractor = DateExtractor()
    document = NormalizedDocument(
        rawText="Data: 15.03.2026",
        cleanedText="Data: 15.03.2026",
        cleanedLines=[
            "Data: 15.03.2026",
        ],
    )

    result = extractor.extract(
        document,
    )

    assert result == (
        "2026-03-15",
        "high",
    )


def testExtractsSlashSeparatedDayMonthYearDate() -> None:
    extractor = DateExtractor()
    document = NormalizedDocument(
        rawText="Sold on 15/03/2026",
        cleanedText="Sold on 15/03/2026",
        cleanedLines=[
            "Sold on 15/03/2026",
        ],
    )

    result = extractor.extract(
        document,
    )

    assert result == (
        "2026-03-15",
        "high",
    )


def testExtractsDotSeparatedYearMonthDayDate() -> None:
    extractor = DateExtractor()
    document = NormalizedDocument(
        rawText="Printed 2026.03.15",
        cleanedText="Printed 2026.03.15",
        cleanedLines=[
            "Printed 2026.03.15",
        ],
    )

    result = extractor.extract(
        document,
    )

    assert result == (
        "2026-03-15",
        "high",
    )


def testExtractsDashSeparatedDayMonthYearDate() -> None:
    extractor = DateExtractor()
    document = NormalizedDocument(
        rawText="Data: 15-03-2026",
        cleanedText="Data: 15-03-2026",
        cleanedLines=[
            "Data: 15-03-2026",
        ],
    )

    result = extractor.extract(
        document,
    )

    assert result == (
        "2026-03-15",
        "high",
    )


def testExtractsDateFromDateTimeLine() -> None:
    extractor = DateExtractor()
    document = NormalizedDocument(
        rawText="Wystawiono: 09-03-2026 15:13",
        cleanedText="Wystawiono: 09-03-2026 15:13",
        cleanedLines=[
            "Wystawiono: 09-03-2026 15:13",
        ],
    )

    result = extractor.extract(
        document,
    )

    assert result == (
        "2026-03-09",
        "high",
    )


def testIgnoresInvalidDates() -> None:
    extractor = DateExtractor()
    document = NormalizedDocument(
        rawText="Bad 31.02.2026 and valid 2026-03-15",
        cleanedText="Bad 31.02.2026 and valid 2026-03-15",
        cleanedLines=[
            "Bad 31.02.2026 and valid 2026-03-15",
        ],
    )

    result = extractor.extract(
        document,
    )

    assert result == (
        "2026-03-15",
        "high",
    )


def testReturnsLowConfidenceWhenNoDateExists() -> None:
    extractor = DateExtractor()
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


def testReturnsFirstValidDateWhenMultipleDatesExist() -> None:
    extractor = DateExtractor()
    document = NormalizedDocument(
        rawText="First 15.03.2026 Second 2026-04-01",
        cleanedText="First 15.03.2026 Second 2026-04-01",
        cleanedLines=[
            "First 15.03.2026 Second 2026-04-01",
        ],
    )

    result = extractor.extract(
        document,
    )

    assert result == (
        "2026-03-15",
        "high",
    )
