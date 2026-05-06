from app.core.llm.prompts import buildBenchmarkExtractionPrompt
from app.core.llm.prompts import buildEnrichmentPrompt


def testBuildEnrichmentPromptContainsRequiredInstructionsAndInputs() -> None:
    prompt = buildEnrichmentPrompt(
        cleanedText="Paragon fiskalny\nACTION\nBaton 5,99\nSuma 5,99",
        deterministicFields={
            "documentType": "receipt",
            "issueDate": "2026-03-19",
            "currency": "PLN",
            "totalGross": "5.99",
        },
        candidateItems=[
            {
                "candidateId": "candidate-1",
                "rawLine": "123456 Baton 5,99",
                "nameCandidate": "Baton",
                "amountCandidate": "5.99",
            },
        ],
        allowedCategories=[
            "groceries",
            "travel",
        ],
    )

    assert "Return ONLY valid JSON" in prompt
    assert '"vendorName": null' in prompt
    assert '"candidateId": string' in prompt
    assert '"accepted": boolean' in prompt
    assert '"cleanedName": string|null' in prompt
    assert "allowedCategories" in prompt
    assert "candidateItems" in prompt
    assert "Do not invent items" in prompt
    assert "rawLine, nameCandidate, and amountCandidate" in prompt
    assert "same candidateId" in prompt
    assert "deterministic amountCandidate" in prompt
    assert "Prefer missing an uncertain item" in prompt
    assert "pufa" in prompt
    assert "materiały widoczne" in prompt
    assert '"documentType": "receipt"' in prompt


def testBuildBenchmarkExtractionPromptVariesByInputMode() -> None:
    imageOnlyPrompt = buildBenchmarkExtractionPrompt(
        inputMode="image-only",
        allowedCategories=[
            "groceries",
        ],
    )
    imageAndTextPrompt = buildBenchmarkExtractionPrompt(
        inputMode="image+text",
        allowedCategories=[
            "groceries",
        ],
        ocrText="Baton 5,99",
        ocrLines=[
            "Baton 5,99",
        ],
    )

    assert '"rawLine": string|null' in imageOnlyPrompt
    assert '"sourceText": string|null' in imageOnlyPrompt
    assert '"confidence": number|null' in imageOnlyPrompt
    assert "OCR text is intentionally not provided" in imageOnlyPrompt
    assert '"ocrText"' not in imageOnlyPrompt

    assert "prefer the image" in imageAndTextPrompt.lower()
    assert '"ocrText": "Baton 5,99"' in imageAndTextPrompt
