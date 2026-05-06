import argparse
import json
from decimal import Decimal
from pathlib import Path

from app.core.extract.structuredInvoiceParser import StructuredInvoiceParser
from app.core.export.excelRowMapper import ExcelRowMapper
from app.core.ingest.documentReader import DocumentReader
from app.core.models.pipelineModels import OcrResult
from app.core.pipeline.documentPipeline import DocumentPipeline


def _jsonDefault(
    value: object,
) -> str:
    if isinstance(
        value,
        Decimal,
    ):
        return str(
            value,
        )
    raise TypeError(
        f"Object of type {type(value).__name__} is not JSON serializable",
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Inspect a single document parse flow")
    parser.add_argument("--file", required=True, help="Source document path")
    parser.add_argument("--categories", default="", help="Comma-separated allowed categories")
    args = parser.parse_args()

    path = Path(args.file)
    if not path.exists():
        raise FileNotFoundError(f"Input file not found: {args.file}")

    categories = [c.strip() for c in args.categories.split(",") if c.strip()]

    reader = DocumentReader()
    structured = StructuredInvoiceParser()
    pipeline = DocumentPipeline()
    mapper = ExcelRowMapper()

    file_type = reader.fileTypeDetector.detect(str(path))

    if str(file_type) == "pdf":
        extracted_text = None
        try:
            extracted_text = reader.pdfTextExtractor.extract(str(path))
        except Exception:
            pass

        if extracted_text is not None and structured.canParse(extracted_text):
            context = structured.parse(
                OcrResult(
                    rawText=extracted_text,
                    lines=[
                        line.strip()
                        for line in extracted_text.splitlines()
                        if line.strip()
                    ],
                ),
                sourceFileName=path.name,
                allowedCategories=categories,
            )
            mode = "structured invoice"
        else:
            ocr_result = reader.read(str(path))
            context = pipeline.parse(
                ocrResult=ocr_result,
                allowedCategories=categories,
                sourceFileName=path.name,
            )
            mode = "receipt/document"
    else:
        ocr_result = reader.read(str(path))
        context = pipeline.parse(
            ocrResult=ocr_result,
            allowedCategories=categories,
            sourceFileName=path.name,
        )
        mode = "receipt/document"

    rows = mapper.mapRows(context)

    print(f"parse mode: {mode}")
    print("parsedDocument:")
    print(
        json.dumps(
            context.parsedDocument.model_dump(
                mode="json",
            ),
            indent=2,
            ensure_ascii=False,
            default=_jsonDefault,
        ),
    )
    print("rows:")
    print(
        json.dumps(
            [
                r.values
                for r in rows
            ],
            indent=2,
            ensure_ascii=False,
            default=_jsonDefault,
        ),
    )


if __name__ == "__main__":
    main()
