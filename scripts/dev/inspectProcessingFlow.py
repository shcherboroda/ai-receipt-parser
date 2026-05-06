#!/usr/bin/env python3
r"""
Dev script to inspect document processing flow without Excel export.

Useful for debugging parsing, categorization, and row mapping before writing to workbook.

Usage:
  python3 scripts/dev/inspectProcessingFlow.py \
    --file data/manualCases/1130089950-20260225-2FF0A5000000-6A.pdf

  python3 scripts/dev/inspectProcessingFlow.py \
    --file data/manualCases/realReceipt001.jpeg
"""

import argparse
import json
from pathlib import Path

from app.core.export.excelRowMapper import ExcelRowMapper
from app.core.extract.structuredInvoiceParser import StructuredInvoiceParser
from app.core.ingest.documentReader import DocumentReader
from app.core.models.pipelineModels import OcrResult
from app.core.pipeline.documentPipeline import DocumentPipeline


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Inspect document processing flow (parsing + categorization)",
    )
    parser.add_argument("--file", required=True, help="Document file path")
    args = parser.parse_args()

    file_path = Path(args.file)
    if not file_path.exists():
        print(f"Error: file not found: {file_path}")
        return

    print(f"Processing: {file_path}\n")

    # Step 1: Read document
    reader = DocumentReader()
    file_type = reader.fileTypeDetector.detect(str(file_path))
    print(f"Detected file type: {file_type}")

    # Step 2: Parse document
    structured_parser = StructuredInvoiceParser()
    pipeline = DocumentPipeline()
    context = None

    if str(file_type) == "pdf":
        try:
            extracted_text = reader.pdfTextExtractor.extract(str(file_path))
            print(f"PDF text extraction: success ({len(extracted_text.strip())} chars)")
        except Exception as e:
            print(f"PDF text extraction: failed ({e})")
            extracted_text = None

        if extracted_text is not None and structured_parser.canParse(extracted_text):
            print("Parse mode: structured invoice (via StructuredInvoiceParser)")
            context = structured_parser.parse(
                OcrResult(
                    rawText=extracted_text,
                    lines=[
                        line.strip()
                        for line in extracted_text.splitlines()
                        if line.strip()
                    ],
                ),
                sourceFileName=file_path.name,
                allowedCategories=[],
            )
        else:
            print("Parse mode: receipt/document (via DocumentPipeline + OCR)")
            ocr_result = reader.read(str(file_path))
            context = pipeline.parse(
                ocrResult=ocr_result,
                allowedCategories=[],
                sourceFileName=file_path.name,
            )
    else:
        print("Parse mode: receipt/document (via DocumentPipeline + OCR)")
        ocr_result = reader.read(str(file_path))
        context = pipeline.parse(
            ocrResult=ocr_result,
            allowedCategories=[],
            sourceFileName=file_path.name,
        )

    # Step 3: Print parsing results
    print("\n=== PARSING RESULTS ===")
    print(f"\nDocument metadata:")
    parsed_doc = context.parsedDocument
    print(f"  documentType: {parsed_doc.documentType}")
    print(f"  issueDate: {parsed_doc.issueDate}")
    print(f"  vendorName: {parsed_doc.vendorName}")
    print(f"  currency: {parsed_doc.currency}")
    print(f"  totalGross: {parsed_doc.totalGross}")

    print(f"\nNotes ({len(context.notes)} items):")
    for note in context.notes:
        print(f"  - {note}")

    print(f"\nParsed items ({len(parsed_doc.items)} items):")
    for i, item in enumerate(parsed_doc.items, 1):
        print(f"  [{i}]")
        print(f"      name: {item.name}")
        print(f"      amount: {item.amount}")
        print(f"      lineGross: {item.lineGross}")
        print(f"      category: {item.category}")
        print(f"      confidence: {item.confidence}")
        if item.rawLine:
            print(f"      rawLine: {item.rawLine[:60]}...")

    # Step 4: Map to Excel rows
    print("\n=== EXCEL ROW MAPPING ===")
    mapper = ExcelRowMapper()
    rows = mapper.mapRows(context)

    print(f"\nMapped rows ({len(rows)} rows):")
    for i, row in enumerate(rows, 1):
        print(f"  [{i}]")
        print(f"      category: {row.category}")
        print(f"      itemName: {row.values.get('itemName')}")
        print(f"      itemAmount: {row.values.get('itemAmount')}")
        print(f"      parseMode: {row.values.get('parseMode')}")
        print(f"      confidence: {row.values.get('confidence')}")

    print("\n✓ Processing flow inspection completed")


if __name__ == "__main__":
    main()
