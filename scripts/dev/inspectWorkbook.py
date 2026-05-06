import argparse
from pathlib import Path

from openpyxl import load_workbook


def main() -> None:
    parser = argparse.ArgumentParser(description="Inspect workbook sheets and rows")
    parser.add_argument("--workbook", required=True, help="Workbook path")
    args = parser.parse_args()

    wb_path = Path(args.workbook)
    if not wb_path.exists():
        raise FileNotFoundError(f"Workbook not found: {wb_path}")

    workbook = load_workbook(wb_path, read_only=True)

    print(f"Workbook: {wb_path}")
    print("Sheets:")
    for name in workbook.sheetnames:
        print(f"- {name}")

    for name in workbook.sheetnames:
        sheet = workbook[name]
        print(f"\nSheet: {name}")

        rows = list(sheet.iter_rows(values_only=True))
        if not rows:
            print("  (empty)")
            continue

        start = max(0, len(rows) - 5)
        for i, row in enumerate(rows[start:], start + 1):
            print(f"  {i}: {row}")


if __name__ == "__main__":
    main()
