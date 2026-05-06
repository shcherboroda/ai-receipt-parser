#!/usr/bin/env python3

import argparse
import io
import sys
from contextlib import redirect_stdout
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(
    __file__,
).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(
        0,
        str(PROJECT_ROOT),
    )

from app.core.extract.structuredInvoiceParser import StructuredInvoiceParser
from app.core.ingest.documentReader import DocumentReader
from app.core.pipeline.documentPipeline import DocumentPipeline
from app.services.processWorkbookPackage import ProcessWorkbookPackageService

_PREVIEW_LENGTH = 500
_MAX_ITEMS_TO_SHOW = 10
_MAX_CANDIDATE_LINES_TO_SHOW = 20
_SECTION_PREVIEW_RADIUS = 20
_DEFAULT_LOG_DIR = "devLogs"


def _extractRelevantTextBlock(
    lines: list[str],
) -> list[str]:
    return lines[:_SECTION_PREVIEW_RADIUS]


def _buildCategoryDistribution(
    items: list[Any],
) -> dict[str, int]:
    distribution: dict[str, int] = {}
    for item in items:
        category = item.category or "none"
        distribution[category] = (
            distribution.get(
                category,
                0,
            )
            + 1
        )
    return distribution


def _extractPromptVersion(
    notes: list[str],
) -> str:
    for note in notes:
        if note.startswith(
            "categorizationPromptVersion:",
        ):
            return note.split(
                ":",
                1,
            )[1].strip()
    return "none"


def _buildDiagnostics(
    filePath: Path,
    logDir: Path,
) -> dict[str, Any]:
    reader = DocumentReader()
    pipeline = DocumentPipeline()
    structuredParser = StructuredInvoiceParser()
    routingService = ProcessWorkbookPackageService(
        documentPipeline=pipeline,
        documentReader=reader,
        structuredInvoiceParser=structuredParser,
    )

    fileType = str(
        reader.fileTypeDetector.detect(
            str(filePath),
        ),
    )
    extractedText: str | None = None
    if fileType == "pdf":
        try:
            extractedText = reader.pdfTextExtractor.extract(
                str(filePath),
            )
        except Exception:
            extractedText = None

    pdfTextExtracted = bool(
        extractedText is not None
        and extractedText.strip()
    )
    ksefDetected = routingService._isKsefDocument(
        extractedText,
    )

    if fileType == "pdf" and pdfTextExtracted and ksefDetected:
        selectedFlow = "ksef"
        context = structuredParser.parse(
            ocrResult=reader.read(
                str(filePath),
            ),
            sourceFileName=filePath.name,
            allowedCategories=[],
        )
    elif fileType == "pdf" and pdfTextExtracted:
        selectedFlow = "generic-text"
        context = pipeline.parse(
            ocrResult=reader.read(
                str(filePath),
            ),
            allowedCategories=[],
            sourceFileName=filePath.name,
        )
    else:
        selectedFlow = "ocr"
        context = pipeline.parse(
            ocrResult=reader.read(
                str(filePath),
            ),
            allowedCategories=[],
            sourceFileName=filePath.name,
        )

    promptVersion = _extractPromptVersion(
        context.notes,
    )
    categoryDistribution = _buildCategoryDistribution(
        context.parsedDocument.items,
    )
    diagnosticsPath = logDir / (
        f"{filePath.stem}_{promptVersion}.txt"
    )

    diagnostics: dict[str, Any] = {
        "file": str(filePath),
        "detectedFileType": fileType,
        "pdfTextExtracted": "yes" if pdfTextExtracted else "no",
        "extractedTextType": (
            type(
                extractedText,
            ).__name__
            if extractedText is not None
            else "NoneType"
        ),
        "extractedTextPreview": (
            extractedText[:_PREVIEW_LENGTH]
            if extractedText is not None
            else "none"
        ),
        "ksefDetected": "yes" if ksefDetected else "no",
        "selectedFlow": selectedFlow,
        "parsedDocumentType": context.parsedDocument.documentType,
        "issueDate": context.parsedDocument.issueDate,
        "vendorName": context.parsedDocument.vendorName,
        "totalGross": context.parsedDocument.totalGross,
        "parsedItemsCount": len(
            context.parsedDocument.items,
        ),
        "categoryDistribution": categoryDistribution,
        "categorizationPromptVersion": promptVersion,
        "notes": context.notes,
        "savedDiagnosticsPath": str(
            diagnosticsPath,
        ),
    }

    if selectedFlow == "ksef":
        itemBlocks = structuredParser._extractItemBlocksFromPozycjeTable(
            context.ocrResult.lines,
        )
        itemSectionLines = structuredParser._extractItemSectionLines(
            context.ocrResult.lines,
        )
        diagnostics["itemBlocksCount"] = len(
            itemBlocks,
        )
        diagnostics["itemsSectionPreview"] = itemSectionLines[
            :_SECTION_PREVIEW_RADIUS
        ]
        diagnostics["candidateItemLinesCount"] = len(
            itemSectionLines,
        )
        diagnostics["candidateItemLines"] = itemSectionLines[
            :_MAX_CANDIDATE_LINES_TO_SHOW
        ]
        diagnostics["llmCategorizationApplied"] = (
            "yes"
            if "llm categorization applied" in context.notes
            else "no"
        )
    else:
        diagnostics["itemsSectionPreview"] = _extractRelevantTextBlock(
            context.normalizedDocument.cleanedLines
            if context.normalizedDocument is not None
            else [],
        )
        diagnostics["candidateItemLinesCount"] = len(
            context.candidateItemLines,
        )
        diagnostics["candidateItemLines"] = context.candidateItemLines[
            :_MAX_CANDIDATE_LINES_TO_SHOW
        ]

    diagnostics["items"] = [
        {
            "name": item.name,
            "quantity": item.quantity,
            "amount": item.amount,
            "unit": item.unit,
            "vatRate": item.vatRate,
            "category": item.category,
        }
        for item in context.parsedDocument.items[:_MAX_ITEMS_TO_SHOW]
    ]

    return diagnostics


def _renderFullReport(
    diagnostics: dict[str, Any],
) -> str:
    lines = [
        f"file: {diagnostics['file']}",
        f"detectedFileType: {diagnostics['detectedFileType']}",
        f"pdfTextExtracted: {diagnostics['pdfTextExtracted']}",
        f"extractedTextType: {diagnostics['extractedTextType']}",
        f"extractedTextPreview: {diagnostics['extractedTextPreview']}",
        f"ksefDetected: {diagnostics['ksefDetected']}",
        f"selectedFlow: {diagnostics['selectedFlow']}",
        f"parsedDocumentType: {diagnostics['parsedDocumentType']}",
        f"issueDate: {diagnostics['issueDate']}",
        f"vendorName: {diagnostics['vendorName']}",
        f"totalGross: {diagnostics['totalGross']}",
        f"parsedItemsCount: {diagnostics['parsedItemsCount']}",
        f"categoryDistribution: {diagnostics['categoryDistribution']}",
        f"categorizationPromptVersion: {diagnostics['categorizationPromptVersion']}",
        f"notes: {diagnostics['notes']}",
    ]

    if "llmCategorizationApplied" in diagnostics:
        lines.append(
            f"llmCategorizationApplied: {diagnostics['llmCategorizationApplied']}",
        )
    if "itemBlocksCount" in diagnostics:
        lines.append(
            f"itemBlocksCount: {diagnostics['itemBlocksCount']}",
        )

    lines.append(
        f"candidateItemLinesCount: {diagnostics['candidateItemLinesCount']}",
    )
    lines.append(
        f"itemsSectionPreview: {diagnostics['itemsSectionPreview']}",
    )
    lines.append(
        f"candidateItemLines: {diagnostics['candidateItemLines']}",
    )
    lines.append(
        "items:",
    )
    for index, item in enumerate(
        diagnostics["items"],
        start=1,
    ):
        lines.append(
            f"  {index}. {item}",
        )
    if "capturedStdout" in diagnostics:
        lines.append(
            f"capturedStdout: {diagnostics['capturedStdout']}",
        )

    return "\n".join(
        lines,
    )


def _renderConsoleSummary(
    diagnostics: dict[str, Any],
) -> str:
    return "\n".join(
        [
            f"file: {diagnostics['file']}",
            f"selectedFlow: {diagnostics['selectedFlow']}",
            f"parsed items count: {diagnostics['parsedItemsCount']}",
            f"category distribution: {diagnostics['categoryDistribution']}",
            f"categorizationPromptVersion: {diagnostics['categorizationPromptVersion']}",
            f"saved diagnostics path: {diagnostics['savedDiagnosticsPath']}",
        ],
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Inspect document routing using production flow and save full diagnostics",
    )
    parser.add_argument(
        "--file",
        required=True,
        help="Document file path",
    )
    args = parser.parse_args()

    filePath = Path(
        args.file,
    )
    if not filePath.exists():
        raise FileNotFoundError(
            f"Input file not found: {args.file}",
        )

    logDir = PROJECT_ROOT / _DEFAULT_LOG_DIR
    logDir.mkdir(
        parents=True,
        exist_ok=True,
    )

    capturedStdout = io.StringIO()
    with redirect_stdout(
        capturedStdout,
    ):
        diagnostics = _buildDiagnostics(
            filePath=filePath,
            logDir=logDir,
        )
    if capturedStdout.getvalue().strip():
        diagnostics["capturedStdout"] = capturedStdout.getvalue().strip()
    fullReport = _renderFullReport(
        diagnostics,
    )
    diagnosticsPath = Path(
        diagnostics["savedDiagnosticsPath"],
    )
    diagnosticsPath.write_text(
        fullReport + "\n",
        encoding="utf-8",
    )

    print(
        _renderConsoleSummary(
            diagnostics,
        ),
    )


if __name__ == "__main__":
    main()
