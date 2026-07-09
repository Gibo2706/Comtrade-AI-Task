import pytest

from src.llm.openai_compatible_provider import (
    OpenAICompatibleProvider,
    OpenAICompatibleProviderConfigError,
)


def test_openai_compatible_provider_requires_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.setenv("LLM_MODEL", "test-model")

    with pytest.raises(OpenAICompatibleProviderConfigError, match="LLM_API_KEY"):
        OpenAICompatibleProvider()


def test_openai_compatible_provider_requires_model(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_API_KEY", "test-key")
    monkeypatch.delenv("LLM_MODEL", raising=False)

    with pytest.raises(OpenAICompatibleProviderConfigError, match="LLM_MODEL"):
        OpenAICompatibleProvider()


def test_openai_compatible_provider_falls_back_to_max_completion_tokens() -> None:
    client = FakeChatClient()
    provider = OpenAICompatibleProvider(
        api_key="test-key",
        model_name="test-model",
        client=client,
        max_retries=1,
    )

    response = provider.generate(
        messages=[{"role": "user", "content": "Hello"}],
        temperature=0.1,
        max_tokens=25,
    )

    assert response.content == "Grounded answer. [1]"
    assert client.calls == [
        {"token_parameter": "max_tokens", "token_value": 25},
        {"token_parameter": "max_completion_tokens", "token_value": 25},
    ]

    def test_openai_compatible_provider_uses_refusal_when_content_is_missing() -> None:
        client = RefusalOnlyChatClient()
        provider = OpenAICompatibleProvider(
            api_key="test-key",
            model_name="test-model",
            client=client,
            max_retries=1,
        )

        response = provider.generate(
            messages=[{"role": "user", "content": "Hello"}],
            temperature=0.1,
            max_tokens=25,
        )

        assert response.content == "I cannot help with that request."
        assert client.calls == [{"token_parameter": "max_tokens", "token_value": 25}]


class FakeChatClient:
    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []
        self.chat = FakeChat(self)


class FakeChat:
    def __init__(self, client: FakeChatClient) -> None:
        self.completions = FakeCompletions(client)

class RefusalOnlyChatClient:
    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []
        self.chat = FakeChat(self)


class RefusalOnlyCompletions:
    def __init__(self, client: RefusalOnlyChatClient) -> None:
        self._client = client

    def create(self, **request: object) -> dict[str, object]:
        token_parameter = _token_parameter(request)
        self._client.calls.append(
            {
                "token_parameter": token_parameter,
                "token_value": request[token_parameter],
            }
        )
        return {
            "model": request["model"],
            "choices": [
                {
                    "message": {"content": None, "refusal": "I cannot help with that request."},
                    "finish_reason": "stop",
                }
            ],
            "usage": {
                "prompt_tokens": 3,
                "completion_tokens": 2,
                "total_tokens": 5,
            },
        }


class FakeChat:
    def __init__(self, client: FakeChatClient | RefusalOnlyChatClient) -> None:
        self.completions = (
            FakeCompletions(client)
            if isinstance(client, FakeChatClient)
            else RefusalOnlyCompletions(client)
        )


class FakeCompletions:
    def __init__(self, client: FakeChatClient) -> None:
        self._client = client

    def create(self, **request: object) -> dict[str, object]:
        token_parameter = _token_parameter(request)
        self._client.calls.append(
            {
                "token_parameter": token_parameter,
                "token_value": request[token_parameter],
            }
        )
        if token_parameter == "max_tokens":
            raise RuntimeError(
                "Unsupported parameter: 'max_tokens' is not supported with this model. "
                "Use 'max_completion_tokens' instead."
            )
        return {
            "model": request["model"],
            "choices": [
                {
                    "message": {"content": "Grounded answer. [1]"},
                    "finish_reason": "stop",
                }
            ],
            "usage": {
                "prompt_tokens": 5,
                "completion_tokens": 4,
                "total_tokens": 9,
            },
        }


def _token_parameter(request: dict[str, object]) -> str:
    if "max_completion_tokens" in request:
        return "max_completion_tokens"
    if "max_tokens" in request:
        return "max_tokens"
    raise AssertionError("Request did not include a token limit parameter")
