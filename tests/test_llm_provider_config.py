import time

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


def test_provider_applies_deadline_and_fast_gpt5_controls() -> None:
    client = OptionsRecordingChatClient()
    provider = OpenAICompatibleProvider(
        api_key="test-key",
        model_name="gpt-5-mini",
        client=client,
        max_retries=1,
        request_timeout_seconds=4.0,
    )

    provider.generate(
        messages=[{"role": "user", "content": "Hello"}],
        max_tokens=25,
    )

    assert 0 < client.timeouts[0] <= 4.0
    assert client.requests[0]["reasoning_effort"] == "minimal"
    assert client.requests[0]["verbosity"] == "low"
    assert "temperature" not in client.requests[0]


def test_provider_does_not_retry_permanent_error() -> None:
    client = PermanentFailureChatClient()
    provider = OpenAICompatibleProvider(
        api_key="test-key",
        model_name="test-model",
        client=client,
        max_retries=3,
        backoff_seconds=0,
    )

    with pytest.raises(Exception, match=r"after 1 attempt\(s\)"):
        provider.generate(
            messages=[{"role": "user", "content": "Hello"}],
            max_tokens=25,
        )

    assert client.calls == 1


def test_provider_enforces_application_deadline() -> None:
    client = SlowChatClient()
    provider = OpenAICompatibleProvider(
        api_key="test-key",
        model_name="test-model",
        client=client,
        max_retries=1,
        request_timeout_seconds=0.001,
    )

    with pytest.raises(Exception, match="application deadline"):
        provider.generate(
            messages=[{"role": "user", "content": "Hello"}],
            max_tokens=25,
        )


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


class OptionsRecordingChatClient:
    def __init__(self) -> None:
        self.timeouts: list[float] = []
        self.requests: list[dict[str, object]] = []
        self.chat = OptionsRecordingChat(self)

    def with_options(self, *, timeout: float):
        self.timeouts.append(timeout)
        return self


class OptionsRecordingChat:
    def __init__(self, client: OptionsRecordingChatClient) -> None:
        self.completions = OptionsRecordingCompletions(client)


class OptionsRecordingCompletions:
    def __init__(self, client: OptionsRecordingChatClient) -> None:
        self._client = client

    def create(self, **request: object) -> dict[str, object]:
        self._client.requests.append(dict(request))
        return _successful_response(request)


class PermanentFailure(RuntimeError):
    status_code = 400


class PermanentFailureChatClient:
    def __init__(self) -> None:
        self.calls = 0
        self.chat = PermanentFailureChat(self)


class PermanentFailureChat:
    def __init__(self, client: PermanentFailureChatClient) -> None:
        self.completions = PermanentFailureCompletions(client)


class PermanentFailureCompletions:
    def __init__(self, client: PermanentFailureChatClient) -> None:
        self._client = client

    def create(self, **request: object) -> dict[str, object]:
        self._client.calls += 1
        raise PermanentFailure("invalid request")


class SlowChatClient:
    def __init__(self) -> None:
        self.chat = SlowChat()


class SlowChat:
    def __init__(self) -> None:
        self.completions = SlowCompletions()


class SlowCompletions:
    def create(self, **request: object) -> dict[str, object]:
        time.sleep(0.003)
        return _successful_response(request)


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


def _successful_response(request: dict[str, object]) -> dict[str, object]:
    return {
        "model": request["model"],
        "choices": [
            {
                "message": {"content": "Grounded answer. [1]"},
                "finish_reason": "stop",
            }
        ],
        "usage": {"prompt_tokens": 5, "completion_tokens": 4, "total_tokens": 9},
    }
