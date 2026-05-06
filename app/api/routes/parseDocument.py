import os
import tempfile
import json
from pathlib import Path

from fastapi import APIRouter
from fastapi import File
from fastapi import Form
from fastapi import HTTPException
from fastapi import UploadFile

from app.core.extract.structuredInvoiceParser import StructuredInvoiceParser
from app.core.ingest.documentReader import DocumentReader
from app.core.export.excelRowMapper import ExcelRowMapper
from app.core.export.excelWriter import ExcelWriter
from app.core.export.objectWorkbookResolver import ObjectWorkbookResolver
from app.core.models.pipelineModels import OcrResult
from app.core.models.pipelineContext import PipelineContext
from app.core.models.apiModels import ParseDocumentRequest
from app.core.models.apiModels import ParseDocumentResponse
from app.core.models.apiModels import ParseFileAndExportResponse
from app.core.models.apiModels import ParseFileDebugResponse
from app.core.pipeline.documentPipeline import DocumentPipeline
from app.services.processWorkbookPackage import ProcessWorkbookPackageService


router = APIRouter()
documentPipeline = DocumentPipeline()
documentReader = DocumentReader()
structuredInvoiceParser = StructuredInvoiceParser()
objectWorkbookResolver = ObjectWorkbookResolver()
excelRowMapper = ExcelRowMapper()
excelWriter = ExcelWriter()
processWorkbookPackageService = ProcessWorkbookPackageService(
    documentPipeline=documentPipeline,
    documentReader=documentReader,
    structuredInvoiceParser=structuredInvoiceParser,
    objectWorkbookResolver=objectWorkbookResolver,
    excelRowMapper=excelRowMapper,
    excelWriter=excelWriter,
)


@router.post(
    "/parse",
    response_model=ParseDocumentResponse,
    tags=["parse"],
)
async def parseDocument(
    request: ParseDocumentRequest,
) -> ParseDocumentResponse:
    ocrResult = OcrResult(
        rawText=request.rawText,
        lines=request.lines,
    )
    result = documentPipeline.parse(
        ocrResult=ocrResult,
        allowedCategories=request.allowedCategories,
    )

    return ParseDocumentResponse(
        **result.parsedDocument.model_dump(),
    )


@router.post(
    "/parse-file",
    response_model=ParseDocumentResponse,
    tags=["parse"],
)
async def parseDocumentFile(
    file: UploadFile = File(
        ...,
    ),
    allowedCategoriesJson: str | None = Form(
        None,
    ),
) -> ParseDocumentResponse:
    parsedAllowedCategories = _parseAllowedCategoriesJson(
        allowedCategoriesJson,
    )

    context = await _processUploadedFile(
        file,
        parsedAllowedCategories,
    )

    return ParseDocumentResponse(
        **context.parsedDocument.model_dump(),
    )


@router.post(
    "/parse-file-debug",
    response_model=ParseFileDebugResponse,
    tags=["parse"],
)
async def parseDocumentFileDebug(
    file: UploadFile = File(
        ...,
    ),
    allowedCategoriesJson: str | None = Form(
        None,
    ),
) -> ParseFileDebugResponse:
    parsedAllowedCategories = _parseAllowedCategoriesJson(
        allowedCategoriesJson,
    )

    context = await _processUploadedFile(
        file,
        parsedAllowedCategories,
    )

    return ParseFileDebugResponse(
        ocrRawText=context.ocrResult.rawText,
        ocrLines=context.ocrResult.lines,
        candidateItemLines=context.candidateItemLines,
        candidateItems=context.candidateItems,
        llmRawResponse=context.llmRawResponse,
        notes=context.notes,
        parsedDocument=ParseDocumentResponse(
            **context.parsedDocument.model_dump(),
        ),
    )


@router.post(
    "/parse-file-and-export",
    response_model=ParseFileAndExportResponse,
    tags=["parse"],
)
async def parseDocumentFileAndExport(
    file: UploadFile = File(
        ...,
    ),
    workbookPath: str = Form(
        ...,
    ),
    allowedCategoriesJson: str | None = Form(
        None,
    ),
) -> ParseFileAndExportResponse:
    parsedAllowedCategories = _resolveExportCategories(
        allowedCategoriesJson,
    )

    # Save uploaded file to temp path
    originalFileName = file.filename or "uploaded-document"
    suffix = Path(
        originalFileName,
    ).suffix
    tempFile = tempfile.NamedTemporaryFile(
        delete=False,
        suffix=suffix,
    )
    tempFilePath = tempFile.name

    try:
        try:
            tempFile.write(
                await file.read(),
            )
        finally:
            tempFile.close()

        # Process using the service
        response = processWorkbookPackageService.processWorkbookPackage(
            workbookPath=workbookPath,
            documentPaths=[tempFilePath],
            sourceFileNames=[originalFileName],
            allowedCategories=parsedAllowedCategories,
        )

        # Extract single document result
        if response.processedDocuments:
            processedDoc = response.processedDocuments[0]
            return ParseFileAndExportResponse(
                parsedDocument=processedDoc.parsedDocument,
                workbookPath=response.workbookPath,
                rowsWritten=response.rowsWritten,
            )
        else:
            raise HTTPException(
                status_code=500,
                detail="No documents were processed.",
            )
    finally:
        await file.close()
        if os.path.exists(
            tempFilePath,
        ):
            os.unlink(
                tempFilePath,
            )


async def _processUploadedFile(
    file: UploadFile,
    allowedCategories: list[str] | None = None,
) -> PipelineContext:
    originalFileName = file.filename or "uploaded-document"
    suffix = Path(
        originalFileName,
    ).suffix

    tempFile = tempfile.NamedTemporaryFile(
        delete=False,
        suffix=suffix,
    )
    tempFilePath = tempFile.name

    try:
        try:
            tempFile.write(
                await file.read(),
            )
        finally:
            tempFile.close()

        ocrResult = documentReader.read(
            tempFilePath,
        )
        return documentPipeline.parse(
            ocrResult=ocrResult,
            allowedCategories=allowedCategories,
            sourceFileName=originalFileName,
        )
    finally:
        await file.close()
        if os.path.exists(
            tempFilePath,
        ):
            os.unlink(
                tempFilePath,
            )



def _parseAllowedCategoriesJson(
    allowedCategoriesJson: str | None,
) -> list[str]:
    if allowedCategoriesJson is None:
        return []

    try:
        parsed = json.loads(
            allowedCategoriesJson,
        )
    except json.JSONDecodeError as err:
        raise HTTPException(
            status_code=400,
            detail="allowedCategoriesJson must be valid JSON array of strings.",
        ) from err

    if not isinstance(
        parsed,
        list,
    ) or not all(
        isinstance(
            item,
            str,
        )
        for item in parsed
    ):
        raise HTTPException(
            status_code=400,
            detail="allowedCategoriesJson must be a JSON array of strings.",
        )

    return [
        item.strip()
        for item in parsed
        if item.strip()
    ]


def _resolveExportCategories(
    allowedCategoriesJson: str | None,
) -> list[str]:
    parsedCategories = _parseAllowedCategoriesJson(
        allowedCategoriesJson,
    ) if allowedCategoriesJson is not None else []
    if parsedCategories:
        return parsedCategories

    return [
        "materiały widoczne",
        "materiały niewidoczne",
        "usługi",
        "robocizna",
        "inne",
    ]
