from app.core.models.pipelineModels import NormalizedDocument


class DocumentProfiler:
    def profile(
        self,
        document: NormalizedDocument,
    ) -> tuple[str | None, str | None]:
        cleanedText = document.cleanedText.lower()

        if (
            "paragon fiskalny" in cleanedText
            or "paragon" in cleanedText
        ):
            return (
                "receipt",
                "high",
            )

        if (
            "faktura vat" in cleanedText
            or "faktura" in cleanedText
        ):
            return (
                "invoice",
                "high",
            )

        return (
            None,
            "low",
        )
