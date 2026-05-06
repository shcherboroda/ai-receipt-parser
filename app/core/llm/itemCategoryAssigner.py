import json

from app.core.llm.baseClient import BaseLlmClient
from app.core.llm.prompts import buildCategoryAssignmentPrompt
from app.core.models.pipelineModels import ParsedItem


class ItemCategoryAssigner:
    def __init__(
        self,
        llmClient: BaseLlmClient,
    ) -> None:
        self.llmClient = llmClient
        self.lastRawResponse: str | None = None

    def assign(
        self,
        items: list[ParsedItem],
        allowedCategories: list[str],
    ) -> list[ParsedItem]:
        if not items:
            return []

        prompt = buildCategoryAssignmentPrompt(
            items=items,
            allowedCategories=allowedCategories,
        )
        rawResponse = self.llmClient.generate(
            prompt,
        )
        self.lastRawResponse = rawResponse

        try:
            parsed = json.loads(
                rawResponse,
            )
        except json.JSONDecodeError:
            return items

        rawItems = parsed.get(
            "items",
        )
        if not isinstance(
            rawItems,
            list,
        ):
            return items

        categoryById: dict[str, str] = {}
        for rawItem in rawItems:
            if not isinstance(
                rawItem,
                dict,
            ):
                continue
            candidateId = rawItem.get(
                "candidateId",
            )
            category = rawItem.get(
                "category",
            )
            if not isinstance(
                candidateId,
                str,
            ) or not isinstance(
                category,
                str,
            ):
                continue
            normalizedCategory = category.strip().lower()
            if normalizedCategory in allowedCategories:
                categoryById[candidateId] = normalizedCategory

        categorizedItems: list[ParsedItem] = []
        for index, item in enumerate(
            items,
            start=1,
        ):
            categorizedItems.append(
                item.model_copy(
                    update={
                        "category": categoryById.get(
                            f"item-{index}",
                            item.category,
                        ),
                    },
                ),
            )

        return categorizedItems
