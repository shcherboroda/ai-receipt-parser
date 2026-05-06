from app.core.extract.itemLinePreparser import ItemLinePreparser


def testPreparseUsesLastAmountAndStripsLeadingSku() -> None:
    preparser = ItemLinePreparser()

    result = preparser.preparse(
        [
            "123456 Baton róż 2,99 5,99",
        ],
    )

    assert result == [
        {
            "candidateId": "candidate-1",
            "rawLine": "123456 Baton róż 2,99 5,99",
            "nameCandidate": "Baton róż 2,99",
            "amountCandidate": "5.99",
        },
    ]


def testPreparseKeepsSingleItemAmountEvenWhenItCouldMatchDocumentTotal() -> None:
    preparser = ItemLinePreparser()

    result = preparser.preparse(
        [
            "Latte 19,99",
        ],
    )

    assert result == [
        {
            "candidateId": "candidate-1",
            "rawLine": "Latte 19,99",
            "nameCandidate": "Latte",
            "amountCandidate": "19.99",
        },
    ]


def testPreparseUsesTrailingOcrFuzzyAmountWhenLastTokenHasThreeDecimals() -> None:
    preparser = ItemLinePreparser()

    result = preparser.preparse(
        [
            "016624 pufa róż.war tal 09.58 269.854",
        ],
    )

    assert result == [
        {
            "candidateId": "candidate-1",
            "rawLine": "016624 pufa róż.war tal 09.58 269.854",
            "nameCandidate": "pufa róż.war tal",
            "amountCandidate": "269.85",
            "numericTokens": "09.58, 269.854",
            "selectedAmountToken": "269.854",
            "selectedAmountReason": "used trailing OCR-fuzzy token with 3 decimals and trimmed it to 2 decimals",
        },
    ]
