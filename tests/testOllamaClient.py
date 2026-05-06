import socket
from urllib import error

import pytest

from app.core.llm.ollamaClient import OllamaClient


def testGenerateWrapsTimeoutError(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fakeUrlopen(
        req: object,
        timeout: int,
    ) -> object:
        assert req is not None
        assert timeout == 60
        raise TimeoutError(
            "timed out",
        )

    monkeypatch.setattr(
        "app.core.llm.ollamaClient.request.urlopen",
        fakeUrlopen,
    )

    client = OllamaClient(
        baseUrl="http://127.0.0.1:11434",
        modelName="qwen2.5:7b-instruct",
        timeoutSeconds=60,
    )

    with pytest.raises(
        RuntimeError,
        match="Ollama request timed out.",
    ):
        client.generate(
            "hello",
        )


def testGenerateWrapsSocketTimeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fakeUrlopen(
        req: object,
        timeout: int,
    ) -> object:
        assert req is not None
        assert timeout == 60
        raise socket.timeout(
            "timed out",
        )

    monkeypatch.setattr(
        "app.core.llm.ollamaClient.request.urlopen",
        fakeUrlopen,
    )

    client = OllamaClient(
        baseUrl="http://127.0.0.1:11434",
        modelName="qwen2.5:7b-instruct",
        timeoutSeconds=60,
    )

    with pytest.raises(
        RuntimeError,
        match="Ollama request timed out.",
    ):
        client.generate(
            "hello",
        )


def testGenerateWrapsNetworkError(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fakeUrlopen(
        req: object,
        timeout: int,
    ) -> object:
        assert req is not None
        assert timeout == 60
        raise error.URLError(
            "connection refused",
        )

    monkeypatch.setattr(
        "app.core.llm.ollamaClient.request.urlopen",
        fakeUrlopen,
    )

    client = OllamaClient(
        baseUrl="http://127.0.0.1:11434",
        modelName="qwen2.5:7b-instruct",
        timeoutSeconds=60,
    )

    with pytest.raises(
        RuntimeError,
        match="Ollama request failed: .*connection refused",
    ):
        client.generate(
            "hello",
        )
