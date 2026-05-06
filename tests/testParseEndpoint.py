import pytest

from httpx import ASGITransport
from httpx import AsyncClient
from openpyxl import Workbook
from openpyxl import load_workbook

from app.main import app
from app.api.routes import parseDocument as parseDocumentRouteModule
from app.core.models.pipelineContext import PipelineContext
from app.core.models.pipelineModels import OcrResult
from app.core.models.pipelineModels import ParsedDocument
from app.core.models.pipelineModels import ParsedItem


def _createObjectWorkbook(path) -> None:
    workbook = Workbook()
    visibleSheet = workbook.active
    visibleSheet.title = "Koszty - MATERIAŁY WIDOCZNE"
    for sheetName in [
        "Koszty - Materiały NIEWIDOCZNE",
        "Koszty - Usługi",
        "Koszty - Robocizna",
    ]:
        workbook.create_sheet(
            sheetName,
        )

    for worksheet in workbook.worksheets:
        worksheet.append(
            [
                "Data",
                "Dostawca",
                "Typ dokumentu",
                "Waluta",
                "Kwota brutto dokumentu",
                "Nazwa pozycji",
                "Ilość",
                "Jednostka",
                "Cena jednostkowa brutto",
                "Wartość brutto",
                "Kategoria",
                "Plik źródłowy",
                "Surowa linia",
                "Tekst źródłowy",
                "Pewność",
                "Tryb parsowania",
                "Dodano",
            ],
        )
        worksheet.append(
            [
                "RAZEM",
            ] + [None] * 15 + ["=SUM(J2:J2)"],
        )

    workbook.save(
        path,
    )


@pytest.mark.anyio
async def testParseEndpointReturnsExtractedFields() -> None:
    transport = ASGITransport(
        app=app,
    )

    async with AsyncClient(
        transport=transport,
        base_url="http://testserver",
    ) as client:
        response = await client.post(
            "/parse",
            json={
                "rawText": "Paragon fiskalny\nData: 15.03.2026\nSuma 19,99 PLN",
                "lines": [
                    "Paragon fiskalny",
                    "Data: 15.03.2026",
                    "Suma 19,99 PLN",
                ],
                "allowedCategories": [
                    "meals",
                ],
            },
        )

    assert response.status_code == 200
    assert response.json() == {
        "documentType": "receipt",
        "issueDate": "2026-03-15",
        "vendorName": None,
        "currency": "PLN",
        "totalGross": "19.99",
        "items": [],
    }


@pytest.mark.anyio
async def testParseEndpointPreservesResponseSchemaShape() -> None:
    transport = ASGITransport(
        app=app,
    )

    async with AsyncClient(
        transport=transport,
        base_url="http://testserver",
    ) as client:
        response = await client.post(
            "/parse",
            json={
                "rawText": "Text only",
            },
        )

    assert response.status_code == 200
    assert set(response.json().keys()) == {
        "documentType",
        "issueDate",
        "vendorName",
        "currency",
        "totalGross",
        "items",
    }


@pytest.mark.anyio
async def testParseFileDebugEndpointReturnsOcrAndPipelineData(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fakeRead(
        filePath: str,
    ) -> OcrResult:
        assert filePath.endswith(
            ".png",
        )
        return OcrResult(
            rawText="Paragon fiskalny\nData: 15.03.2026\nSuma 19,99 PLN",
            lines=[
                "Paragon fiskalny",
                "Data: 15.03.2026",
                "Suma 19,99 PLN",
            ],
        )

    monkeypatch.setattr(
        parseDocumentRouteModule.documentReader,
        "read",
        fakeRead,
    )

    transport = ASGITransport(
        app=app,
    )

    async with AsyncClient(
        transport=transport,
        base_url="http://testserver",
    ) as client:
        response = await client.post(
            "/parse-file-debug",
            files={
                "file": (
                    "receipt.png",
                    b"fake-image-content",
                    "image/png",
                ),
            },
        )

    assert response.status_code == 200
    body = response.json()
    assert body["ocrRawText"] == "Paragon fiskalny\nData: 15.03.2026\nSuma 19,99 PLN"
    assert body["ocrLines"] == [
        "Paragon fiskalny",
        "Data: 15.03.2026",
        "Suma 19,99 PLN",
    ]
    assert body["candidateItemLines"] == []
    assert body["candidateItems"] == []
    assert body["llmRawResponse"] is None
    assert isinstance(
        body["notes"],
        list,
    )
    assert body["parsedDocument"] == {
        "documentType": "receipt",
        "issueDate": "2026-03-15",
        "vendorName": None,
        "currency": "PLN",
        "totalGross": "19.99",
        "items": [],
    }


@pytest.mark.anyio
async def testParseFileDebugReturnsItemsFromMockedLlm(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fakeRead(
        filePath: str,
    ) -> OcrResult:
        return OcrResult(
            rawText="Paragon fiskalny\nAction\nBaton 8,99\nSuma 8,99",
            lines=[
                "Paragon fiskalny",
                "Action",
                "Baton 8,99",
                "Suma 8,99",
            ],
        )

    def fakeParse(
        ocrResult: OcrResult,
        allowedCategories: list[str] | None = None,
        documentId: str | None = None,
        sourceFileName: str | None = None,
    ) -> PipelineContext:
        assert ocrResult.rawText == "Paragon fiskalny\nAction\nBaton 8,99\nSuma 8,99"
        assert allowedCategories == [
            "groceries",
        ]
        assert sourceFileName == "receipt.pdf"
        return PipelineContext(
            ocrResult=ocrResult,
            candidateItemLines=[
                "Baton 8,99",
            ],
            candidateItems=[
                {
                    "candidateId": "candidate-1",
                    "rawLine": "Baton 8,99",
                    "nameCandidate": "Baton",
                    "amountCandidate": "8.99",
                },
            ],
            llmRawResponse='{"vendorName":"Action","items":[{"name":"Baton","amount":"8.99","category":"groceries"}]}',
            parsedDocument=ParsedDocument(
                documentType="receipt",
                issueDate=None,
                vendorName="Action",
                currency="PLN",
                totalGross="8.99",
                items=[
                    ParsedItem(
                        name="Baton",
                        amount="8.99",
                        category="groceries",
                    ),
                ],
            ),
            notes=[
                "normalized document",
                "llm enrichment applied",
            ],
        )

    monkeypatch.setattr(
        parseDocumentRouteModule.documentReader,
        "read",
        fakeRead,
    )
    monkeypatch.setattr(
        parseDocumentRouteModule.documentPipeline,
        "parse",
        fakeParse,
    )

    transport = ASGITransport(
        app=app,
    )

    async with AsyncClient(
        transport=transport,
        base_url="http://testserver",
    ) as client:
        response = await client.post(
            "/parse-file-debug",
            files={
                "file": (
                    "receipt.pdf",
                    b"%PDF-1.4 test content",
                    "application/pdf",
                ),
                "allowedCategoriesJson": (
                    None,
                    '["groceries"]',
                ),
            },
        )

    assert response.status_code == 200
    assert response.json() == {
        "ocrRawText": "Paragon fiskalny\nAction\nBaton 8,99\nSuma 8,99",
        "ocrLines": [
            "Paragon fiskalny",
            "Action",
            "Baton 8,99",
            "Suma 8,99",
        ],
        "candidateItemLines": [
            "Baton 8,99",
        ],
        "candidateItems": [
            {
                "candidateId": "candidate-1",
                "rawLine": "Baton 8,99",
                "nameCandidate": "Baton",
                "amountCandidate": "8.99",
            },
        ],
        "llmRawResponse": '{"vendorName":"Action","items":[{"name":"Baton","amount":"8.99","category":"groceries"}]}',
        "notes": [
            "normalized document",
            "llm enrichment applied",
        ],
        "parsedDocument": {
            "documentType": "receipt",
            "issueDate": None,
            "vendorName": "Action",
            "currency": "PLN",
            "totalGross": "8.99",
            "items": [
                {
                    "name": "Baton",
                    "amount": "8.99",
                    "category": "groceries",
                },
            ],
        },
    }


@pytest.mark.anyio
async def testParseFileDebugReturnsEmptyItemsWhenLlmFails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fakeRead(
        filePath: str,
    ) -> OcrResult:
        return OcrResult(
            rawText="Paragon fiskalny\nGreen Cafe\nLatte 19,99\nSuma 19,99 PLN",
            lines=[
                "Paragon fiskalny",
                "Green Cafe",
                "Latte 19,99",
                "Suma 19,99 PLN",
            ],
        )

    def fakeParse(
        ocrResult: OcrResult,
        allowedCategories: list[str] | None = None,
        documentId: str | None = None,
        sourceFileName: str | None = None,
    ) -> PipelineContext:
        return PipelineContext(
            ocrResult=ocrResult,
            parsedDocument=ParsedDocument(
                documentType="receipt",
                issueDate=None,
                vendorName="Green Cafe",
                currency="PLN",
                totalGross="19.99",
                items=[],
            ),
            notes=[
                "normalized document",
                "llm enrichment failed: invalid JSON",
            ],
        )

    monkeypatch.setattr(
        parseDocumentRouteModule.documentReader,
        "read",
        fakeRead,
    )
    monkeypatch.setattr(
        parseDocumentRouteModule.documentPipeline,
        "parse",
        fakeParse,
    )

    transport = ASGITransport(
        app=app,
    )

    async with AsyncClient(
        transport=transport,
        base_url="http://testserver",
    ) as client:
        response = await client.post(
            "/parse-file-debug",
            files={
                "file": (
                    "receipt.pdf",
                    b"%PDF-1.4 test content",
                    "application/pdf",
                ),
            },
        )

    assert response.status_code == 200
    assert response.json()["parsedDocument"]["items"] == []


@pytest.mark.anyio
async def testParseFileAndExportWritesItemRowsAndReturnsMetadata(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    workbookPath = tmp_path / "object.xlsx"
    _createObjectWorkbook(
        workbookPath,
    )

    def fakeRead(
        filePath: str,
    ) -> OcrResult:
        return OcrResult(
            rawText="Paragon fiskalny\nAction\nMilk 4,50\nBread 8,00\nSuma 12,50",
            lines=[
                "Paragon fiskalny",
                "Action",
                "Milk 4,50",
                "Bread 8,00",
                "Suma 12,50",
            ],
        )

    def fakeParse(
        ocrResult: OcrResult,
        allowedCategories: list[str] | None = None,
        documentId: str | None = None,
        sourceFileName: str | None = None,
    ) -> PipelineContext:
        return PipelineContext(
            sourceFileName=sourceFileName,
            ocrResult=ocrResult,
            parsedDocument=ParsedDocument(
                documentType="receipt",
                issueDate="2026-03-15",
                vendorName="Action",
                currency="PLN",
                totalGross="12.50",
                items=[
                    ParsedItem(
                        name="Milk",
                        amount="4.50",
                        category="usługi",
                        rawLine="Milk 4,50",
                        confidence=0.91,
                    ),
                    ParsedItem(
                        name="Bread",
                        amount="8.00",
                        category="robocizna",
                        rawLine="Bread 8,00",
                        confidence=0.88,
                    ),
                ],
            ),
            notes=[
                "llm enrichment applied",
            ],
        )

    monkeypatch.setattr(
        parseDocumentRouteModule.documentReader,
        "read",
        fakeRead,
    )
    monkeypatch.setattr(
        parseDocumentRouteModule.documentPipeline,
        "parse",
        fakeParse,
    )

    transport = ASGITransport(
        app=app,
    )

    async with AsyncClient(
        transport=transport,
        base_url="http://testserver",
    ) as client:
        response = await client.post(
            "/parse-file-and-export",
            files={
                "file": (
                    "receipt.pdf",
                    b"%PDF-1.4 test content",
                    "application/pdf",
                ),
                "workbookPath": (
                    None,
                    str(workbookPath),
                ),
            },
        )

    assert response.status_code == 200
    body = response.json()
    assert body["parsedDocument"] == {
        "documentType": "receipt",
        "issueDate": "2026-03-15",
        "vendorName": "Action",
        "currency": "PLN",
        "totalGross": "12.50",
        "items": [
            {
                "name": "Milk",
                "amount": "4.50",
                "category": "usługi",
            },
            {
                "name": "Bread",
                "amount": "8.00",
                "category": "robocizna",
            },
        ],
    }
    assert body["rowsWritten"] == 2
    assert body["workbookPath"] == str(
        workbookPath,
    )

    workbook = load_workbook(
        body["workbookPath"],
    )
    serviceSheet = workbook["Koszty - Usługi"]
    laborSheet = workbook["Koszty - Robocizna"]
    assert serviceSheet["A2"].value == "2026-03-15"
    assert serviceSheet["F2"].value == "Milk"
    assert serviceSheet["J2"].value == "4.50"
    assert serviceSheet["K2"].value == "usługi"
    assert serviceSheet["L2"].value == "receipt.pdf"
    assert serviceSheet["M2"].value == "Milk 4,50"
    assert serviceSheet["P2"].value == "llm"
    assert isinstance(
        serviceSheet["Q2"].value,
        str,
    )

    assert laborSheet["A2"].value == "2026-03-15"
    assert laborSheet["F2"].value == "Bread"
    assert laborSheet["J2"].value == "8.00"
    assert laborSheet["K2"].value == "robocizna"


@pytest.mark.anyio
async def testParseFileAndExportWritesFallbackRowWithoutItems(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    workbookPath = tmp_path / "object.xlsx"
    _createObjectWorkbook(
        workbookPath,
    )

    def fakeRead(
        filePath: str,
    ) -> OcrResult:
        return OcrResult(
            rawText="Paragon fiskalny\nAction\nSuma 12,50",
            lines=[
                "Paragon fiskalny",
                "Action",
                "Suma 12,50",
            ],
        )

    def fakeParse(
        ocrResult: OcrResult,
        allowedCategories: list[str] | None = None,
        documentId: str | None = None,
        sourceFileName: str | None = None,
    ) -> PipelineContext:
        return PipelineContext(
            sourceFileName=sourceFileName,
            ocrResult=ocrResult,
            parsedDocument=ParsedDocument(
                documentType="receipt",
                issueDate=None,
                vendorName="Action",
                currency="PLN",
                totalGross="12.50",
                items=[],
            ),
            notes=[],
        )

    monkeypatch.setattr(
        parseDocumentRouteModule.documentReader,
        "read",
        fakeRead,
    )
    monkeypatch.setattr(
        parseDocumentRouteModule.documentPipeline,
        "parse",
        fakeParse,
    )

    transport = ASGITransport(
        app=app,
    )

    async with AsyncClient(
        transport=transport,
        base_url="http://testserver",
    ) as client:
        response = await client.post(
            "/parse-file-and-export",
            files={
                "file": (
                    "receipt.pdf",
                    b"%PDF-1.4 test content",
                    "application/pdf",
                ),
                "workbookPath": (
                    None,
                    str(workbookPath),
                ),
            },
        )

    assert response.status_code == 200
    body = response.json()
    assert body["rowsWritten"] == 0
    assert body["workbookPath"] == str(
        workbookPath,
    )

    workbook = load_workbook(
        body["workbookPath"],
    )
    assert "Koszty - Inne" not in workbook.sheetnames
