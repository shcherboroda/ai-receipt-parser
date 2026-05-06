#!/usr/bin/env python3

import argparse
import shutil
import sys
from pathlib import Path

from openpyxl import load_workbook

PROJECT_ROOT = Path(
    __file__,
).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(
        0,
        str(PROJECT_ROOT),
    )

from app.core.export.excelWriter import ExcelWriter
from app.core.export.objectWorkbookResolver import ObjectWorkbookResolver
from app.core.artifactStorage import ArtifactStorage
from app.services.processWorkbookPackage import ProcessWorkbookPackageService

_DEBUG_OUTPUT_DIR = "artifacts/dev"
_DIFF_SHEET_NAME = "__AI_IMPORT_DIFF__"


def _resolveDevCause(
    response,
) -> str | None:
    candidates: list[str] = []
    candidates.extend(
        response.errors,
    )
    candidates.extend(
        response.warnings,
    )
    for document in response.processedDocuments:
        candidates.extend(
            document.notes,
        )

    for candidate in candidates:
        lowered = candidate.lower()
        if "429" in lowered or "quota" in lowered:
            return "Gemini request failed with status 429"
        if (
            "invalid api key" in lowered
            or "api key is not configured" in lowered
            or "401" in lowered
            or "403" in lowered
        ):
            return "Gemini API key is invalid or missing"
        if "timeout" in lowered or "timed out" in lowered:
            return "Gemini request timed out"
        if "failed to write to workbook" in lowered or "workbook write" in lowered:
            return candidate

    return None


def _copyWorkbookForDebug(
    workbookPath: Path,
) -> Path:
    outputDir = PROJECT_ROOT / _DEBUG_OUTPUT_DIR
    outputDir.mkdir(
        parents=True,
        exist_ok=True,
    )
    outputPath = outputDir / workbookPath.name
    shutil.copy2(
        workbookPath,
        outputPath,
    )
    return outputPath


def _buildRowWritePlan(
    workbookPath: Path,
    rows: list,
) -> list[dict[str, object]]:
    workbook = load_workbook(
        workbookPath,
    )
    writer = ExcelWriter()
    writePlan: list[dict[str, object]] = []

    for row in rows:
        worksheet = writer._resolveWorksheet(
            workbook,
            row.category,
        )
        headerRowIndex = writer._resolveHeaderRowIndex(
            worksheet,
        )
        columnMap = writer._buildColumnMap(
            worksheet,
            headerRowIndex,
        )
        dataBlock = writer._resolveDataBlockInfo(
            worksheet,
            headerRowIndex,
            columnMap,
        )
        appendRowIndex = writer._resolveAppendRowIndex(
            dataBlock,
        )
        writePlan.append(
            {
                "sourceFile": row.values.get(
                    "sourceFileName",
                ),
                "sheetName": worksheet.title,
                "rowNumber": appendRowIndex,
                "itemName": row.values.get(
                    "itemName",
                ),
                "amount": row.values.get(
                    "itemAmount",
                ),
                "category": row.values.get(
                    "itemCategory",
                ),
            },
        )
        worksheet.insert_rows(
            appendRowIndex,
            1,
        )

    return writePlan


def _appendDiffSheet(
    workbookPath: Path,
    writePlan: list[dict[str, object]],
) -> dict[str, object]:
    workbook = load_workbook(
        workbookPath,
    )
    if _DIFF_SHEET_NAME in workbook.sheetnames:
        del workbook[_DIFF_SHEET_NAME]

    worksheet = workbook.create_sheet(
        _DIFF_SHEET_NAME,
    )
    worksheet.append(
        [
            "sourceFile",
            "sheetName",
            "rowNumber",
            "itemName",
            "amount",
            "category",
        ],
    )
    for entry in writePlan:
        worksheet.append(
            [
                entry["sourceFile"],
                entry["sheetName"],
                entry["rowNumber"],
                entry["itemName"],
                entry["amount"],
                entry["category"],
            ],
        )

    saveDiagnostics = {
        "finalSavedWorkbookPath": str(
            workbookPath,
        ),
        "workbookObjectIdBeforeSave": id(
            workbook,
        ),
        "sheetnamesBeforeSave": list(
            workbook.sheetnames,
        ),
        "diffSheetPresentBeforeSave": (
            _DIFF_SHEET_NAME in workbook.sheetnames
        ),
    }
    workbook.save(
        workbookPath,
    )
    saveDiagnostics["diffSheetRows"] = len(
        writePlan,
    )
    return saveDiagnostics


def _findLatestArtifactDir() -> Path | None:
    artifactsRoot = PROJECT_ROOT / "artifacts"
    if not artifactsRoot.exists():
        return None

    candidateDirs = [
        path
        for path in artifactsRoot.iterdir()
        if path.is_dir()
        and path.name != "dev"
    ]
    if not candidateDirs:
        return None

    return max(
        candidateDirs,
        key=lambda path: path.stat().st_mtime,
    )


def _syncArtifactWorkbookCopies(
    artifactDir: Path | None,
    sourceWorkbookPath: Path,
    originalWorkbookSnapshotPath: Path,
    finalWorkbookPath: Path,
) -> None:
    if artifactDir is None or not artifactDir.exists():
        return

    storage = ArtifactStorage()
    originalArtifactName, updatedArtifactName = storage._buildWorkbookArtifactNames(
        sourceWorkbookPath,
    )

    if originalWorkbookSnapshotPath.exists():
        shutil.copy2(
            originalWorkbookSnapshotPath,
            artifactDir / originalArtifactName,
        )
    if finalWorkbookPath.exists():
        shutil.copy2(
            finalWorkbookPath,
            artifactDir / updatedArtifactName,
        )


def _workbooksDiffer(
    originalWorkbookPath: Path,
    updatedWorkbookPath: Path,
) -> bool:
    if not originalWorkbookPath.exists() or not updatedWorkbookPath.exists():
        return False

    return originalWorkbookPath.read_bytes() != updatedWorkbookPath.read_bytes()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run production faktura workbook flow on a copied workbook and add debug diff sheet",
    )
    parser.add_argument(
        "--workbook",
        required=True,
        help="Path to existing client workbook",
    )
    parser.add_argument(
        "faktury",
        nargs="+",
        help="One or more faktura PDF paths",
    )
    args = parser.parse_args()

    workbookPath = Path(
        args.workbook,
    )
    if not workbookPath.exists():
        raise FileNotFoundError(
            f"Workbook not found: {args.workbook}",
        )

    fakturaPaths = [
        Path(
            path,
        )
        for path in args.faktury
    ]
    for fakturaPath in fakturaPaths:
        if not fakturaPath.exists():
            raise FileNotFoundError(
                f"Faktura not found: {fakturaPath}",
            )

    resolver = ObjectWorkbookResolver()
    resolvedWorkbookPath = resolver.resolveWorkbookPath(
        str(workbookPath),
    )
    debugWorkbookPath = _copyWorkbookForDebug(
        resolvedWorkbookPath,
    )
    preWriteWorkbookPath = debugWorkbookPath.with_name(
        f"{debugWorkbookPath.stem}__prewrite{debugWorkbookPath.suffix}",
    )
    shutil.copy2(
        debugWorkbookPath,
        preWriteWorkbookPath,
    )

    service = ProcessWorkbookPackageService()
    response = service.processWorkbookPackage(
        workbookPath=str(debugWorkbookPath),
        documentPaths=[
            str(path)
            for path in fakturaPaths
        ],
        sourceFileNames=[
            path.name
            for path in fakturaPaths
        ],
    )
    artifactDirAfter = _findLatestArtifactDir()
    updatedWorkbookPath = Path(
        response.workbookPath,
    )

    writtenRows = [
        row
        for document in response.processedDocuments
        for row in document.rows
    ]
    writePlan = _buildRowWritePlan(
        preWriteWorkbookPath,
        writtenRows,
    )
    saveDiagnostics = _appendDiffSheet(
        updatedWorkbookPath,
        writePlan,
    )
    _syncArtifactWorkbookCopies(
        artifactDir=artifactDirAfter,
        sourceWorkbookPath=debugWorkbookPath,
        originalWorkbookSnapshotPath=preWriteWorkbookPath,
        finalWorkbookPath=updatedWorkbookPath,
    )
    workbookDiffers = _workbooksDiffer(
        preWriteWorkbookPath,
        updatedWorkbookPath,
    )

    touchedSheets = sorted(
        {
            str(
                entry["sheetName"],
            )
            for entry in writePlan
        },
    )

    print(f"status: {response.status}")
    print(f"friendlyMessage: {response.friendlyMessage}")
    print(f"rowsWritten: {response.rowsWritten}")
    print(f"workbookChanged: {'yes' if workbookDiffers else 'no'}")
    print(f"failedToCategorizeDocuments: {response.failedToCategorizeDocuments}")
    print(f"touchedSheets: {touchedSheets}")
    print(f"outputWorkbook: {updatedWorkbookPath}")
    devCause = _resolveDevCause(
        response,
    )
    if devCause is not None:
        print(f"devCause: {devCause}")
    preWriteWorkbookPath.unlink(
        missing_ok=True,
    )


if __name__ == "__main__":
    main()
