from pathlib import Path


class ObjectWorkbookResolver:
    def resolveWorkbookPath(
        self,
        workbookPath: str,
    ) -> Path:
        resolvedPath = Path(
            workbookPath,
        )
        if resolvedPath.suffix.lower() != ".xlsx":
            raise ValueError(
                "object workbook path must point to an .xlsx file.",
            )

        resolvedPath.parent.mkdir(
            parents=True,
            exist_ok=True,
        )
        return resolvedPath
