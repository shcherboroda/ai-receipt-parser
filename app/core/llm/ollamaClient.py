import json
import socket
from urllib import error
from urllib import request

from app.core.llm.baseClient import BaseLlmClient


class OllamaClient(
    BaseLlmClient,
):
    def __init__(
        self,
        baseUrl: str,
        modelName: str,
        timeoutSeconds: int,
    ) -> None:
        self.baseUrl = baseUrl.rstrip(
            "/",
        )
        self.modelName = modelName
        self.timeoutSeconds = timeoutSeconds

    def generate(
        self,
        prompt: str,
    ) -> str:
        endpoint = f"{self.baseUrl}/api/generate"
        payload = {
            "model": self.modelName,
            "prompt": prompt,
            "stream": False,
            "options": {
                "temperature": 0,
            },
        }
        body = json.dumps(
            payload,
        ).encode(
            "utf-8",
        )
        req = request.Request(
            endpoint,
            data=body,
            headers={
                "Content-Type": "application/json",
            },
            method="POST",
        )

        try:
            with request.urlopen(
                req,
                timeout=self.timeoutSeconds,
            ) as response:
                rawBody = response.read().decode(
                    "utf-8",
                )
        except TimeoutError as err:
            raise RuntimeError(
                "Ollama request timed out.",
            ) from err
        except socket.timeout as err:
            raise RuntimeError(
                "Ollama request timed out.",
            ) from err
        except (
            error.HTTPError,
            error.URLError,
            ConnectionError,
            OSError,
        ) as err:
            raise RuntimeError(
                f"Ollama request failed: {err}",
            ) from err

        try:
            parsed = json.loads(
                rawBody,
            )
        except json.JSONDecodeError as err:
            raise RuntimeError(
                "Ollama response is not valid JSON.",
            ) from err

        textResponse = parsed.get(
            "response",
        )
        if not isinstance(
            textResponse,
            str,
        ):
            raise RuntimeError(
                "Ollama response is missing string field 'response'.",
            )

        return textResponse
