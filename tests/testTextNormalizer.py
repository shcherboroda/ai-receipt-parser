from app.core.models.pipelineModels import OcrResult
from app.core.normalize.textNormalizer import TextNormalizer


def testNormalizeTrimsLinesCorrectly() -> None:
    normalizer = TextNormalizer()
    ocrResult = OcrResult(
        rawText="  Store Name  \n  Total  ",
    )

    result = normalizer.normalize(
        ocrResult,
    )

    assert result.cleanedLines == [
        "Store Name",
        "Total",
    ]


def testNormalizeRemovesEmptyLines() -> None:
    normalizer = TextNormalizer()
    ocrResult = OcrResult(
        rawText="Line 1\n\n   \nLine 2\n",
    )

    result = normalizer.normalize(
        ocrResult,
    )

    assert result.cleanedLines == [
        "Line 1",
        "Line 2",
    ]
    assert result.cleanedText == "Line 1\nLine 2"


def testNormalizeCollapsesRepeatedSpaces() -> None:
    normalizer = TextNormalizer()
    ocrResult = OcrResult(
        rawText="ACME    Market\nTotal     19.99",
    )

    result = normalizer.normalize(
        ocrResult,
    )

    assert result.cleanedLines == [
        "ACME Market",
        "Total 19.99",
    ]


def testNormalizePreservesMeaningfulContentOrder() -> None:
    normalizer = TextNormalizer()
    ocrResult = OcrResult(
        rawText="Vendor\n2026-03-15\nCoffee\nEUR 4.50",
    )

    result = normalizer.normalize(
        ocrResult,
    )

    assert result.cleanedLines == [
        "Vendor",
        "2026-03-15",
        "Coffee",
        "EUR 4.50",
    ]
    assert result.cleanedText == "Vendor\n2026-03-15\nCoffee\nEUR 4.50"
    assert result.rawText == "Vendor\n2026-03-15\nCoffee\nEUR 4.50"
