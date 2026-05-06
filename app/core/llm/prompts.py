import json

from app.core.llm.categorySemantics import buildRenovationCategoryGuidance


def buildEnrichmentPrompt(
    cleanedText: str,
    deterministicFields: dict[str, str | None],
    candidateItems: list[dict[str, str | None]],
    allowedCategories: list[str],
) -> str:
    payload = {
        "deterministicFields": deterministicFields,
        "candidateItems": candidateItems,
        "allowedCategories": allowedCategories,
        "cleanedText": cleanedText,
    }

    return (
        "Review only precomputed candidate items. "
        "Return ONLY valid JSON with exactly these keys: "
        '{"vendorName": null, "items": [{"candidateId": string, "accepted": boolean, "cleanedName": string|null, "category": string|null}]}. '
        "No markdown. No explanations. No extra keys. "
        "Do not invent items from the full document text. "
        "Use only candidateItems as the item source. "
        "Each candidate item includes candidateId, rawLine, nameCandidate, and amountCandidate. "
        "Review each candidate independently. "
        "For accepted candidates, return the same candidateId, accepted=true, a cleanedName, and category from allowedCategories. "
        "For rejected candidates, return the same candidateId and accepted=false. "
        "Do not return any candidateId that was not provided in the input. "
        "Do not create payment, VAT, PTU, tax, summary, subtotal, total, card, cash, BLIK, terminal, or metadata items. "
        "Prefer missing an uncertain item over returning a false item. "
        "vendorName is out of scope for this task, so return vendorName as null. "
        "If allowedCategories is empty, every item category must be null. "
        f"{buildRenovationCategoryGuidance()}"
        "The final amount will be taken from the deterministic amountCandidate, not from the model. "
        "Input:\n"
        f"{json.dumps(payload, ensure_ascii=False)}"
    )


def buildBenchmarkExtractionPrompt(
    inputMode: str,
    allowedCategories: list[str],
    ocrText: str | None = None,
    ocrLines: list[str] | None = None,
) -> str:
    payload: dict[str, object] = {
        "allowedCategories": allowedCategories,
    }
    if ocrText is not None:
        payload["ocrText"] = ocrText
    if ocrLines is not None:
        payload["ocrLines"] = ocrLines

    sourceInstruction = {
        "text-only": (
            "Use only the provided OCR text and OCR lines as the item source. "
            "No image is provided in this mode. "
        ),
        "image-only": (
            "Use only the original receipt image as the item source. "
            "OCR text is intentionally not provided in this mode. "
        ),
        "image+text": (
            "Use the original receipt image as primary evidence and the provided OCR text and OCR lines as supporting evidence. "
            "If the image and OCR text conflict, prefer the image. "
        ),
    }.get(
        inputMode,
        "",
    )

    return (
        "Extract purchased line items from the receipt. "
        "Return ONLY valid JSON with exactly these keys: "
        '{"vendorName": null, "items": [{"name": string, "amount": string|null, "category": string|null, "rawLine": string|null, "sourceText": string|null, "confidence": number|null}]}. '
        "No markdown. No explanations. No extra keys. "
        f"{sourceInstruction}"
        "Return only actual purchased items. "
        "Do not return payment, VAT, PTU, tax, summary, subtotal, total, discount, change, card, cash, BLIK, terminal, loyalty, or metadata lines. "
        "Use the clearest item amount you can see for each item. "
        "If allowedCategories is empty, every item category must be null. "
        "Set rawLine to the original OCR line when OCR text is available and a matching line exists; otherwise use null. "
        "Set sourceText to the exact text span you relied on when possible. "
        "Set confidence to a number between 0 and 1 when you can estimate confidence; otherwise use null. "
        "vendorName is out of scope for this task, so return vendorName as null. "
        "Input:\n"
        f"{json.dumps(payload, ensure_ascii=False)}"
    )


def buildCategoryAssignmentPrompt(
    items: list[object],
    allowedCategories: list[str],
) -> str:
    payload = {
        "allowedCategories": allowedCategories,
        "items": [
            {
                "candidateId": f"item-{index}",
                "name": getattr(
                    item,
                    "name",
                    None,
                ),
                "rawLine": getattr(
                    item,
                    "rawLine",
                    None,
                ),
                "sourceText": getattr(
                    item,
                    "sourceText",
                    None,
                ),
            }
            for index, item in enumerate(
                items,
                start=1,
            )
        ],
    }

    return (
        "Assign exactly one category to each provided line item. "
        "Return ONLY valid JSON with exactly these keys: "
        '{"items": [{"candidateId": string, "category": string|null}]}. '
        "No markdown. No explanations. No extra keys. "
        "Use only allowedCategories. "
        "Prefer 'inne' when uncertain. "
        "Do not alter item names or amounts. "
        "Input:\n"
        f"{json.dumps(payload, ensure_ascii=False)}"
    )
