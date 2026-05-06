import shutil
import tempfile
from pathlib import Path

from fastapi import APIRouter
from fastapi import File
from fastapi import Form
from fastapi import HTTPException
from fastapi import Request
from fastapi import UploadFile
from fastapi.responses import FileResponse
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

from app.api.routes.parseDocument import processWorkbookPackageService


router = APIRouter(
    tags=["client-portal"],
)
templates = Jinja2Templates(
    directory="app/templates",
)

DEFAULT_ALLOWED_CATEGORIES = [
    "materiały widoczne",
    "materiały niewidoczne",
    "usługi",
    "robocizna",
]
RUN_DOWNLOAD_FILES = {
    "parse_summary.json",
    "workbook_diff.json",
}


@router.get(
    "/client",
)
async def clientPortalForm(
    request: Request,
):
    return templates.TemplateResponse(
        request=request,
        name="client_portal_form.html",
        context={
            "defaultCategoriesText": ", ".join(
                DEFAULT_ALLOWED_CATEGORIES,
            ),
            "errorMessage": None,
        },
    )


@router.post(
    "/client/process",
)
async def clientPortalProcess(
    request: Request,
    workbook: UploadFile = File(...),
    documents: list[UploadFile] = File(...),
    allowedCategories: str = Form(""),
):
    if not workbook.filename or not workbook.filename.lower().endswith(".xlsx"):
        return templates.TemplateResponse(
            request=request,
            name="client_portal_form.html",
            context={
                "defaultCategoriesText": allowedCategories or ", ".join(
                    DEFAULT_ALLOWED_CATEGORIES,
                ),
                "errorMessage": "Workbook must be an .xlsx file.",
            },
            status_code=400,
        )

    if not documents:
        return templates.TemplateResponse(
            request=request,
            name="client_portal_form.html",
            context={
                "defaultCategoriesText": allowedCategories or ", ".join(
                    DEFAULT_ALLOWED_CATEGORIES,
                ),
                "errorMessage": "Upload at least one receipt or invoice file.",
            },
            status_code=400,
        )

    categories = _parseAllowedCategories(
        allowedCategories,
    )
    artifactStorage = processWorkbookPackageService.artifactStorage
    existingRuns = {
        path.name
        for path in artifactStorage.artifactsDir.iterdir()
        if path.is_dir()
    }

    tempDirPath = Path(
        tempfile.mkdtemp(
            prefix="client-portal-",
        ),
    )

    try:
        workbookPath = await _saveUpload(
            workbook,
            tempDirPath,
            fallbackName="workbook.xlsx",
        )
        documentPaths: list[str] = []
        sourceFileNames: list[str] = []
        for index, document in enumerate(documents):
            savedDocumentPath = await _saveUpload(
                document,
                tempDirPath,
                fallbackName=f"document-{index + 1}",
            )
            documentPaths.append(
                str(savedDocumentPath),
            )
            sourceFileNames.append(
                document.filename or savedDocumentPath.name,
            )

        processWorkbookPackageService.processWorkbookPackage(
            workbookPath=str(workbookPath),
            documentPaths=documentPaths,
            sourceFileNames=sourceFileNames,
            allowedCategories=categories,
        )
    except Exception as err:
        return templates.TemplateResponse(
            request=request,
            name="client_portal_form.html",
            context={
                "defaultCategoriesText": allowedCategories or ", ".join(
                    DEFAULT_ALLOWED_CATEGORIES,
                ),
                "errorMessage": f"Processing failed: {err}",
            },
            status_code=500,
        )
    finally:
        shutil.rmtree(
            tempDirPath,
            ignore_errors=True,
        )
        await workbook.close()
        for document in documents:
            await document.close()

    runId = _resolveCreatedRunId(
        artifactStorage.artifactsDir,
        existingRuns,
    )
    return RedirectResponse(
        url=f"/client/runs/{runId}",
        status_code=303,
    )


@router.get(
    "/client/runs/{runId}",
)
async def clientPortalResult(
    request: Request,
    runId: str,
):
    runDir = _resolveRunDir(
        runId,
    )
    parseSummaryPath = runDir / "parse_summary.json"
    if not parseSummaryPath.exists():
        raise HTTPException(
            status_code=404,
            detail="Run summary not found.",
        )

    import json

    with open(parseSummaryPath, "r", encoding="utf-8") as file:
        parseSummary = json.load(
            file,
        )

    downloadFiles = _buildDownloadFiles(
        runDir,
    )
    return templates.TemplateResponse(
        request=request,
        name="client_portal_result.html",
        context={
            "runId": runId,
            "status": parseSummary.get("status"),
            "rowsWritten": parseSummary.get("rowsWritten", 0),
            "processedDocsCount": len(
                parseSummary.get("processedDocuments", []),
            ),
            "friendlyMessage": parseSummary.get("friendlyMessage"),
            "downloadFiles": downloadFiles,
            "warnings": parseSummary.get("warnings", []),
            "errors": parseSummary.get("errors", []),
        },
    )


@router.get(
    "/client/runs/{runId}/downloads/{fileName}",
)
async def clientPortalDownload(
    runId: str,
    fileName: str,
):
    runDir = _resolveRunDir(
        runId,
    )
    filePath = runDir / fileName
    if not filePath.is_file():
        raise HTTPException(
            status_code=404,
            detail="File not found.",
        )

    if not _isAllowedDownload(
        filePath,
    ):
        raise HTTPException(
            status_code=404,
            detail="File not available for download.",
        )

    return FileResponse(
        path=filePath,
        filename=filePath.name,
        media_type="application/octet-stream",
    )


async def _saveUpload(
    upload: UploadFile,
    tempDirPath: Path,
    fallbackName: str,
) -> Path:
    fileName = upload.filename or fallbackName
    targetPath = tempDirPath / Path(fileName).name
    with open(targetPath, "wb") as file:
        file.write(
            await upload.read(),
        )
    return targetPath


def _parseAllowedCategories(
    rawValue: str,
) -> list[str]:
    return [
        item.strip()
        for item in rawValue.split(",")
        if item.strip()
    ]


def _resolveCreatedRunId(
    artifactsDir: Path,
    existingRuns: set[str],
) -> str:
    newRuns = sorted(
        path.name
        for path in artifactsDir.iterdir()
        if path.is_dir() and path.name not in existingRuns
    )
    if newRuns:
        return newRuns[-1]

    allRuns = sorted(
        path.name
        for path in artifactsDir.iterdir()
        if path.is_dir()
    )
    if not allRuns:
        raise HTTPException(
            status_code=500,
            detail="Artifacts run directory was not created.",
        )

    return allRuns[-1]


def _resolveRunDir(
    runId: str,
) -> Path:
    if Path(runId).name != runId:
        raise HTTPException(
            status_code=404,
            detail="Run not found.",
        )

    runDir = processWorkbookPackageService.artifactStorage.artifactsDir / runId
    if not runDir.is_dir():
        raise HTTPException(
            status_code=404,
            detail="Run not found.",
        )

    return runDir


def _buildDownloadFiles(
    runDir: Path,
) -> list[dict[str, str]]:
    downloadFiles = []
    for path in sorted(
        runDir.iterdir(),
    ):
        if not path.is_file():
            continue
        if not _isAllowedDownload(
            path,
        ):
            continue

        label = path.name
        if path.name.endswith("_updated.xlsx"):
            label = "updated workbook"
        elif path.name.endswith("_original.xlsx"):
            label = "original workbook"

        downloadFiles.append(
            {
                "label": label,
                "fileName": path.name,
            },
        )
    return downloadFiles


def _isAllowedDownload(
    filePath: Path,
) -> bool:
    return (
        filePath.name in RUN_DOWNLOAD_FILES
        or filePath.name.endswith("_original.xlsx")
        or filePath.name.endswith("_updated.xlsx")
    )
