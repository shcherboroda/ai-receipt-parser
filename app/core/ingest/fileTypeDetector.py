from enum import StrEnum
from pathlib import Path


class FileType(
    StrEnum,
):
    IMAGE = "image"
    PDF = "pdf"
    UNSUPPORTED = "unsupported"


class FileTypeDetector:
    _imageExtensions = {
        ".jpg",
        ".jpeg",
        ".png",
        ".webp",
        ".bmp",
        ".tiff",
    }

    def detect(
        self,
        fileName: str,
    ) -> str:
        suffix = Path(
            fileName,
        ).suffix.lower()

        if suffix in self._imageExtensions:
            return FileType.IMAGE

        if suffix == ".pdf":
            return FileType.PDF

        return FileType.UNSUPPORTED
