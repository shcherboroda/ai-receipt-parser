from decimal import Decimal

from pydantic import BaseModel
from pydantic import Field


class ParseDocumentRequest(
    BaseModel,
):
    rawText: str
    lines: list[str] = Field(
        default_factory=list,
    )
    allowedCategories: list[str] = Field(
        default_factory=list,
    )


class ParseDocumentResponse(
    BaseModel,
):
    class Item(
        BaseModel,
    ):
        name: str
        amount: Decimal | None = None
        category: str | None = None

    documentType: str | None = None
    issueDate: str | None = None
    vendorName: str | None = None
    currency: str | None = None
    totalGross: str | None = None
    items: list[Item] = Field(
        default_factory=list,
    )


class ParseFileDebugResponse(
    BaseModel,
):
    ocrRawText: str
    ocrLines: list[str] = Field(
        default_factory=list,
    )
    candidateItemLines: list[str] = Field(
        default_factory=list,
    )
    candidateItems: list[dict[str, str | None]] = Field(
        default_factory=list,
    )
    llmRawResponse: str | None = None
    notes: list[str] = Field(
        default_factory=list,
    )
    parsedDocument: ParseDocumentResponse


class ParseFileAndExportResponse(
    BaseModel,
):
    parsedDocument: ParseDocumentResponse
    workbookPath: str
    rowsWritten: int


class ProcessWorkbookPackageRequest(
    BaseModel,
):
    workbookPath: str
    documentPaths: list[str]
    allowedCategories: list[str] = Field(
        default_factory=list,
    )


class ProcessedDocumentSummary(
    BaseModel,
):
    documentPath: str
    documentType: str | None
    rowsWritten: int
    failedToCategorize: bool = False
    categorizationFailureReason: str | None = None
    skippedRows: int = 0
    rows: list = Field(  # List of ExcelRow from excelRowMapper
        default_factory=list,
    )
    skippedCategories: list[str] = Field(
        default_factory=list,
    )
    skippedSheets: list[str] = Field(
        default_factory=list,
    )
    notes: list[str] = Field(
        default_factory=list,
    )
    parsedDocument: ParseDocumentResponse


class ProcessWorkbookPackageResponse(
    BaseModel,
):
    workbookPath: str
    status: str = "success"
    friendlyMessage: str | None = None
    workbookChanged: bool = False
    rowsWritten: int
    skippedRows: int = 0
    failedToCategorizeDocuments: int = 0
    processedDocuments: list[ProcessedDocumentSummary]
    failedDocuments: list[str] = Field(
        default_factory=list,
    )
    skippedCategories: list[str] = Field(
        default_factory=list,
    )
    skippedSheets: list[str] = Field(
        default_factory=list,
    )
    warnings: list[str] = Field(
        default_factory=list,
    )
    errors: list[str] = Field(
        default_factory=list,
    )
