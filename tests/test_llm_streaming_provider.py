import pytest

import src.llm.openai_compatible_provider as provider_module
from src.llm.openai_compatible_provider import (
    OpenAICompatibleProvider,
    OpenAICompatibleProviderError,
)


def test_openai_compatible_provider_stream_complete_yields_multiple_deltas() -> None:
    client = StreamingChatClient()
    provider = OpenAICompatibleProvider(
        api_key="test-key",
        model_name="gpt-5-mini",
        client=client,
        max_retries=1,
        stream_include_usage=True,
    )

    deltas = list(
        provider.stream_complete(
            messages=[{"role": "user", "content": "Hello"}],
            temperature=0.1,
            max_tokens=25,
        )
    )

    assert [delta.text for delta in deltas[:3]] == ["Follow", " these", " steps"]
    assert deltas[-1].usage == {
        "prompt_tokens": 5,
        "completion_tokens": 3,
        "total_tokens": 8,
    }
    assert client.calls[0]["stream"] is True
    assert "max_completion_tokens" in client.calls[0]
    assert "temperature" not in client.calls[0]


def test_openai_compatible_provider_stream_retries_without_stream_options() -> None:
    client = StreamOptionsRejectingClient()
    provider = OpenAICompatibleProvider(
        api_key="test-key",
        model_name="test-model",
        client=client,
        max_retries=1,
        stream_include_usage=True,
    )

    deltas = list(
        provider.stream_complete(
            messages=[{"role": "user", "content": "Hello"}],
            temperature=0.1,
            max_tokens=25,
        )
    )

    assert [delta.text for delta in deltas] == ["Follow"]
    assert client.calls[0]["stream_options"] == {"include_usage": True}
    assert "stream_options" not in client.calls[1]


def test_stream_failure_after_first_token_is_not_retried() -> None:
    client = MidStreamFailingClient()
    provider = OpenAICompatibleProvider(
        api_key="test-key",
        model_name="test-model",
        client=client,
        max_retries=3,
        backoff_seconds=0,
        stream_include_usage=False,
    )
    stream = provider.stream_complete(
        messages=[{"role": "user", "content": "Hello"}],
        max_tokens=25,
    )

    assert next(stream).text == "partial"
    with pytest.raises(OpenAICompatibleProviderError, match="not retried"):
        list(stream)
    assert len(client.calls) == 1


def test_active_stream_can_finish_after_initial_output_deadline(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = {"now": 0.0}
    monkeypatch.setattr(provider_module.time, "monotonic", lambda: clock["now"])
    client = DeadlineCrossingClient(clock)
    provider = OpenAICompatibleProvider(
        api_key="test-key",
        model_name="test-model",
        client=client,
        max_retries=1,
        request_timeout_seconds=1.0,
        stream_include_usage=False,
    )

    deltas = list(
        provider.stream_complete(
            messages=[{"role": "user", "content": "Hello"}],
            max_tokens=25,
        )
    )

    assert [delta.text for delta in deltas] == ["first", " second"]
    assert clock["now"] == 2.0


def test_stream_still_enforces_deadline_before_initial_output(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = {"now": 0.0}
    monkeypatch.setattr(provider_module.time, "monotonic", lambda: clock["now"])
    client = LateInitialOutputClient(clock)
    provider = OpenAICompatibleProvider(
        api_key="test-key",
        model_name="test-model",
        client=client,
        max_retries=1,
        request_timeout_seconds=1.0,
        stream_include_usage=False,
    )

    with pytest.raises(OpenAICompatibleProviderError, match="application deadline"):
        list(
            provider.stream_complete(
                messages=[{"role": "user", "content": "Hello"}],
                max_tokens=25,
            )
        )


class StreamingChatClient:
    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []
        self.chat = StreamingChat(self)


class StreamOptionsRejectingClient(StreamingChatClient):
    pass


class MidStreamFailingClient(StreamingChatClient):
    pass


class DeadlineCrossingClient(StreamingChatClient):
    def __init__(self, clock: dict[str, float]) -> None:
        self.clock = clock
        super().__init__()


class LateInitialOutputClient(StreamingChatClient):
    def __init__(self, clock: dict[str, float]) -> None:
        self.clock = clock
        super().__init__()


class StreamingChat:
    def __init__(self, client: StreamingChatClient) -> None:
        self.completions = StreamingCompletions(client)


class StreamingCompletions:
    def __init__(self, client: StreamingChatClient) -> None:
        self._client = client

    def create(self, **request: object) -> list[dict[str, object]]:
        self._client.calls.append(dict(request))
        if isinstance(self._client, StreamOptionsRejectingClient) and "stream_options" in request:
            raise RuntimeError("Unsupported parameter: 'stream_options'")
        if isinstance(self._client, StreamOptionsRejectingClient):
            return [_chunk("Follow", finish_reason="stop")]
        if isinstance(self._client, MidStreamFailingClient):
            return _failing_stream()  # type: ignore[return-value]
        if isinstance(self._client, DeadlineCrossingClient):
            return _deadline_crossing_stream(self._client.clock)  # type: ignore[return-value]
        if isinstance(self._client, LateInitialOutputClient):
            return _late_initial_output_stream(self._client.clock)  # type: ignore[return-value]
        return [
            _chunk("Follow"),
            _chunk(" these"),
            _chunk(" steps", finish_reason="stop"),
            {
                "id": "chatcmpl-test",
                "model": request["model"],
                "choices": [],
                "usage": {
                    "prompt_tokens": 5,
                    "completion_tokens": 3,
                    "total_tokens": 8,
                },
            },
        ]


def _chunk(text: str, finish_reason: str | None = None) -> dict[str, object]:
    return {
        "id": "chatcmpl-test",
        "model": "fake-stream-model",
        "choices": [
            {
                "delta": {"content": text},
                "finish_reason": finish_reason,
            }
        ],
    }


def _failing_stream():
    yield _chunk("partial")
    raise RuntimeError("connection interrupted")


def _deadline_crossing_stream(clock: dict[str, float]):
    yield _chunk("first")
    clock["now"] = 2.0
    yield _chunk(" second", finish_reason="stop")


def _late_initial_output_stream(clock: dict[str, float]):
    clock["now"] = 2.0
    yield _chunk("late", finish_reason="stop")
