from pathlib import Path
import tempfile
import shutil
from typing import Optional

from openpyxl import load_workbook

from app.core.artifactStorage import ArtifactStorage
from app.core.extract.structuredInvoiceParser import StructuredInvoiceParser
from app.core.export.excelRowMapper import ExcelRowMapper
from app.core.export.excelWriter import ExcelWriter
from app.core.export.objectWorkbookResolver import ObjectWorkbookResolver
from app.core.ingest.documentReader import DocumentReader
from app.core.models.apiModels import ParseDocumentResponse
from app.core.models.apiModels import ProcessWorkbookPackageRequest
from app.core.models.apiModels import ProcessWorkbookPackageResponse
from app.core.models.apiModels import ProcessedDocumentSummary
from app.core.models.pipelineContext import PipelineContext
from app.core.models.pipelineModels import OcrResult
from app.core.pipeline.documentPipeline import DocumentPipeline


class ProcessWorkbookPackageService:
    def __init__(
        self,
        documentPipeline: DocumentPipeline | None = None,
        documentReader: DocumentReader | None = None,
        structuredInvoiceParser: StructuredInvoiceParser | None = None,
        objectWorkbookResolver: ObjectWorkbookResolver | None = None,
        excelRowMapper: ExcelRowMapper | None = None,
        excelWriter: ExcelWriter | None = None,
        artifactStorage: ArtifactStorage | None = None,
    ):
        self.documentPipeline = documentPipeline or DocumentPipeline()
        self.documentReader = documentReader or DocumentReader()
        self.structuredInvoiceParser = structuredInvoiceParser or StructuredInvoiceParser()
        self.objectWorkbookResolver = objectWorkbookResolver or ObjectWorkbookResolver()
        self.excelRowMapper = excelRowMapper or ExcelRowMapper()
        self.excelWriter = excelWriter or ExcelWriter()
        self.artifactStorage = artifactStorage or ArtifactStorage()

    def processWorkbookPackage(
        self,
        workbookPath: str,
        documentPaths: list[str],
        sourceFileNames: list[str] | None = None,
        allowedCategories: Optional[list[str]] = None,
    ) -> ProcessWorkbookPackageResponse:
        resolvedWorkbookPath = self.objectWorkbookResolver.resolveWorkbookPath(
            workbookPath,
        )
        workingWorkbookPath = self._createWorkingCopy(
            resolvedWorkbookPath,
        )

        allRows = []
        processedDocuments = []
        warnings = []
        errors = []
        failedDocuments: list[str] = []
        workbookDebugMessages: list[str] = []

        for index, docPath in enumerate(documentPaths):
            sourceFileName = None
            if sourceFileNames is not None and index < len(sourceFileNames):
                sourceFileName = sourceFileNames[index]

            try:
                summary = self._processSingleDocument(
                    docPath,
                    workbookPath=str(resolvedWorkbookPath),
                    sourceFileName=sourceFileName,
                    allowedCategories=allowedCategories,
                )
                processedDocuments.append(summary)
                if summary.rowsWritten > 0:
                    allRows.extend(summary.rows)
                workbookDebugMessages.extend(
                    self._extractWorkbookDebugNotes(
                        summary.notes,
                    ),
                )
                warnings.extend(
                    (
                        note
                        for note in summary.notes
                        if note.startswith("Skipped category ")
                    ),
                )
                warnings.extend(
                    self._extractFriendlyLlmWarnings(
                        summary.notes,
                    ),
                )
                if summary.failedToCategorize:
                    failedDocuments.append(
                        summary.documentPath,
                    )
                    friendlyFailure = (
                        summary.categorizationFailureReason
                        or "document failed to categorize"
                    )
                    warnings.append(
                        f"{Path(summary.documentPath).name}: {friendlyFailure}",
                    )
                    errors.append(
                        f"{Path(summary.documentPath).name}: {friendlyFailure}",
                    )
            except Exception as e:
                failedDocuments.append(
                    docPath,
                )
                errors.append(
                    self._buildFriendlyDocumentError(
                        docPath,
                        e,
                    ),
                )

        writeResult = None

        if processedDocuments:
            warnings.extend(
                self._buildWorkbookPathDiagnostics(
                    workbookPath=str(resolvedWorkbookPath),
                    rows=allRows,
                    processedDocuments=processedDocuments,
                    debugNotes=workbookDebugMessages,
                ),
            )

        if allRows:
            try:
                writeResult = self.excelWriter.appendRows(
                    workingWorkbookPath,
                    allRows,
                )
                warnings.extend(
                    writeResult.warnings,
                )
            except Exception as e:
                errors.append(f"Failed to write to workbook: {str(e)}")

        totalRowsWritten = len(
            allRows,
        ) if writeResult is None else writeResult.writtenRows
        totalSkippedRows = sum(
            summary.skippedRows
            for summary in processedDocuments
        )
        failedToCategorizeDocuments = sum(
            1
            for summary in processedDocuments
            if summary.failedToCategorize
        )
        skippedCategories = sorted(
            {
                category
                for summary in processedDocuments
                for category in summary.skippedCategories
            },
        )
        skippedSheets = sorted(
            {
                sheetName
                for summary in processedDocuments
                for sheetName in summary.skippedSheets
            },
        )

        response = ProcessWorkbookPackageResponse(
            workbookPath=str(workingWorkbookPath),
            status=self._resolveResponseStatus(
                totalRowsWritten,
                failedDocuments,
            ),
            friendlyMessage=self._buildFriendlyMessage(
                totalRowsWritten,
                processedDocuments,
                failedDocuments,
                errors,
            ),
            workbookChanged=totalRowsWritten > 0,
            rowsWritten=totalRowsWritten,
            skippedRows=totalSkippedRows,
            failedToCategorizeDocuments=failedToCategorizeDocuments,
            processedDocuments=processedDocuments,
            failedDocuments=sorted(
                set(failedDocuments),
            ),
            skippedCategories=skippedCategories,
            skippedSheets=skippedSheets,
            warnings=self._dedupeMessages(
                warnings,
            ),
            errors=self._dedupeMessages(
                errors,
            ),
        )

        # Create artifacts for this run
        artifactPath = self.artifactStorage.createRunArtifacts(
            workbookPath=str(resolvedWorkbookPath),
            updatedWorkbookPath=str(workingWorkbookPath),
            documentPaths=documentPaths,
            response=response,
            allRows=allRows,
            originalWorkbookSnapshotPath=(
                str(resolvedWorkbookPath)
                if Path(
                    resolvedWorkbookPath,
                ).exists()
                else None
            ),
        )

        return response

    def _createWorkingCopy(
        self,
        workbookPath: Path,
    ) -> str:
        if not workbookPath.exists():
            tempFile = tempfile.NamedTemporaryFile(
                delete=False,
                prefix=f"{workbookPath.stem}__working__",
                suffix=workbookPath.suffix,
                dir=workbookPath.parent,
            )
            tempFile.close()
            Path(
                tempFile.name,
            ).unlink(
                missing_ok=True,
            )
            return tempFile.name

        tempFile = tempfile.NamedTemporaryFile(
            delete=False,
            prefix=f"{workbookPath.stem}__working__",
            suffix=workbookPath.suffix,
            dir=workbookPath.parent,
        )
        tempFile.close()
        shutil.copy2(
            workbookPath,
            tempFile.name,
        )
        return tempFile.name

    def _buildOcrResultFromText(
        self,
        rawText: str,
    ) -> OcrResult:
        return OcrResult(
            rawText=rawText,
            lines=[
                line.strip()
                for line in rawText.splitlines()
                if line.strip()
            ],
        )

    def _processSingleDocument(
        self,
        docPath: str,
        workbookPath: str,
        sourceFileName: str | None = None,
        allowedCategories: Optional[list[str]] = None,
    ) -> ProcessedDocumentSummary:
        path = Path(docPath)
        if not path.exists():
            raise FileNotFoundError(f"Document not found: {docPath}")

        fileType = self.documentReader.fileTypeDetector.detect(str(path))

        context: PipelineContext
        parserSourceFileName = sourceFileName or str(path)
        resolvedAllowedCategories = [] if allowedCategories is None else list(allowedCategories)
        pdfTextExtracted = False
        ksefDetected = False

        if str(fileType) == "pdf":
            try:
                extractedPdfText = self.documentReader.pdfTextExtractor.extract(str(path))
            except Exception:
                extractedPdfText = None

            pdfTextExtracted = bool(
                extractedPdfText is not None
                and extractedPdfText.strip()
            )
            ksefDetected = self._isKsefDocument(
                extractedPdfText,
            )

            if pdfTextExtracted and ksefDetected:
                selectedFlow = "ksef"
                context = self.structuredInvoiceParser.parse(
                    self._buildOcrResultFromText(
                        extractedPdfText,
                    ),
                    sourceFileName=parserSourceFileName,
                    allowedCategories=resolvedAllowedCategories,
                )
            elif pdfTextExtracted:
                selectedFlow = "generic-text"
                context = self.documentPipeline.parse(
                    ocrResult=self._buildOcrResultFromText(
                        extractedPdfText,
                    ),
                    allowedCategories=resolvedAllowedCategories,
                    sourceFileName=parserSourceFileName,
                )
            else:
                selectedFlow = "ocr"
                ocrResult = self.documentReader.read(str(path))
                context = self.documentPipeline.parse(
                    ocrResult=ocrResult,
                    allowedCategories=resolvedAllowedCategories,
                    sourceFileName=parserSourceFileName,
                )

            print(
                f"pdfTextExtracted: {'yes' if pdfTextExtracted else 'no'}, "
                f"ksefDetected: {'yes' if ksefDetected else 'no'}, "
                f"selectedFlow: {selectedFlow}",
            )
        else:
            # Use document pipeline for non-PDF
            ocrResult = self.documentReader.read(str(path))
            context = self.documentPipeline.parse(
                ocrResult=ocrResult,
                allowedCategories=resolvedAllowedCategories,
                sourceFileName=parserSourceFileName,
            )

        rows = self.excelRowMapper.mapRows(context)
        notes = list(
            context.notes,
        )
        notes.extend(
            self._buildWorkbookRowDiagnostics(
                workbookPath=workbookPath,
                rows=rows,
            ),
        )
        categorizationFailure = self._resolveBlockingCategorizationFailure(
            notes=notes,
            isKsefFlow=(
                str(fileType) == "pdf"
                and pdfTextExtracted
                and ksefDetected
            ),
        )
        if categorizationFailure is not None:
            return ProcessedDocumentSummary(
                documentPath=str(path),
                documentType=context.parsedDocument.documentType,
                rowsWritten=0,
                failedToCategorize=True,
                categorizationFailureReason=categorizationFailure,
                skippedRows=0,
                rows=[],
                skippedCategories=[],
                skippedSheets=[],
                notes=notes,
                parsedDocument=ParseDocumentResponse(
                    **context.parsedDocument.model_dump(),
                ),
            )

        skippedRows = [
            row
            for row in rows
            if row.category == "inne"
        ]
        supportedRows = [
            row
            for row in rows
            if row.category != "inne"
        ]
        if skippedRows:
            notes.append(
                "Skipped category 'inne': current workbook template does not support automatic writes to sheet 'Koszty - Inne'.",
            )

        return ProcessedDocumentSummary(
            documentPath=str(path),
            documentType=context.parsedDocument.documentType,
            rowsWritten=len(supportedRows),
            failedToCategorize=False,
            categorizationFailureReason=None,
            skippedRows=len(skippedRows),
            rows=supportedRows,
            skippedCategories=(["inne"] if skippedRows else []),
            skippedSheets=(["Koszty - Inne"] if skippedRows else []),
            notes=notes,
            parsedDocument=ParseDocumentResponse(
                **context.parsedDocument.model_dump(),
            ),
        )

    def _buildWorkbookRowDiagnostics(
        self,
        workbookPath: str,
        rows: list,
    ) -> list[str]:
        diagnostics: list[str] = []
        if not rows:
            diagnostics.append(
                "workbook debug: rowMapper produced 0 rows",
            )
            return diagnostics

        categories = sorted(
            {
                row.category
                for row in rows
            },
        )
        targetSheets = sorted(
            {
                self.excelWriter.CATEGORY_SHEET_NAMES.get(
                    row.category,
                    f"<unknown:{row.category}>",
                )
                for row in rows
            },
        )
        diagnostics.append(
            f"workbook debug: mappedRows={len(rows)} categories={categories} targetSheets={targetSheets}",
        )

        existingSheetNames = self._readWorkbookSheetNames(
            workbookPath,
        )
        if existingSheetNames is not None:
            for sheetName in targetSheets:
                diagnostics.append(
                    f"workbook debug: targetSheet='{sheetName}' exists={'yes' if sheetName in existingSheetNames else 'no'}",
                )

        for row in rows:
            targetSheet = self.excelWriter.CATEGORY_SHEET_NAMES.get(
                row.category,
                f"<unknown:{row.category}>",
            )
            if row.category == "inne":
                diagnostics.append(
                    "workbook debug: "
                    f"row category={row.category} "
                    f"targetSheet='{targetSheet}' "
                    "skippedBeforeWriter=yes "
                    "reason=current workbook template does not support automatic writes to sheet 'Koszty - Inne'"
                )

        return diagnostics

    def _buildWorkbookPathDiagnostics(
        self,
        workbookPath: str,
        rows: list,
        processedDocuments: list[ProcessedDocumentSummary],
        debugNotes: list[str],
    ) -> list[str]:
        diagnostics = list(
            debugNotes,
        )
        diagnostics.append(
            f"workbook debug: writerInputRows={len(rows)}",
        )
        if rows:
            categories = sorted(
                {
                    row.category
                    for row in rows
                },
            )
            targetSheets = sorted(
                {
                    self.excelWriter.CATEGORY_SHEET_NAMES.get(
                        row.category,
                        f"<unknown:{row.category}>",
                    )
                    for row in rows
                },
            )
            diagnostics.append(
                f"workbook debug: writer categories={categories} targetSheets={targetSheets}",
            )
        else:
            totalMappedRows = sum(
                summary.rowsWritten + summary.skippedRows
                for summary in processedDocuments
            )
            totalSkippedRows = sum(
                summary.skippedRows
                for summary in processedDocuments
            )
            diagnostics.append(
                "workbook debug: "
                f"writer not called because there were no eligible rows "
                f"(mappedRows={totalMappedRows}, skippedRows={totalSkippedRows})"
            )

        existingSheetNames = self._readWorkbookSheetNames(
            workbookPath,
        )
        if existingSheetNames is not None and rows:
            for sheetName in sorted(
                {
                    self.excelWriter.CATEGORY_SHEET_NAMES.get(
                        row.category,
                        f"<unknown:{row.category}>",
                    )
                    for row in rows
                },
            ):
                diagnostics.append(
                    f"workbook debug: writer targetSheet='{sheetName}' exists={'yes' if sheetName in existingSheetNames else 'no'}",
                )

        return diagnostics

    def _extractWorkbookDebugNotes(
        self,
        notes: list[str],
    ) -> list[str]:
        return [
            note
            for note in notes
            if note.startswith(
                "workbook debug:",
            )
        ]

    def _readWorkbookSheetNames(
        self,
        workbookPath: str,
    ) -> list[str] | None:
        path = Path(
            workbookPath,
        )
        if not path.exists():
            return None

        try:
            workbook = load_workbook(
                path,
                read_only=True,
            )
        except Exception:
            return None

        try:
            return list(
                workbook.sheetnames,
            )
        finally:
            workbook.close()

    def _isKsefDocument(
        self,
        rawText: str | None,
    ) -> bool:
        if not rawText:
            return False

        normalized = rawText.strip().lower()
        markers = [
            "krajowy system e-faktur",
            "numer ksef",
            "faktura podstawowa",
        ]

        found_count = sum(
            1 for marker in markers if marker in normalized
        )
        return found_count >= 2

    def _extractFriendlyLlmWarnings(
        self,
        notes: list[str],
    ) -> list[str]:
        warnings: list[str] = []
        for note in notes:
            lowered = note.lower()
            if "llm" not in lowered and "gemini" not in lowered:
                continue
            friendly = self._classifyLlmIssue(
                note,
            )
            if friendly is not None:
                warnings.append(
                    friendly,
                )
        return warnings

    def _buildFriendlyDocumentError(
        self,
        docPath: str,
        error: Exception,
    ) -> str:
        friendly = self._classifyLlmIssue(
            str(error),
        )
        if friendly is not None:
            return f"{Path(docPath).name}: {friendly}"
        return f"{Path(docPath).name}: document processing failed."

    def _classifyLlmIssue(
        self,
        message: str,
    ) -> str | None:
        lowered = message.lower()
        if (
            "429" in lowered
            or "quota" in lowered
            or "resource_exhausted" in lowered
        ):
            return "quota exceeded"
        if (
            "invalid api key" in lowered
            or "api key is not configured" in lowered
            or "401" in lowered
            or "403" in lowered
            or "permission_denied" in lowered
            or "unauthenticated" in lowered
            or "authentication" in lowered
        ):
            return "invalid api key"
        if (
            "timed out" in lowered
            or "timeout" in lowered
        ):
            return "llm timeout"
        return None

    def _resolveResponseStatus(
        self,
        rowsWritten: int,
        failedDocuments: list[str],
    ) -> str:
        if rowsWritten > 0 and failedDocuments:
            return "partial_success"
        if rowsWritten > 0:
            return "success"
        return "failed"

    def _buildFriendlyMessage(
        self,
        rowsWritten: int,
        processedDocuments: list[ProcessedDocumentSummary],
        failedDocuments: list[str],
        errors: list[str],
    ) -> str:
        if rowsWritten > 0 and failedDocuments:
            if errors:
                return f"Partial success: {len(processedDocuments)} document(s) processed, {len(failedDocuments)} failed. {errors[0]}"
            return f"Partial success: {len(processedDocuments)} document(s) processed, {len(failedDocuments)} failed."
        if rowsWritten > 0:
            return f"Success: wrote {rowsWritten} row(s) to workbook."
        if errors:
            return f"Failed: workbook was not changed. {errors[0]}"
        return "Failed: workbook was not changed."

    def _dedupeMessages(
        self,
        messages: list[str],
    ) -> list[str]:
        seen: set[str] = set()
        deduped: list[str] = []
        for message in messages:
            if message in seen:
                continue
            seen.add(
                message,
            )
            deduped.append(
                message,
            )
        return deduped

    def _resolveBlockingCategorizationFailure(
        self,
        notes: list[str],
        isKsefFlow: bool,
    ) -> str | None:
        if not isKsefFlow:
            return None

        for note in notes:
            lowered = note.lower()
            if "llm categorization fallback:" not in lowered:
                continue
            friendly = self._classifyLlmIssue(
                note,
            )
            if friendly is not None:
                return friendly
        return None
