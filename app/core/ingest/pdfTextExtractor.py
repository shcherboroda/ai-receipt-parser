class PdfTextExtractor:
    def extract(
        self,
        filePath: str,
    ) -> str | None:
        from pypdf import PdfReader

        reader = PdfReader(
            filePath,
        )
        extractedPages: list[str] = []

        for page in reader.pages:
            pageText = page.extract_text() or ""
            if pageText.strip():
                extractedPages.append(
                    pageText.strip(),
                )

        if not extractedPages:
            return None

        rawText = "\n".join(
            extractedPages,
        ).strip()
        return rawText or None
