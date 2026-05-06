# ai-receipt-parser

FastAPI backend for parsing receipts and invoices into structured JSON, with LLM enrichment and Excel export capabilities.

## Features

- **Receipt Parsing**: Extract structured data from receipt images and PDFs
- **Structured Invoice Parsing**: Parse structured PDF invoices directly
- **LLM Enrichment**: Use Gemini for enhanced item categorization and vendor detection
- **Benchmarking**: Compare LLM providers (Ollama, Gemini) with multiple input modes:
  - `text-only`: OCR text only
  - `image-only`: Receipt images only
  - `image+text`: Combined image and OCR text
- **Workbook Export**: Export parsed data to Excel workbooks with categorized sheets
- **API Endpoints**:
  - `POST /parse`: Parse raw OCR text
  - `POST /parse-file`: Parse uploaded files (images/PDFs)
  - `POST /parse-file-and-export`: Parse and export to Excel workbook

## Requirements

- Python 3.12
- Tesseract OCR (for scanned PDFs)

## Setup

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -e ".[dev]"
```

Install system dependencies:

```bash
sudo apt-get update
sudo apt-get install -y tesseract-ocr
```

## Environment Variables

Set the following environment variables or use a `.env` file:

- `GEMINI_API_KEY`: Your Google Gemini API key
- `LLM_PROVIDER`: Active LLM provider for the app flow. Keep as `gemini`
- `OLLAMA_ENABLED`: Optional experimental switch for Ollama. Default: `false`
- `OLLAMA_BASE_URL`: Ollama server URL (default: http://127.0.0.1:11434)
- `OLLAMA_MODEL_NAME`: Ollama model name (default: qwen2.5:7b-instruct)

## Run The Server

```bash
make run-api
# or
uvicorn app.main:app --reload
```

The API will be available at `http://127.0.0.1:8000`.

## Run Tests

```bash
make test
# or
pytest
```

## Supported Input Types

- Images: `.jpg`, `.jpeg`, `.png`, `.webp`, `.bmp`, `.tiff`
- PDFs with embedded text: direct text extraction is attempted first
- Scanned PDFs: pages are rendered to images and sent through OCR

## OCR And PDF Dependencies

Python dependencies are declared in `pyproject.toml`:

- `pypdf` for direct PDF text extraction
- `pymupdf` for rendering PDF pages to images
- `pillow` for image loading
- `pytesseract` for OCR
- `python-multipart` for FastAPI file uploads
- `openpyxl` for Excel export

## API Usage

### Parse Raw Text

```bash
curl -X POST "http://127.0.0.1:8000/parse" \
  -H "Content-Type: application/json" \
  -d '{"rawText": "receipt text here", "lines": ["line1", "line2"]}'
```

### Parse Uploaded Files

```bash
curl -X POST "http://127.0.0.1:8000/parse-file" \
  -F "file=@receipt.jpg"
```

### Parse and Export to Excel

```bash
curl -X POST "http://127.0.0.1:8000/parse-file-and-export" \
  -F "file=@receipt.jpg" \
  -F "workbookPath=exports/myWorkbook.xlsx"
```

## Benchmarking

Compare LLM performance across providers and input modes:

```bash
make benchmark
# Shows help and usage examples

# Example: Run Gemini text-only benchmark
python -m app.benchmark.runBenchmark receipt.jpg --provider gemini_text_only

# Example: Run Ollama benchmark
python -m app.benchmark.runBenchmark receipt.jpg --provider ollama
```

Results are saved to `benchmarkResults/` with timestamps.

## Developer Commands

- `make test`: Run test suite
- `make benchmark`: Show benchmark help
- `make run-api`: Start development server
- `make state-audit`: Generate project state audit
- `make clean-pycache`: Remove Python cache files
