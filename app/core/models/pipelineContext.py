from pydantic import BaseModel
from pydantic import Field

from app.core.models.pipelineModels import DeterministicExtraction
from app.core.models.pipelineModels import NormalizedDocument
from app.core.models.pipelineModels import OcrResult
from app.core.models.pipelineModels import ParsedDocument


class PipelineContext(
    BaseModel,
):
    documentId: str | None = None
    sourceFileName: str | None = None

    ocrResult: OcrResult | None = None
    normalizedDocument: NormalizedDocument | None = None
    deterministicExtraction: DeterministicExtraction | None = None
    parsedDocument: ParsedDocument | None = None

    allowedCategories: list[str] = Field(
        default_factory=list,
    )
    candidateItemLines: list[str] = Field(
        default_factory=list,
    )
    candidateItems: list[dict[str, str | None]] = Field(
        default_factory=list,
    )

    shouldUseLlm: bool = False
    llmRawResponse: str | None = None

    notes: list[str] = Field(
        default_factory=list,
    )
