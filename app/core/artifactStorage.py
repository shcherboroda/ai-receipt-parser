import json
import shutil
from decimal import Decimal
from datetime import UTC
from datetime import datetime
from pathlib import Path
from typing import Any

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

from app.core.export.excelWriter import ExcelWriter
from app.core.models.apiModels import ProcessWorkbookPackageResponse


class ArtifactStorage:
    def __init__(self):
        self.artifactsDir = Path("artifacts")
        self.artifactsDir.mkdir(exist_ok=True)

    def createRunArtifacts(
        self,
        workbookPath: str,
        updatedWorkbookPath: str,
        documentPaths: list[str],
        response: ProcessWorkbookPackageResponse,
        allRows: list[Any],
        originalWorkbookSnapshotPath: str | None = None,
    ) -> str:
        """Create and store artifacts for a processing run."""
        runId = datetime.now(UTC).strftime('%Y%m%dT%H%M%S')
        runDir = self.artifactsDir / runId
        runDir.mkdir(exist_ok=True)

        # Store original workbook copy
        originalWorkbookPath = Path(
            originalWorkbookSnapshotPath or workbookPath,
        )
        originalArtifactName, updatedArtifactName = self._buildWorkbookArtifactNames(
            workbookPath,
        )
        if originalWorkbookPath.exists():
            shutil.copy2(
                originalWorkbookPath,
                runDir / originalArtifactName,
            )

        # Store original source documents
        for docPath in documentPaths:
            docPathObj = Path(docPath)
            if docPathObj.exists():
                shutil.copy2(docPathObj, runDir / f"original_{docPathObj.name}")

        diff = self._createSemanticDiff(
            allRows,
            originalWorkbookSnapshotPath=originalWorkbookSnapshotPath,
        )

        # Store parse summary JSON
        parseSummary = response.model_dump(
            mode="json",
        )
        parseSummary["runSummary"] = {
            "status": response.status,
            "processedDocuments": len(
                response.processedDocuments,
            ),
            "failedDocuments": len(
                response.failedDocuments,
            ),
            "failedToCategorizeDocuments": response.failedToCategorizeDocuments,
            "workbookChanged": response.workbookChanged,
            "rowsWritten": response.rowsWritten,
            "friendlyMessage": response.friendlyMessage,
        }
        parseSummary["workbookWriteDebugSummary"] = {
            "resolvedRows": len(diff),
            "insertedBeforeSummaryCount": sum(
                1
                for entry in diff
                if entry.get("insertedBeforeSummary")
            ),
            "unresolvedRows": sum(
                1
                for entry in diff
                if not entry.get("resolved")
            ),
        }
        with open(runDir / "parse_summary.json", "w", encoding="utf-8") as f:
            json.dump(
                parseSummary,
                f,
                indent=2,
                ensure_ascii=False,
            )

        # Store updated workbook copy (after processing)
        updatedWorkbookPathObj = Path(
            updatedWorkbookPath,
        )
        if updatedWorkbookPathObj.exists():
            shutil.copy2(
                updatedWorkbookPathObj,
                runDir / updatedArtifactName,
            )

        # Create and store semantic workbook diff
        with open(runDir / "workbook_diff.json", "w", encoding="utf-8") as f:
            json.dump(
                diff,
                f,
                indent=2,
                ensure_ascii=False,
                default=self._jsonDefault,
            )

        return str(runDir)

    def _buildWorkbookArtifactNames(
        self,
        workbookPath: str | Path,
    ) -> tuple[str, str]:
        workbookPathObj = Path(
            workbookPath,
        )
        baseName = workbookPathObj.stem
        suffix = workbookPathObj.suffix or ".xlsx"
        return (
            f"{baseName}_original{suffix}",
            f"{baseName}_updated{suffix}",
        )

    def _createSemanticDiff(
        self,
        rows: list[Any],
        originalWorkbookSnapshotPath: str | None = None,
    ) -> list[dict[str, Any]]:
        """Create semantic diff describing appended rows."""
        snapshotPath = None if originalWorkbookSnapshotPath is None else Path(
            originalWorkbookSnapshotPath,
        )
        if snapshotPath is None or not snapshotPath.exists():
            return [
                {
                    "sheetName": self._resolveSheetName(row.category),
                    "action": "appendRow",
                    "resolved": False,
                    "resolutionNote": "Original workbook snapshot unavailable; resolved insert coordinates could not be reconstructed.",
                    "writtenValues": row.values,
                }
                for row in rows
            ]

        workbook = load_workbook(
            snapshotPath,
        )
        writer = ExcelWriter()
        diff = []
        for row in rows:
            worksheet = writer._resolveWorksheet(
                workbook,
                row.category,
            )
            templateSpec = writer._resolveTemplateSpec(
                worksheet,
            )
            headerRowIndex = writer._resolveHeaderRowIndex(
                worksheet,
                templateSpec,
            )
            columnMap = writer._buildColumnMap(
                worksheet,
                headerRowIndex,
                templateSpec,
            )
            dataBlock = writer._resolveDataBlockInfo(
                worksheet,
                headerRowIndex,
                columnMap,
                templateSpec,
            )
            resolvedInsertRow = writer._resolveAppendRowIndex(
                dataBlock,
            )
            summaryRowBefore = dataBlock.summaryRow
            insertedBeforeSummary = (
                summaryRowBefore is not None
                and resolvedInsertRow >= summaryRowBefore
            )
            summaryRowAfter = (
                None
                if summaryRowBefore is None
                else summaryRowBefore + (
                    1 if insertedBeforeSummary else 0
                )
            )
            writtenColumns = {
                fieldName: get_column_letter(
                    columnIndex,
                )
                for fieldName, columnIndex in columnMap.items()
                if row.values.get(
                    fieldName,
                ) not in (
                    None,
                    "",
                )
            }

            diff.append(
                {
                    "sheetName": worksheet.title,
                    "action": (
                        "insertBeforeSummary"
                        if insertedBeforeSummary
                        else "appendAfterLastExistingItem"
                    ),
                    "resolved": True,
                    "resolvedInsertRow": resolvedInsertRow,
                    "summaryRowBefore": summaryRowBefore,
                    "summaryRowAfter": summaryRowAfter,
                    "lastExistingItemRow": dataBlock.lastExistingItemRow,
                    "dataStartRow": dataBlock.firstDataRow,
                    "writtenColumns": writtenColumns,
                    "writtenValues": row.values,
                },
            )

            if insertedBeforeSummary:
                worksheet.insert_rows(
                    resolvedInsertRow,
                    1,
                )
            for fieldName, value in row.values.items():
                columnIndex = columnMap.get(
                    fieldName,
                )
                if columnIndex is None:
                    continue
                worksheet.cell(
                    row=resolvedInsertRow,
                    column=columnIndex,
                ).value = value
        return diff

    def _resolveSheetName(self, category: str) -> str:
        """Resolve sheet name from category (matches ExcelWriter logic)."""
        sheetNames = {
            "materiały widoczne": "Koszty - MATERIAŁY WIDOCZNE",
            "materiały niewidoczne": "Koszty - Materiały NIEWIDOCZNE",
            "usługi": "Koszty - Usługi",
            "robocizna": "Koszty - Robocizna",
            "inne": "Koszty - Inne",
        }
        return sheetNames.get(category, sheetNames["inne"])

    def _jsonDefault(
        self,
        value: Any,
    ) -> Any:
        if isinstance(
            value,
            Decimal,
        ):
            return str(
                value,
            )

        raise TypeError(
            f"Object of type {type(value).__name__} is not JSON serializable",
        )
