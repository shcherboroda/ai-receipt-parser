import argparse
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
    parser = argparse.ArgumentParser(description="Run workbook package processing")
    parser.add_argument("--workbook", required=True, help="Path to target workbook")
    parser.add_argument("--docs", nargs="+", required=True, help="Source document paths")
    parser.add_argument("--categories", default="", help="Comma-separated allowed categories")
    args = parser.parse_args()

    categories = [c.strip() for c in args.categories.split(",") if c.strip()]

    service = ProcessWorkbookPackageService()
    response = service.processWorkbookPackage(
        workbookPath=args.workbook,
        documentPaths=args.docs,
        allowedCategories=categories,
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
