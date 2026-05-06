from copy import copy
from dataclasses import dataclass
from pathlib import Path

from openpyxl import Workbook
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from app.core.export.excelRowMapper import ExportRow


@dataclass(slots=True)
class AppendResult:
    writtenRows: int = 0
    skippedRows: int = 0
    skippedCategories: list[str] | None = None
    skippedSheets: list[str] | None = None
    warnings: list[str] | None = None

    def __post_init__(self) -> None:
        if self.skippedCategories is None:
            self.skippedCategories = []
        if self.skippedSheets is None:
            self.skippedSheets = []
        if self.warnings is None:
            self.warnings = []


@dataclass(slots=True)
class DataBlockInfo:
    headerRow: int
    firstDataRow: int
    lastExistingItemRow: int | None
    summaryRow: int | None
    summaryRows: list[int]


class ExcelWriter:
    CATEGORY_SHEET_NAMES = {
        "materiały widoczne": "Koszty - MATERIAŁY WIDOCZNE",
        "materiały niewidoczne": "Koszty - Materiały NIEWIDOCZNE",
        "usługi": "Koszty - Usługi",
        "robocizna": "Koszty - Robocizna",
        "inne": "Koszty - Inne",
    }
    HEADER_ALIASES = {
        "issueDate": [
            "IssueDate",
            "Data",
            "Data wystawienia",
            "Data dokumentu",
        ],
        "vendorName": [
            "VendorName",
            "Vendor",
            "Dostawca",
            "Kontrahent",
            "Sprzedawca",
        ],
        "documentType": [
            "DocumentType",
            "Typ dokumentu",
            "Rodzaj dokumentu",
        ],
        "currency": [
            "Currency",
            "Waluta",
        ],
        "documentTotalGross": [
            "DocumentTotalGross",
            "Kwota brutto dokumentu",
            "Brutto dokumentu",
            "Razem brutto",
        ],
        "itemName": [
            "ItemName",
            "Nazwa",
            "Pozycja",
            "Nazwa pozycji",
            "Towar/Usługa",
            "Towar / Usługa",
        ],
        "quantity": [
            "Quantity",
            "Ilość",
            "Ilosc",
        ],
        "unit": [
            "Unit",
            "Jm",
            "Jedn.",
            "Jednostka",
        ],
        "unitGross": [
            "UnitGross",
            "Cena brutto",
            "Cena jedn. brutto",
            "Cena jednostkowa brutto",
        ],
        "itemAmount": [
            "ItemAmount",
            "LineGross",
            "Wartość brutto",
            "Wartosc brutto",
            "Kwota brutto pozycji",
        ],
        "itemCategory": [
            "ItemCategory",
            "Kategoria",
        ],
        "sourceFileName": [
            "SourceFileName",
            "Plik źródłowy",
            "Plik zrodlowy",
        ],
        "rawLine": [
            "RawLine",
            "Surowa linia",
            "Wiersz źródłowy",
            "Wiersz zrodlowy",
        ],
        "sourceText": [
            "SourceText",
            "Tekst źródłowy",
            "Tekst zrodlowy",
        ],
        "confidence": [
            "Confidence",
            "Pewność",
        ],
        "parseMode": [
            "ParseMode",
            "Tryb parsowania",
        ],
        "createdAt": [
            "CreatedAt",
            "Dodano",
            "Utworzono",
        ],
    }
    SUMMARY_MARKERS = {
        "razem",
        "suma",
        "łącznie",
        "lacznie",
        "do zapłaty",
        "do zaplaty",
        "podsumowanie",
    }
    TEMPLATE_SPECS = {
        "Koszty - Usługi": {
            "headerRow": 2,
            "firstDataRow": 3,
            "fieldColumns": {
                "itemName": 1,
                "itemAmount": 3,
            },
        },
        "Koszty - Materiały NIEWIDOCZNE": {
            "headerRow": 2,
            "firstDataRow": 3,
            "fieldColumns": {
                "itemName": 1,
                "quantity": 3,
                "itemAmount": 4,
            },
        },
        "Koszty - MATERIAŁY WIDOCZNE": {
            "headerRow": 2,
            "firstDataRow": 3,
            "fieldColumns": {
                "itemName": 1,
                "quantity": 3,
                "itemAmount": 4,
            },
        },
        "Koszty - Robocizna": {
            "headerRow": 2,
            "firstDataRow": 3,
            "fieldColumns": {
                "itemName": 1,
                "itemAmount": 4,
            },
        },
        "Koszty - Inne": {
            "headerRow": 2,
            "firstDataRow": 3,
            "fieldColumns": {
                "itemName": 1,
                "quantity": 3,
                "itemAmount": 4,
            },
        },
    }

    def appendRows(
        self,
        workbookPath: str | Path,
        rows: list[ExportRow],
    ) -> AppendResult:
        path = Path(
            workbookPath,
        )
        workbook = load_workbook(
            path,
        ) if path.exists() else Workbook()
        result = AppendResult()

        if not path.exists():
            workbook.active.title = self.CATEGORY_SHEET_NAMES["inne"]

        for row in rows:
            if row.category == "inne":
                self._recordSkippedRow(
                    result,
                    row.category,
                    "Koszty - Inne",
                    "Skipped category 'inne': current workbook template does not support automatic writes to sheet 'Koszty - Inne'.",
                )
                continue

            worksheet = self._resolveWorksheet(
                workbook,
                row.category,
            )
            templateSpec = self._resolveTemplateSpec(
                worksheet,
            )
            headerRowIndex = self._resolveHeaderRowIndex(
                worksheet,
                templateSpec,
            )
            columnMap = self._buildColumnMap(
                worksheet,
                headerRowIndex,
                templateSpec,
            )
            dataBlock = self._resolveDataBlockInfo(
                worksheet,
                headerRowIndex,
                columnMap,
                templateSpec,
            )
            appendRowIndex = self._resolveAppendRowIndex(
                dataBlock,
            )
            summaryRowsBefore = list(
                dataBlock.summaryRows,
            )
            needsInsert = (
                dataBlock.summaryRow is not None
                and appendRowIndex >= dataBlock.summaryRow
            )

            if needsInsert:
                worksheet.insert_rows(
                    appendRowIndex,
                    1,
                )
                dataBlock = DataBlockInfo(
                    headerRow=dataBlock.headerRow,
                    firstDataRow=dataBlock.firstDataRow,
                    lastExistingItemRow=dataBlock.lastExistingItemRow,
                    summaryRow=(
                        None
                        if dataBlock.summaryRow is None
                        else dataBlock.summaryRow + 1
                    ),
                    summaryRows=[
                        rowIndex + 1
                        for rowIndex in dataBlock.summaryRows
                    ],
                )
            formattingSourceRowIndex = self._resolveFormattingSourceRowIndex(
                worksheet,
                appendRowIndex,
                headerRowIndex,
                columnMap,
            )
            self._copyRowFormatting(
                worksheet,
                appendRowIndex,
                formattingSourceRowIndex,
            )
            self._writeRowValues(
                worksheet,
                appendRowIndex,
                columnMap,
                row,
            )
            self._refreshSummaryFormulas(
                workbook,
                worksheet,
                columnMap,
                dataBlock,
                summaryRowsBefore,
                appendRowIndex,
            )
            result.writtenRows += 1

        workbook.save(
            path,
        )
        return result

    def _resolveWorksheet(
        self,
        workbook: Workbook,
        category: str,
    ) -> Worksheet:
        sheetName = self.CATEGORY_SHEET_NAMES[category]
        if sheetName in workbook.sheetnames:
            return workbook[sheetName]

        templateSheet = self._findTemplateSheet(
            workbook,
        )
        if templateSheet is None:
            raise ValueError(
                f"Workbook does not contain any category template sheets required to create missing worksheet: {sheetName}",
            )

        worksheet = workbook.copy_worksheet(
            templateSheet,
        )
        worksheet.title = sheetName
        return worksheet

    def _findTemplateSheet(
        self,
        workbook: Workbook,
    ) -> Worksheet | None:
        candidateSheets = [
            workbook[sheetName]
            for sheetName in self.CATEGORY_SHEET_NAMES.values()
            if sheetName in workbook.sheetnames
        ]
        if not candidateSheets:
            return None

        return min(
            candidateSheets,
            key=lambda worksheet: worksheet.max_row,
        )

    def _ensureFallbackHeaders(
        self,
        worksheet: Worksheet,
    ) -> None:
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

    def _resolveHeaderRowIndex(
        self,
        worksheet: Worksheet,
        templateSpec: dict[str, object] | None = None,
    ) -> int:
        if templateSpec is not None:
            return int(
                templateSpec["headerRow"],
            )

        if worksheet.max_row == 0:
            self._ensureFallbackHeaders(
                worksheet,
            )
            return 1

        bestRowIndex = 1
        bestScore = -1
        maxRowToInspect = min(
            worksheet.max_row,
            10,
        )
        for rowIndex in range(
            1,
            maxRowToInspect + 1,
        ):
            values = [
                self._normalizeHeaderValue(
                    cell.value,
                )
                for cell in worksheet[rowIndex]
            ]
            score = sum(
                1
                for aliases in self.HEADER_ALIASES.values()
                if any(
                    value in {
                        self._normalizeHeaderValue(
                            alias,
                        )
                        for alias in aliases
                    }
                    for value in values
                    if value
                )
            )
            if score > bestScore:
                bestScore = score
                bestRowIndex = rowIndex

        return bestRowIndex

    def _buildColumnMap(
        self,
        worksheet: Worksheet,
        headerRowIndex: int,
        templateSpec: dict[str, object] | None = None,
    ) -> dict[str, int]:
        if templateSpec is not None:
            return dict(
                templateSpec["fieldColumns"],
            )

        columnMap: dict[str, int] = {}
        headerCells = worksheet[headerRowIndex]

        for fieldName, aliases in self.HEADER_ALIASES.items():
            normalizedAliases = {
                self._normalizeHeaderValue(
                    alias,
                )
                for alias in aliases
            }
            for cell in headerCells:
                cellValue = self._normalizeHeaderValue(
                    cell.value,
                )
                if cellValue and cellValue in normalizedAliases:
                    columnMap[fieldName] = cell.column
                    break

        return columnMap

    def _resolveDataBlockInfo(
        self,
        worksheet: Worksheet,
        headerRowIndex: int,
        columnMap: dict[str, int],
        templateSpec: dict[str, object] | None = None,
    ) -> DataBlockInfo:
        firstDataRow = (
            int(
                templateSpec["firstDataRow"],
            )
            if templateSpec is not None
            else headerRowIndex + 1
        )
        summaryRow = None
        for rowIndex in range(
            firstDataRow,
            worksheet.max_row + 1,
        ):
            if self._isSummaryRow(
                worksheet,
                rowIndex,
            ):
                summaryRow = rowIndex
                break

        dataScanEnd = (
            summaryRow - 1
            if summaryRow is not None
            else worksheet.max_row
        )
        lastDataRow = None
        for rowIndex in range(
            dataScanEnd,
            firstDataRow - 1,
            -1,
        ):
            if self._isDataRow(
                worksheet,
                rowIndex,
                columnMap,
            ):
                lastDataRow = rowIndex
                break

        summaryRows: list[int] = []
        if summaryRow is not None:
            rowIndex = summaryRow
            while rowIndex <= worksheet.max_row and self._isSummaryRow(
                worksheet,
                rowIndex,
            ):
                summaryRows.append(
                    rowIndex,
                )
                rowIndex += 1

        return DataBlockInfo(
            headerRow=headerRowIndex,
            firstDataRow=firstDataRow,
            lastExistingItemRow=lastDataRow,
            summaryRow=summaryRow,
            summaryRows=summaryRows,
        )

    def _resolveAppendRowIndex(
        self,
        dataBlock: DataBlockInfo,
    ) -> int:
        if dataBlock.lastExistingItemRow is not None:
            return dataBlock.lastExistingItemRow + 1
        return dataBlock.firstDataRow

    def _isSummaryRow(
        self,
        worksheet: Worksheet,
        rowIndex: int,
    ) -> bool:
        values = []
        for cell in worksheet[rowIndex]:
            if isinstance(
                cell.value,
                str,
            ) and cell.value.strip().startswith("="):
                return True
            if cell.data_type == "f":
                return True
            if cell.value is not None:
                values.append(
                    str(
                        cell.value,
                    ).strip().lower(),
                )

        return any(
            value in self.SUMMARY_MARKERS
            for value in values
        )

    def _isDataRow(
        self,
        worksheet: Worksheet,
        rowIndex: int,
        columnMap: dict[str, int],
    ) -> bool:
        for columnIndex in columnMap.values():
            cellValue = worksheet.cell(
                row=rowIndex,
                column=columnIndex,
            ).value
            if cellValue not in (
                None,
                "",
            ):
                return True

        return False

    def _resolveFormattingSourceRowIndex(
        self,
        worksheet: Worksheet,
        appendRowIndex: int,
        headerRowIndex: int,
        columnMap: dict[str, int],
    ) -> int:
        for rowIndex in range(
            appendRowIndex - 1,
            headerRowIndex,
            -1,
        ):
            if self._isDataRow(
                worksheet,
                rowIndex,
                columnMap,
            ):
                return rowIndex

        return max(
            headerRowIndex + 1,
            appendRowIndex - 1,
        )

    def _copyRowFormatting(
        self,
        worksheet: Worksheet,
        targetRowIndex: int,
        sourceRowIndex: int,
    ) -> None:
        if sourceRowIndex < 1 or sourceRowIndex > worksheet.max_row:
            return

        worksheet.row_dimensions[targetRowIndex].height = worksheet.row_dimensions[sourceRowIndex].height
        for sourceCell in worksheet[sourceRowIndex]:
            targetCell = worksheet.cell(
                row=targetRowIndex,
                column=sourceCell.column,
            )
            if sourceCell.has_style:
                targetCell._style = copy(
                    sourceCell._style,
                )
            if sourceCell.number_format:
                targetCell.number_format = sourceCell.number_format
            if sourceCell.font:
                targetCell.font = copy(
                    sourceCell.font,
                )
            if sourceCell.fill:
                targetCell.fill = copy(
                    sourceCell.fill,
                )
            if sourceCell.border:
                targetCell.border = copy(
                    sourceCell.border,
                )
            if sourceCell.alignment:
                targetCell.alignment = copy(
                    sourceCell.alignment,
                )
            if sourceCell.protection:
                targetCell.protection = copy(
                    sourceCell.protection,
                )

    def _writeRowValues(
        self,
        worksheet: Worksheet,
        rowIndex: int,
        columnMap: dict[str, int],
        row: ExportRow,
    ) -> None:
        for fieldName, value in row.values.items():
            columnIndex = columnMap.get(
                fieldName,
            )
            if columnIndex is None:
                continue
            worksheet.cell(
                row=rowIndex,
                column=columnIndex,
            ).value = value

    def _normalizeHeaderValue(
        self,
        value: object,
    ) -> str:
        if value is None:
            return ""
        return str(
            value,
        ).strip().lower()

    def _resolveTemplateSpec(
        self,
        worksheet: Worksheet,
    ) -> dict[str, object] | None:
        return self.TEMPLATE_SPECS.get(
            worksheet.title,
        )

    def _refreshSummaryFormulas(
        self,
        workbook: Workbook,
        worksheet: Worksheet,
        columnMap: dict[str, int],
        dataBlock: DataBlockInfo,
        summaryRowsBefore: list[int],
        lastDataRow: int,
    ) -> None:
        if not dataBlock.summaryRows:
            return

        amountColumn = columnMap.get(
            "itemAmount",
        )
        if amountColumn is None:
            return

        if lastDataRow < dataBlock.firstDataRow:
            return

        amountColumnLetter = get_column_letter(
            amountColumn,
        )
        summaryFormula = (
            f"=SUM({amountColumnLetter}{dataBlock.firstDataRow}:{amountColumnLetter}{lastDataRow})"
        )
        primarySummaryRow = dataBlock.summaryRows[0]
        worksheet.cell(
            row=primarySummaryRow,
            column=amountColumn,
        ).value = summaryFormula

        for rowIndex in dataBlock.summaryRows[1:]:
            worksheet.cell(
                row=rowIndex,
                column=amountColumn,
            ).value = 0

        if summaryRowsBefore != dataBlock.summaryRows:
            self._retargetWorkbookSummaryRefs(
                workbook,
                worksheet.title,
                amountColumn,
                summaryRowsBefore,
                dataBlock.summaryRows,
            )

    def _retargetWorkbookSummaryRefs(
        self,
        workbook: Workbook,
        sheetName: str,
        amountColumn: int,
        oldRows: list[int],
        newRows: list[int],
    ) -> None:
        amountColumnLetter = get_column_letter(
            amountColumn,
        )
        replacements: list[tuple[str, str]] = []
        for oldRow, newRow in zip(
            oldRows,
            newRows,
        ):
            replacements.extend(
                self._buildReferenceReplacements(
                    sheetName,
                    amountColumnLetter,
                    oldRow,
                    newRow,
                ),
            )

        for worksheet in workbook.worksheets:
            for row in worksheet.iter_rows():
                for cell in row:
                    if cell.data_type != "f" or not isinstance(
                        cell.value,
                        str,
                    ):
                        continue
                    updatedValue = cell.value
                    placeholders: list[tuple[str, str]] = []
                    for index, (oldRef, _) in enumerate(
                        replacements,
                    ):
                        placeholder = f"__AI_REF_{index}__"
                        updatedValue = updatedValue.replace(
                            oldRef,
                            placeholder,
                        )
                        placeholders.append(
                            (
                                placeholder,
                                replacements[index][1],
                            ),
                        )
                    for placeholder, newRef in placeholders:
                        updatedValue = updatedValue.replace(
                            placeholder,
                            newRef,
                        )
                    cell.value = updatedValue

    def _buildReferenceReplacements(
        self,
        sheetName: str,
        amountColumnLetter: str,
        oldRow: int,
        newRow: int,
    ) -> list[tuple[str, str]]:
        prefixes = [
            f"'{sheetName}'!",
            f"{sheetName}!",
        ]
        oldTokens = [
            f"{amountColumnLetter}{oldRow}",
            f"${amountColumnLetter}${oldRow}",
            f"${amountColumnLetter}{oldRow}",
            f"{amountColumnLetter}${oldRow}",
        ]
        newTokens = [
            f"{amountColumnLetter}{newRow}",
            f"${amountColumnLetter}${newRow}",
            f"${amountColumnLetter}{newRow}",
            f"{amountColumnLetter}${newRow}",
        ]
        replacements: list[tuple[str, str]] = []
        for prefix in prefixes:
            for oldToken, newToken in zip(
                oldTokens,
                newTokens,
            ):
                replacements.append(
                    (
                        prefix + oldToken,
                        prefix + newToken,
                    ),
                )
        return replacements

    def _recordSkippedRow(
        self,
        result: AppendResult,
        category: str,
        sheetName: str,
        warning: str,
    ) -> None:
        result.skippedRows += 1
        if category not in result.skippedCategories:
            result.skippedCategories.append(
                category,
            )
        if sheetName not in result.skippedSheets:
            result.skippedSheets.append(
                sheetName,
            )
        result.warnings.append(
            warning,
        )
