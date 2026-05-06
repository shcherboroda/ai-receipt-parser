from app.core.config import Settings
from app.core.config import settings
from app.core.llm.baseClient import BaseLlmClient
from app.core.llm.geminiClient import GeminiClient
from app.core.llm.ollamaClient import OllamaClient


def buildLlmClient(
    providerName: str | None = None,
    appSettings: Settings = settings,
) -> BaseLlmClient:
    requestedProvider = (
        providerName
        or appSettings.llmProvider
    ).strip().lower()

    selectedProvider = requestedProvider
    if selectedProvider == "ollama" and not appSettings.ollamaEnabled:
        selectedProvider = "gemini"
        print(
            "ollama provider requested but disabled via config; forcing gemini",
        )

    print(f"selectedLlmProvider: {selectedProvider}")

    if selectedProvider == "ollama":
        return OllamaClient(
            baseUrl=appSettings.ollamaBaseUrl,
            modelName=appSettings.ollamaModelName,
            timeoutSeconds=appSettings.ollamaTimeoutSeconds,
        )

    if selectedProvider == "gemini":
        if not appSettings.geminiApiKey.strip():
            raise RuntimeError(
                "Gemini API key is not configured.",
            )
        if not appSettings.geminiModelName.strip():
            raise RuntimeError(
                "Gemini model name is not configured.",
            )

        return GeminiClient(
            apiKey=appSettings.geminiApiKey,
            modelName=appSettings.geminiModelName,
            timeoutSeconds=appSettings.ollamaTimeoutSeconds,
        )

    raise RuntimeError(
        f"Unsupported LLM provider: {selectedProvider}",
    )
