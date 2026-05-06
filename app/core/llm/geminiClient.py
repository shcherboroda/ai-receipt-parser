import json
import mimetypes
from base64 import b64encode
from pathlib import Path

import httpx

from app.core.llm.baseClient import BaseLlmClient


class GeminiClient(
    BaseLlmClient,
):
    def __init__(
        self,
        apiKey: str,
        modelName: str,
        timeoutSeconds: int,
    ) -> None:
        self.apiKey = apiKey
        self.modelName = modelName
        self.timeoutSeconds = timeoutSeconds
        self.lastPreflightUsage: dict[str, int] | None = None
        self.lastUsageMetadata: dict[str, int] | None = None

    def generate(
        self,
        prompt: str,
    ) -> str:
        return self._generate(
            prompt=prompt,
            inlineDataParts=None,
        )

    def generateFromImage(
        self,
        prompt: str,
        filePath: str,
    ) -> str:
        resolvedPath = Path(
            filePath,
        )
        mimeType, _ = mimetypes.guess_type(
            resolvedPath.name,
        )
        if mimeType is None or not mimeType.startswith(
            "image/",
        ):
            raise RuntimeError(
                "Gemini image mode requires an image file.",
            )

        encodedImage = b64encode(
            resolvedPath.read_bytes(),
        ).decode(
            "ascii",
        )

        return self._generate(
            prompt=prompt,
            inlineDataParts=[
                {
                    "inline_data": {
                        "mime_type": mimeType,
                        "data": encodedImage,
                    },
                },
            ],
        )

    def _generate(
        self,
        prompt: str,
        inlineDataParts: list[dict[str, object]] | None,
    ) -> str:
        self.lastPreflightUsage = None
        self.lastUsageMetadata = None
        payload = self._buildGenerateContentPayload(
            prompt=prompt,
            inlineDataParts=inlineDataParts,
        )
        self.lastPreflightUsage = self._countTokens(
            payload,
        )

        try:
            response = self._postJson(
                endpoint=self._buildGenerateContentEndpoint(),
                payload=payload,
            )
            response.raise_for_status()
        except httpx.TimeoutException as err:
            raise RuntimeError(
                "Gemini request timed out.",
            ) from err
        except httpx.HTTPStatusError as err:
            response = err.response
            responseText = response.text.strip()
            raise RuntimeError(
                f"Gemini request failed with status {response.status_code}: {responseText}",
            ) from err
        except httpx.HTTPError as err:
            raise RuntimeError(
                f"Gemini request failed: {err}",
            ) from err

        try:
            parsed = response.json()
        except json.JSONDecodeError as err:
            raise RuntimeError(
                "Gemini response is not valid JSON.",
            ) from err

        self.lastUsageMetadata = self._extractUsageMetadata(
            parsed,
        )

        candidates = parsed.get(
            "candidates",
        )
        if not isinstance(
            candidates,
            list,
        ) or not candidates:
            raise RuntimeError(
                "Gemini response is missing candidates.",
            )

        firstCandidate = candidates[0]
        if not isinstance(
            firstCandidate,
            dict,
        ):
            raise RuntimeError(
                "Gemini response candidate is invalid.",
            )

        content = firstCandidate.get(
            "content",
        )
        if not isinstance(
            content,
            dict,
        ):
            raise RuntimeError(
                "Gemini response is missing content.",
            )

        parts = content.get(
            "parts",
        )
        if not isinstance(
            parts,
            list,
        ):
            raise RuntimeError(
                "Gemini response is missing parts.",
            )

        textParts: list[str] = []
        for part in parts:
            if not isinstance(
                part,
                dict,
            ):
                continue

            text = part.get(
                "text",
            )
            if isinstance(
                text,
                str,
            ):
                textParts.append(
                    text,
                )

        if not textParts:
            raise RuntimeError(
                "Gemini response is missing text parts.",
            )

        return "".join(
            textParts,
        )

    def _buildGenerateContentEndpoint(
        self,
    ) -> str:
        return (
            "https://generativelanguage.googleapis.com/v1beta/"
            f"models/{self.modelName}:generateContent"
        )

    def _buildCountTokensEndpoint(
        self,
    ) -> str:
        return (
            "https://generativelanguage.googleapis.com/v1beta/"
            f"models/{self.modelName}:countTokens"
        )

    def _buildGenerateContentPayload(
        self,
        prompt: str,
        inlineDataParts: list[dict[str, object]] | None,
    ) -> dict[str, object]:
        parts: list[dict[str, object]] = [
            {
                "text": prompt,
            },
        ]
        if inlineDataParts is not None:
            parts.extend(
                inlineDataParts,
            )

        return {
            "contents": [
                {
                    "parts": parts,
                },
            ],
            "generationConfig": {
                "temperature": 0,
            },
        }

    def _postJson(
        self,
        endpoint: str,
        payload: dict[str, object],
    ) -> httpx.Response:
        return httpx.post(
            endpoint,
            headers={
                "Content-Type": "application/json",
                "x-goog-api-key": self.apiKey,
            },
            json=payload,
            timeout=self.timeoutSeconds,
        )

    def _countTokens(
        self,
        generateContentPayload: dict[str, object],
    ) -> dict[str, int] | None:
        try:
            response = self._postJson(
                endpoint=self._buildCountTokensEndpoint(),
                payload={
                    "generateContentRequest": generateContentPayload,
                },
            )
            response.raise_for_status()
            parsed = response.json()
        except (
            httpx.HTTPError,
            json.JSONDecodeError,
            ValueError,
        ):
            return None

        totalTokens = parsed.get(
            "totalTokens",
        )
        if not isinstance(
            totalTokens,
            int,
        ):
            return None

        return {
            "inputTokensPreflight": totalTokens,
        }

    def _extractUsageMetadata(
        self,
        parsedResponse: dict[str, object],
    ) -> dict[str, int] | None:
        usageMetadata = parsedResponse.get(
            "usageMetadata",
        )
        if not isinstance(
            usageMetadata,
            dict,
        ):
            return None

        promptTokenCount = usageMetadata.get(
            "promptTokenCount",
        )
        candidatesTokenCount = usageMetadata.get(
            "candidatesTokenCount",
        )
        totalTokenCount = usageMetadata.get(
            "totalTokenCount",
        )
        thoughtsTokenCount = usageMetadata.get(
            "thoughtsTokenCount",
        )
        cachedContentTokenCount = usageMetadata.get(
            "cachedContentTokenCount",
        )
        if not any(
            isinstance(
                value,
                int,
            )
            for value in [
                promptTokenCount,
                candidatesTokenCount,
                totalTokenCount,
                thoughtsTokenCount,
                cachedContentTokenCount,
            ]
        ):
            return None

        extractedUsage = {
            "inputTokensActual": (
                promptTokenCount
                if isinstance(
                    promptTokenCount,
                    int,
                )
                else 0
            ),
            "outputTokensActual": (
                candidatesTokenCount
                if isinstance(
                    candidatesTokenCount,
                    int,
                )
                else 0
            ),
            "totalTokensActual": (
                totalTokenCount
                if isinstance(
                    totalTokenCount,
                    int,
                )
                else (
                    (
                        promptTokenCount
                        if isinstance(
                            promptTokenCount,
                            int,
                        )
                        else 0
                    )
                    +
                    (
                        candidatesTokenCount
                        if isinstance(
                            candidatesTokenCount,
                            int,
                        )
                        else 0
                    )
                )
            ),
        }

        if isinstance(
            thoughtsTokenCount,
            int,
        ):
            extractedUsage["thoughtsTokensActual"] = thoughtsTokenCount
        if isinstance(
            cachedContentTokenCount,
            int,
        ):
            extractedUsage["cachedContentTokensActual"] = cachedContentTokenCount

        return extractedUsage
