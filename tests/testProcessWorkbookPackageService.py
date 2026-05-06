from pathlib import Path

from openpyxl import Workbook
from openpyxl import load_workbook

from app.core.artifactStorage import ArtifactStorage
from app.core.models.pipelineContext import PipelineContext
from app.core.models.pipelineModels import OcrResult
from app.core.models.pipelineModels import ParsedDocument
from app.core.models.pipelineModels import ParsedItem
from app.services.processWorkbookPackage import ProcessWorkbookPackageService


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


class _StubDocumentReader:
    def __init__(
        self,
    ) -> None:
        self.fileTypeDetector = _StubFileTypeDetector()

    def read(
        self,
        filePath: str,
    ) -> OcrResult:
        return OcrResult(
            rawText="ACTION\npufa róż.war tal 269,85",
            lines=[
                "ACTION",
                "pufa róż.war tal 269,85",
            ],
        )


class _StubDocumentPipeline:
    def parse(
        self,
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
                vendorName="ACTION",
                currency="PLN",
                totalGross="269.85",
                items=[
                    ParsedItem(
                        name="pufa róż.war tal",
                        amount="269.85",
                        category="inne",
                        rawLine="016624 pufa róż.war tal 269.85",
                    ),
                ],
            ),
            notes=[
                "llm enrichment applied",
            ],
        )


class _VisibleRowDocumentPipeline:
    def parse(
        self,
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
                vendorName="ACTION",
                currency="PLN",
                totalGross="269.85",
                items=[
                    ParsedItem(
                        name="pufa róż.war tal",
                        amount="269.85",
                        category="materiały widoczne",
                        rawLine="016624 pufa róż.war tal 269.85",
                    ),
                ],
            ),
            notes=[
                "llm enrichment applied",
            ],
        )


def testProcessWorkbookPackageAddsWorkbookDebugForRowsSkippedBeforeWriter(
    tmp_path: Path,
) -> None:
    workbookPath = tmp_path / "object.xlsx"
    _createObjectWorkbook(
        workbookPath,
    )
    documentPath = tmp_path / "receipt.jpeg"
    documentPath.write_bytes(
        b"fake-image",
    )

    service = ProcessWorkbookPackageService(
        documentPipeline=_StubDocumentPipeline(),
        documentReader=_StubDocumentReader(),
    )

    response = service.processWorkbookPackage(
        workbookPath=str(workbookPath),
        documentPaths=[
            str(documentPath),
        ],
        sourceFileNames=[
            "receipt.jpeg",
        ],
        allowedCategories=[
            "materiały widoczne",
            "materiały niewidoczne",
            "usługi",
            "robocizna",
            "inne",
        ],
    )

    assert response.status == "failed"
    assert response.rowsWritten == 0
    assert response.workbookChanged is False
    assert response.processedDocuments[0].skippedRows == 1
    assert "workbook debug: mappedRows=1 categories=['inne'] targetSheets=['Koszty - Inne']" in response.processedDocuments[0].notes
    assert "workbook debug: targetSheet='Koszty - Inne' exists=no" in response.processedDocuments[0].notes
    assert any(
        "skippedBeforeWriter=yes" in warning
        for warning in response.warnings
    )
    assert "workbook debug: writerInputRows=0" in response.warnings
    assert any(
        "writer not called because there were no eligible rows" in warning
        for warning in response.warnings
    )


def testProcessWorkbookPackagePreservesOriginalWorkbookAndUsesNamedArtifacts(
    tmp_path: Path,
) -> None:
    workbookPath = tmp_path / "Maczka 8 m.36.xlsx"
    _createObjectWorkbook(
        workbookPath,
    )
    originalBytes = workbookPath.read_bytes()

    documentPath = tmp_path / "receipt.jpeg"
    documentPath.write_bytes(
        b"fake-image",
    )

    artifactStorage = ArtifactStorage()
    artifactStorage.artifactsDir = tmp_path / "artifacts"
    artifactStorage.artifactsDir.mkdir(
        exist_ok=True,
    )

    service = ProcessWorkbookPackageService(
        documentPipeline=_VisibleRowDocumentPipeline(),
        documentReader=_StubDocumentReader(),
        artifactStorage=artifactStorage,
    )

    response = service.processWorkbookPackage(
        workbookPath=str(workbookPath),
        documentPaths=[
            str(documentPath),
        ],
        sourceFileNames=[
            "receipt.jpeg",
        ],
        allowedCategories=[
            "materiały widoczne",
        ],
    )

    assert workbookPath.read_bytes() == originalBytes
    assert response.workbookPath != str(
        workbookPath,
    )
    assert Path(
        response.workbookPath,
    ).exists()

    originalWorkbook = load_workbook(
        workbookPath,
    )
    updatedWorkbook = load_workbook(
        response.workbookPath,
    )

    originalSheet = originalWorkbook["Koszty - MATERIAŁY WIDOCZNE"]
    updatedSheet = updatedWorkbook["Koszty - MATERIAŁY WIDOCZNE"]

    originalValues = [
        cell.value
        for cell in originalSheet["A"]
    ]
    updatedValues = [
        cell.value
        for cell in updatedSheet["A"]
    ]

    assert "pufa róż.war tal" not in originalValues
    assert "pufa róż.war tal" in updatedValues

    artifactRunDirs = sorted(
        path
        for path in artifactStorage.artifactsDir.iterdir()
        if path.is_dir()
    )
    assert len(
        artifactRunDirs,
    ) == 1

    artifactFiles = {
        path.name
        for path in artifactRunDirs[0].iterdir()
    }
    assert "Maczka 8 m.36_original.xlsx" in artifactFiles
    assert "Maczka 8 m.36_updated.xlsx" in artifactFiles
