from app.core.extract.itemLineCandidateExtractor import ItemLineCandidateExtractor


def testExtractKeepsPlausibleItemLinesAndSkipsObviousNonItemLines() -> None:
    extractor = ItemLineCandidateExtractor()

    result = extractor.extract(
        [
            "Paragon fiskalny",
            "Data: 19.03.2026",
            "016624 pufa róż.war tal 09.58 269.854",
            "KARTA 269,85",
            "SPRZEDAZ OPODATKOWANA PTU A 90,46",
            "Sok jabłkowy 5,99",
            "Suma 275,84",
        ],
    )

    assert result == [
        "016624 pufa róż.war tal 09.58 269.854",
        "Sok jabłkowy 5,99",
    ]


def testExtractRejectsOcrLikeSummaryAndTaxVariants() -> None:
    extractor = ItemLineCandidateExtractor()

    result = extractor.extract(
        [
            "Pufa róż.war tal 269,85",
            "SUNA PIU",
            "SUMA PTU A 90,46",
            "KWOTA PTU B 12,34",
            "SPRZEDAŻ OPODATKOWANA 90,46",
            "DO ZAPŁATY 269,85",
            "ROZLICZENIE KARTA 269,85",
        ],
    )

    assert result == [
        "Pufa róż.war tal 269,85",
    ]
