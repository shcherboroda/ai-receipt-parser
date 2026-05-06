#!/usr/bin/env python3
r"""
Dev script for manual testing of ExcelWriter sheet creation scenarios.

Usage:
  python3 scripts/dev/testScenarios.py --scenario happy-path \
    --workbook data/manualCases/Maczka\ 8\ m.36.xlsx \
    --document data/manualCases/1130089950-20260225-2FF0A5000000-6A.pdf \
    --output /tmp/output_happy_path.xlsx

  python3 scripts/dev/testScenarios.py --scenario missing-sheet \
    --workbook data/manualCases/Maczka\ 8\ m.36.xlsx \
    --document data/manualCases/1130089950-20260225-2FF0A5000000-6A.pdf \
    --output /tmp/output_missing_uslugi.xlsx \
    --remove-sheet "Koszty - Usługi"
"""

import argparse
import shutil
from pathlib import Path

from openpyxl import load_workbook

from app.services.processWorkbookPackage import ProcessWorkbookPackageService


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Test ExcelWriter sheet creation scenarios",
    )
    parser.add_argument("--scenario", required=True, help="Test scenario name")
    parser.add_argument("--workbook", required=True, help="Source workbook path")
    parser.add_argument("--document", required=True, help="Document to process")
    parser.add_argument("--output", required=True, help="Output workbook path")
    parser.add_argument(
        "--remove-sheet",
        default=None,
        help="Sheet name to remove from workbook (optional)",
    )
    args = parser.parse_args()

    workbook_path = Path(args.workbook)
    output_path = Path(args.output)
    doc_path = Path(args.document)

    if not workbook_path.exists():
        print(f"Error: workbook not found: {workbook_path}")
        return

    if not doc_path.exists():
        print(f"Error: document not found: {doc_path}")
        return

    # Copy workbook to output
    output_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(workbook_path, output_path)
    print(f"Copied workbook to: {output_path}")

    # Optionally remove a sheet
    if args.remove_sheet:
        wb = load_workbook(output_path)
        if args.remove_sheet in wb.sheetnames:
            del wb[args.remove_sheet]
            wb.save(output_path)
            print(f"Removed sheet: {args.remove_sheet}")
        else:
            print(
                f"Warning: sheet '{args.remove_sheet}' not found. Available sheets: {wb.sheetnames}",
            )

    # Inspect workbook before processing
    print(f"\nBefore processing:")
    wb = load_workbook(output_path, read_only=True)
    print(f"  Sheets: {wb.sheetnames}")
    print(f"  Total sheets: {len(wb.sheetnames)}")

    # Process document
    print(f"\nProcessing document: {doc_path}")
    service = ProcessWorkbookPackageService()
    response = service.processWorkbookPackage(
        workbookPath=str(output_path),
        documentPaths=[str(doc_path)],
        allowedCategories=[],
    )

    # Inspect workbook after processing
    print(f"\nAfter processing:")
    wb = load_workbook(output_path, read_only=True)
    print(f"  Sheets: {wb.sheetnames}")
    print(f"  Total sheets: {len(wb.sheetnames)}")
    print(f"\nResults:")
    print(f"  rowsWritten: {response.rowsWritten}")
    print(f"  errors: {response.errors}")
    print(f"  warnings: {response.warnings}")

    print(f"\n✓ Test scenario '{args.scenario}' completed successfully")
    print(f"Output workbook: {output_path}")


if __name__ == "__main__":
    main()
