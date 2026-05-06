from pydantic import Field
from pydantic_settings import BaseSettings
from pydantic_settings import SettingsConfigDict


class Settings(
    BaseSettings,
):
    appName: str = "ai-receipt-parser"
    appVersion: str = "0.1.0"
    environment: str = "development"
    logLevel: str = "INFO"
    llmEnabled: bool = True
    llmProvider: str = Field(
        default="gemini",
        validation_alias="LLM_PROVIDER",
    )
    ollamaEnabled: bool = Field(
        default=False,
        validation_alias="OLLAMA_ENABLED",
    )
    ollamaBaseUrl: str = Field(
        default="http://127.0.0.1:11434",
        validation_alias="OLLAMA_BASE_URL",
    )
    ollamaModelName: str = Field(
        default="qwen2.5:7b-instruct",
        validation_alias="OLLAMA_MODEL_NAME",
    )
    ollamaTimeoutSeconds: int = Field(
        default=120,
        validation_alias="OLLAMA_TIMEOUT_SECONDS",
    )
    geminiApiKey: str = Field(
        default="",
        validation_alias="GEMINI_API_KEY",
    )
    geminiModelName: str = Field(
        default="gemini-2.5-flash-lite",
        validation_alias="GEMINI_MODEL_NAME",
    )

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
