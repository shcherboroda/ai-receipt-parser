#!/usr/bin/env bash

set -euo pipefail

outFile="${1:-projectAudit.txt}"

{
    echo "===== PWD ====="
    pwd
    echo

    echo "===== APP FILES ====="
    find app -type f | sort
    echo

    echo "===== TEST FILES ====="
    find tests -maxdepth 1 -type f | sort
    echo

    echo "===== APP MAIN ====="
    sed -n '1,220p' app/main.py
    echo

    echo "===== CONFIG ====="
    sed -n '1,220p' app/core/config.py
    echo

    echo "===== LOGGING ====="
    sed -n '1,220p' app/core/logging.py
    echo

    echo "===== SEARCH: FASTAPI / PIPELINE / LLM ====="
    grep -R -n -E "FastAPI\\(|@app\\.post|@router\\.post|ollama|llm|pipeline|extract|normalize|candidate|vendor|totalGross|issueDate|documentType|currency|item" app tests || true
    echo

    echo "===== SEARCH: EXCEL / XLSX ====="
    grep -R -n -E "openpyxl|xlsx|excel|worksheet|workbook|append\\(" app tests || true
    echo

    echo "===== SEARCH: OCR / PDF / IMAGE ====="
    grep -R -n -E "tesseract|pytesseract|pymupdf|fitz|pypdf|pdf|image|jpeg|png|ocr" app tests || true
    echo

    echo "===== PYPROJECT ====="
    sed -n '1,220p' pyproject.toml
    echo

    echo "===== README ====="
    sed -n '1,220p' README.md
    echo
} > "$outFile"

echo "Audit written to $outFile"