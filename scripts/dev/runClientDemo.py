from pathlib import Path

from app.services.processWorkbookPackage import ProcessWorkbookPackageService


def _resolveDevCause(
    response,
) -> str | None:
    candidates: list[str] = []
    candidates.extend(
        response.errors,
    )
    candidates.extend(
        response.warnings,
    )
    for document in response.processedDocuments:
        candidates.extend(
            document.notes,
        )

    for candidate in candidates:
        lowered = candidate.lower()
        if "429" in lowered or "quota" in lowered:
            return "Gemini request failed with status 429"
        if (
            "invalid api key" in lowered
            or "api key is not configured" in lowered
            or "401" in lowered
            or "403" in lowered
        ):
            return "Gemini API key is invalid or missing"
        if "timeout" in lowered or "timed out" in lowered:
            return "Gemini request timed out"
        if "failed to write to workbook" in lowered or "workbook write" in lowered:
            return candidate

    return None


def main() -> None:
    data_dir = Path("data/client")
    workbook_files = list(data_dir.glob("*.xlsx"))
    document_files = list(data_dir.glob("*.pdf"))

    if not workbook_files:
        print("No client workbook files found in data/client")
        return

    if not document_files:
        print("No client document files found in data/client")
        return

    workbook_path = str(workbook_files[0])
    documents = [str(p) for p in document_files]

    service = ProcessWorkbookPackageService()
    response = service.processWorkbookPackage(
        workbookPath=workbook_path,
        documentPaths=documents,
        allowedCategories=[],
    )

    print(f"status: {response.status}")
    print(f"friendlyMessage: {response.friendlyMessage}")
    print(f"rowsWritten: {response.rowsWritten}")
    print(f"workbookChanged: {'yes' if response.workbookChanged else 'no'}")
    print(f"failedToCategorizeDocuments: {response.failedToCategorizeDocuments}")
    print(f"workbookPath: {response.workbookPath}")
    devCause = _resolveDevCause(
        response,
    )
    if devCause is not None:
        print(f"devCause: {devCause}")


if __name__ == "__main__":
    main()
