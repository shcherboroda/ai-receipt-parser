import re
from pathlib import Path

import pytest

from httpx import ASGITransport
from httpx import AsyncClient
from openpyxl import Workbook

from app.main import app
from app.api.routes import parseDocument as parseDocumentRouteModule
from app.core.artifactStorage import ArtifactStorage
from app.core.models.pipelineContext import PipelineContext
from app.core.models.pipelineModels import OcrResult
from app.core.models.pipelineModels import ParsedDocument
from app.core.models.pipelineModels import ParsedItem


def _createObjectWorkbook(
    path: Path,
) -> None:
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


class _StubFileTypeDetector:
    def detect(
        self,
        filePath: str,
    ) -> str:
        return "image"


@pytest.mark.anyio
async def testClientPortalUploadProcessAndDownloadArtifacts(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    workbookPath = tmp_path / "client.xlsx"
    _createObjectWorkbook(
        workbookPath,
    )

    artifactStorage = ArtifactStorage()
    artifactStorage.artifactsDir = tmp_path / "artifacts"
    artifactStorage.artifactsDir.mkdir(
        exist_ok=True,
    )
    parseDocumentRouteModule.processWorkbookPackageService.artifactStorage = artifactStorage
    parseDocumentRouteModule.documentReader.fileTypeDetector = _StubFileTypeDetector()

    def fakeRead(
        filePath: str,
    ) -> OcrResult:
        return OcrResult(
            rawText="Faktura\nVendor\nService 12,50\nSuma 12,50",
            lines=[
                "Faktura",
                "Vendor",
                "Service 12,50",
                "Suma 12,50",
            ],
        )

    def fakeParse(
        ocrResult: OcrResult,
        allowedCategories: list[str] | None = None,
        documentId: str | None = None,
        sourceFileName: str | None = None,
    ) -> PipelineContext:
        assert allowedCategories == [
            "usługi",
            "robocizna",
        ]
        return PipelineContext(
            sourceFileName=sourceFileName,
            ocrResult=ocrResult,
            parsedDocument=ParsedDocument(
                documentType="invoice",
                issueDate="2026-04-15",
                vendorName="Vendor",
                currency="PLN",
                totalGross="12.50",
                items=[
                    ParsedItem(
                        name="Service",
                        amount="12.50",
                        category="usługi",
                        rawLine="Service 12,50",
                        confidence=0.97,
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
        formResponse = await client.get(
            "/client",
        )
        assert formResponse.status_code == 200
        assert "Upload Workbook Package" in formResponse.text

        processResponse = await client.post(
            "/client/process",
            files=[
                (
                    "workbook",
                    (
                        "client.xlsx",
                        workbookPath.read_bytes(),
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    ),
                ),
                (
                    "documents",
                    (
                        "receipt-1.jpg",
                        b"fake-image-1",
                        "image/jpeg",
                    ),
                ),
                (
                    "documents",
                    (
                        "receipt-2.jpg",
                        b"fake-image-2",
                        "image/jpeg",
                    ),
                ),
                (
                    "allowedCategories",
                    (
                        None,
                        "usługi, robocizna",
                    ),
                ),
            ],
            follow_redirects=False,
        )

        assert processResponse.status_code == 303
        resultLocation = processResponse.headers["location"]
        runIdMatch = re.fullmatch(
            r"/client/runs/([^/]+)",
            resultLocation,
        )
        assert runIdMatch is not None
        runId = runIdMatch.group(
            1,
        )

        resultResponse = await client.get(
            resultLocation,
        )
        assert resultResponse.status_code == 200
        assert "Processing Result" in resultResponse.text
        assert "success" in resultResponse.text
        assert ">2<" in resultResponse.text
        assert "updated workbook" in resultResponse.text
        assert "original workbook" in resultResponse.text
        assert "parse_summary.json" in resultResponse.text
        assert "workbook_diff.json" in resultResponse.text

        for fileName in [
            "client_original.xlsx",
            "client_updated.xlsx",
            "parse_summary.json",
            "workbook_diff.json",
        ]:
            downloadResponse = await client.get(
                f"/client/runs/{runId}/downloads/{fileName}",
            )
            assert downloadResponse.status_code == 200
            assert downloadResponse.content
