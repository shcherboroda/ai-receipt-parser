from datetime import datetime, timezone

import pytest
from openpyxl import Workbook
from openpyxl import load_workbook

from app.core.export.excelRowMapper import ExcelRowMapper
from app.core.export.excelWriter import ExcelWriter
from app.core.export.objectWorkbookResolver import ObjectWorkbookResolver
from app.core.models.pipelineContext import PipelineContext
from app.core.models.pipelineModels import OcrResult
from app.core.models.pipelineModels import ParsedDocument
from app.core.models.pipelineModels import ParsedItem


def _createObjectWorkbook(path) -> None:
    workbook = Workbook()
    visibleSheet = workbook.active
    visibleSheet.title = "Koszty - MATERIAŁY WIDOCZNE"
    for sheetName in [
        "Koszty - Materiały NIEWIDOCZNE",
        "Koszty - Usługi",
        "Koszty - Robocizna",
    ]:
        workbook.create_sheet(
            sheetName,
        )

    for worksheet in workbook.worksheets:
        worksheet.append(
            [
                "Data",
                "Dostawca",
                "Typ dokumentu",
                "Waluta",
                "Kwota brutto dokumentu",
                "Nazwa pozycji",
                "Ilość",
                "Jednostka",
                "Cena jednostkowa brutto",
                "Wartość brutto",
                "Kategoria",
                "Plik źródłowy",
                "Surowa linia",
                "Tekst źródłowy",
                "Pewność",
                "Tryb parsowania",
                "Dodano",
            ],
        )
        worksheet.append(
            [
                "RAZEM",
            ] + [None] * 15 + ["=SUM(J2:J2)"]
        )

    workbook.save(
        path,
    )


def _createClientStyleWorkbook(path) -> None:
    workbook = Workbook()
    visibleSheet = workbook.active
    visibleSheet.title = "Koszty - MATERIAŁY WIDOCZNE"
    invisibleSheet = workbook.create_sheet(
        "Koszty - Materiały NIEWIDOCZNE",
    )
    serviceSheet = workbook.create_sheet(
        "Koszty - Usługi",
    )
    workbook.create_sheet(
        "Koszty - Łącznie",
    )

    visibleSheet["A1"] = "MATERIAŁY WIDOCZNE"
    visibleSheet["A2"] = "Opis"
    visibleSheet["C2"] = "Ilość"
    visibleSheet["D2"] = "Podsuma"
    visibleSheet["A3"] = "Item 1"
    visibleSheet["D3"] = 10
    visibleSheet["A4"] = "Item 2"
    visibleSheet["D4"] = 20
    visibleSheet["A5"] = "Razem"
    visibleSheet["D5"] = "=SUM(D3:D4)"
    visibleSheet["D6"] = "=SUM(D3:D4)"

    invisibleSheet["A1"] = "Materiały NIEWIDOCZNE"
    invisibleSheet["A2"] = "Opis"
    invisibleSheet["C2"] = "Ilość"
    invisibleSheet["D2"] = "Podsuma"
    invisibleSheet["A3"] = "Item 1"
    invisibleSheet["D3"] = 5
    invisibleSheet["A7"] = "Razem"
    invisibleSheet["D7"] = "=SUM(D3:D6)"

    serviceSheet["A1"] = "Usługi"
    serviceSheet["A2"] = "Opis"
    serviceSheet["C2"] = "Podsuma"
    serviceSheet["A3"] = "Item 1"
    serviceSheet["C3"] = 50
    serviceSheet["A4"] = "Razem"
    serviceSheet["C4"] = "=SUM(C3:C3)"

    workbook.save(
        path,
    )


def testObjectWorkbookResolverValidatesXlsxPath() -> None:
    resolver = ObjectWorkbookResolver()

    result = resolver.resolveWorkbookPath(
        "exports/object-1.xlsx",
    )

    assert result.as_posix().endswith(
        "exports/object-1.xlsx",
    )


def testExcelRowMapperGroupsByTargetCategory() -> None:
    mapper = ExcelRowMapper()
    context = PipelineContext(
        sourceFileName="invoice.pdf",
        ocrResult=OcrResult(
            rawText="invoice text",
            lines=[],
        ),
        parsedDocument=ParsedDocument(
            documentType="invoice",
            issueDate="2026-03-15",
            vendorName="Bud-Max",
            currency="PLN",
            totalGross="123.00",
            items=[
                ParsedItem(
                    name="Farba",
                    quantity="2",
                    unit="szt",
                    unitGross="20.00",
                    lineGross="40.00",
                    category="materiały widoczne",
                    rawLine="Farba 2 szt 20,00 40,00",
                    sourceText="Farba 2 szt 20,00 40,00",
                    confidence=1.0,
                ),
                ParsedItem(
                    name="Transport",
                    amount="83.00",
                    category="unknown",
                    rawLine="Transport 83,00",
                    sourceText="Transport 83,00",
                ),
            ],
        ),
        notes=[
            "structured invoice parsed",
            "llm category assignment applied",
        ],
    )

    rows = mapper.mapRows(
        context,
        createdAt=datetime(
            2026,
            3,
            20,
            14,
            5,
            tzinfo=timezone.utc,
        ),
    )

    assert rows[0].category == "materiały widoczne"
    assert rows[0].values["quantity"] == "2"
    assert rows[0].values["unitGross"] == "20.00"
    assert rows[0].values["itemAmount"] == "40.00"
    assert rows[0].values["parseMode"] == "structured-invoice"
    assert rows[1].category == "inne"


def testExcelRowMapperCreatesFallbackDocumentRow() -> None:
    mapper = ExcelRowMapper()
    context = PipelineContext(
        sourceFileName="receipt.pdf",
        ocrResult=OcrResult(
            rawText="source text",
            lines=[],
        ),
        parsedDocument=ParsedDocument(
            documentType="receipt",
            issueDate="2026-03-15",
            vendorName="Action",
            currency="PLN",
            totalGross="12.50",
            items=[],
        ),
        notes=[],
    )

    rows = mapper.mapRows(
        context,
        createdAt=datetime(
            2026,
            3,
            20,
            14,
            5,
            tzinfo=timezone.utc,
        ),
    )

    assert len(
        rows,
    ) == 1
    assert rows[0].category == "inne"
    assert rows[0].values["itemName"] == "receipt"
    assert rows[0].values["itemAmount"] == "12.50"
    assert rows[0].values["sourceText"] == "source text"


def testExcelWriterAppendsToCategorySheetsAndCreatesInneSheet(
    tmp_path,
) -> None:
    workbookPath = tmp_path / "object.xlsx"
    _createObjectWorkbook(
        workbookPath,
    )
    writer = ExcelWriter()

    result = writer.appendRows(
        workbookPath,
        [
            type(
                "Row",
                (),
                {
                    "category": "materiały widoczne",
                    "values": {
                        "issueDate": "2026-03-15",
                        "vendorName": "Bud-Max",
                        "documentType": "invoice",
                        "currency": "PLN",
                        "documentTotalGross": "123.00",
                        "itemName": "Farba",
                        "quantity": "2",
                        "unit": "szt",
                        "unitGross": "20.00",
                        "itemAmount": "40.00",
                        "itemCategory": "materiały widoczne",
                        "sourceFileName": "invoice.pdf",
                        "rawLine": "Farba 2 szt 20,00 40,00",
                        "sourceText": "Farba 2 szt 20,00 40,00",
                        "confidence": 1.0,
                        "parseMode": "structured-invoice",
                        "createdAt": "2026-03-20T14:05:00+00:00",
                    },
                },
            )(),
            type(
                "Row",
                (),
                {
                    "category": "inne",
                    "values": {
                        "issueDate": "2026-03-15",
                        "vendorName": "Bud-Max",
                        "documentType": "invoice",
                        "currency": "PLN",
                        "documentTotalGross": "123.00",
                        "itemName": "Transport",
                        "quantity": None,
                        "unit": None,
                        "unitGross": None,
                        "itemAmount": "83.00",
                        "itemCategory": "inne",
                        "sourceFileName": "invoice.pdf",
                        "rawLine": "Transport 83,00",
                        "sourceText": "Transport 83,00",
                        "confidence": None,
                        "parseMode": "structured-invoice",
                        "createdAt": "2026-03-20T14:05:00+00:00",
                    },
                },
            )(),
        ],
    )

    workbook = load_workbook(
        workbookPath,
    )
    visibleSheet = workbook["Koszty - MATERIAŁY WIDOCZNE"]

    assert visibleSheet["A2"].value == "2026-03-15"
    assert visibleSheet["F2"].value == "Farba"
    assert visibleSheet["J2"].value == "40.00"
    assert visibleSheet["K2"].value == "materiały widoczne"
    assert visibleSheet["Q3"].value == "=SUM(J2:J2)"
    assert result.writtenRows == 1
    assert result.skippedRows == 1
    assert result.skippedCategories == ["inne"]
    assert result.skippedSheets == ["Koszty - Inne"]
    assert "Koszty - Inne" not in workbook.sheetnames


def testExcelWriterCreatesMissingCategorySheetFromTemplate(
    tmp_path,
) -> None:
    """Test that missing category sheets are created by copying from existing template."""
    workbookPath = tmp_path / "template.xlsx"
    workbook = Workbook()
    # Create only one category sheet as template
    templateSheet = workbook.active
    templateSheet.title = "Koszty - MATERIAŁY WIDOCZNE"
    templateSheet.append(["Header1", "Header2"])
    templateSheet.append(["Data1", "Data2"])

    workbook.save(workbookPath)
    writer = ExcelWriter()

    # Try to append to a missing category - should create sheet by copying template
    writer.appendRows(
        workbookPath,
        [
            type(
                "Row",
                (),
                {
                    "category": "usługi",
                    "values": {
                        "issueDate": "2026-03-15",
                        "vendorName": "Test Vendor",
                        "itemName": "Test Service",
                        "itemAmount": "100.00",
                        "itemCategory": "usługi",
                        "sourceFileName": "test.pdf",
                    },
                },
            )(),
        ],
    )

    workbook = load_workbook(workbookPath)
    # Should have both original and new sheets
    assert "Koszty - MATERIAŁY WIDOCZNE" in workbook.sheetnames
    assert "Koszty - Usługi" in workbook.sheetnames

    newSheet = workbook["Koszty - Usługi"]
    # Should have copied headers from template
    assert newSheet["A1"].value == "Header1"
    assert newSheet["B1"].value == "Header2"
    # And appended the new row
    assert newSheet["A3"].value == "2026-03-15"  # Row 3 because headers are in 1-2


def testExcelWriterCreatesMissingCategorySheetWithFallbackHeaders(
    tmp_path,
) -> None:
    """Test that ValueError is raised when no template sheets exist to create missing category sheet."""
    workbookPath = tmp_path / "empty.xlsx"
    workbook = Workbook()
    # Keep the default sheet but rename it to something non-category
    workbook.active.title = "Dummy"
    workbook.save(workbookPath)

    writer = ExcelWriter()

    # Try to append to a category - should raise ValueError since no template exists
    with pytest.raises(ValueError, match="Workbook does not contain any category template sheets"):
        writer.appendRows(
            workbookPath,
            [
                type(
                    "Row",
                    (),
                    {
                        "category": "robocizna",
                        "values": {
                            "issueDate": "2026-03-15",
                            "vendorName": "Test Vendor",
                            "itemName": "Test Work",
                            "itemAmount": "200.00",
                            "itemCategory": "robocizna",
                            "sourceFileName": "test.pdf",
                        },
                    },
                )(),
            ],
        )


def testExcelWriterReturnsExistingCategorySheet(
    tmp_path,
) -> None:
    """Test that _resolveWorksheet returns existing sheet when category sheet already exists."""
    workbookPath = tmp_path / "existing.xlsx"
    workbook = Workbook()
    existingSheet = workbook.active
    existingSheet.title = "Koszty - MATERIAŁY WIDOCZNE"
    existingSheet.append(["Existing", "Data"])
    workbook.save(workbookPath)

    writer = ExcelWriter()

    # Append to existing category
    writer.appendRows(
        workbookPath,
        [
            type(
                "Row",
                (),
                {
                    "category": "materiały widoczne",
                    "values": {
                        "issueDate": "2026-03-15",
                        "vendorName": "Test Vendor",
                        "itemName": "Test Item",
                        "itemAmount": "50.00",
                        "itemCategory": "materiały widoczne",
                        "sourceFileName": "test.pdf",
                    },
                },
            )(),
        ],
    )

    workbook = load_workbook(workbookPath)
    sheet = workbook["Koszty - MATERIAŁY WIDOCZNE"]
    # Should have original data plus new row
    assert sheet["A1"].value == "Existing"
    assert sheet["A2"].value == "Data"
    assert sheet["A3"].value == "2026-03-15"  # New row appended


def testExcelWriterAppendsBeforeSummaryAndRefreshesServiceFormula(
    tmp_path,
) -> None:
    workbookPath = tmp_path / "client.xlsx"
    _createClientStyleWorkbook(
        workbookPath,
    )
    writer = ExcelWriter()

    writer.appendRows(
        workbookPath,
        [
            type(
                "Row",
                (),
                {
                    "category": "usługi",
                    "values": {
                        "itemName": "Transport",
                        "itemAmount": "75.00",
                    },
                },
            )(),
        ],
    )

    workbook = load_workbook(
        workbookPath,
        data_only=False,
    )
    sheet = workbook["Koszty - Usługi"]
    assert sheet["A4"].value == "Transport"
    assert sheet["C4"].value == "75.00"
    assert sheet["A5"].value == "Razem"
    assert sheet["C5"].value == "=SUM(C3:C4)"


def testExcelWriterUsesRealLastItemRowBeforeSummaryForInvisibleMaterials(
    tmp_path,
) -> None:
    workbookPath = tmp_path / "client.xlsx"
    _createClientStyleWorkbook(
        workbookPath,
    )
    writer = ExcelWriter()

    writer.appendRows(
        workbookPath,
        [
            type(
                "Row",
                (),
                {
                    "category": "materiały niewidoczne",
                    "values": {
                        "itemName": "Nowa pozycja",
                        "quantity": "2",
                        "itemAmount": "15.00",
                    },
                },
            )(),
        ],
    )

    workbook = load_workbook(
        workbookPath,
        data_only=False,
    )
    sheet = workbook["Koszty - Materiały NIEWIDOCZNE"]
    assert sheet["A4"].value == "Nowa pozycja"
    assert sheet["C4"].value == "2"
    assert sheet["D4"].value == "15.00"
    assert sheet["A7"].value == "Razem"
    assert sheet["D7"].value == "=SUM(D3:D4)"


def testExcelWriterRefreshesVisibleMaterialsSummaryBlockAndLinkedRefs(
    tmp_path,
) -> None:
    workbookPath = tmp_path / "client.xlsx"
    _createClientStyleWorkbook(
        workbookPath,
    )
    workbook = load_workbook(
        workbookPath,
    )
    totalSheet = workbook["Koszty - Łącznie"]
    totalSheet["C2"] = "='Koszty - MATERIAŁY WIDOCZNE'!D$5+'Koszty - MATERIAŁY WIDOCZNE'!D$6"
    workbook.save(
        workbookPath,
    )
    writer = ExcelWriter()

    writer.appendRows(
        workbookPath,
        [
            type(
                "Row",
                (),
                {
                    "category": "materiały widoczne",
                    "values": {
                        "itemName": "Nowy materiał",
                        "quantity": "1",
                        "itemAmount": "30.00",
                    },
                },
            )(),
        ],
    )

    workbook = load_workbook(
        workbookPath,
        data_only=False,
    )
    sheet = workbook["Koszty - MATERIAŁY WIDOCZNE"]
    totalSheet = workbook["Koszty - Łącznie"]
    assert sheet["A5"].value == "Nowy materiał"
    assert sheet["D5"].value == "30.00"
    assert sheet["A6"].value == "Razem"
    assert sheet["D6"].value == "=SUM(D3:D5)"
    assert sheet["D7"].value == 0
    assert totalSheet["C2"].value == "='Koszty - MATERIAŁY WIDOCZNE'!D$6+'Koszty - MATERIAŁY WIDOCZNE'!D$7"
