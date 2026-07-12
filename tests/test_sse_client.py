import requests

from app import sse_client
from app.sse_client import parse_sse_lines, stream_ask


def test_parse_sse_lines_handles_multiline_data() -> None:
    events = list(
        parse_sse_lines(
            [
                "event: answer_delta",
                'data: {"text":"Follow',
                'data: these steps"}',
                "",
            ]
        )
    )

    assert events == [
        {
            "event": "answer_delta",
            "data": {"raw": '{"text":"Follow\nthese steps"}'},
        }
    ]


def test_parse_sse_lines_handles_json_events() -> None:
    events = list(
        parse_sse_lines(
            [
                "event: status",
                'data: {"stage":"received","message":"Question received"}',
                "",
                "event: done",
                'data: {"ask_run_id":"abc","status":"success"}',
                "",
            ]
        )
    )

    assert events[0]["event"] == "status"
    assert events[0]["data"]["stage"] == "received"
    assert events[1]["event"] == "done"
    assert events[1]["data"]["ask_run_id"] == "abc"


def test_parse_sse_lines_handles_final_sources_event() -> None:
    events = list(
        parse_sse_lines(
            [
                "event: final_sources",
                'data: {"citations":[{"citation_id":1}],"used_citation_ids":[1]}',
                "",
            ]
        )
    )

    assert events == [
        {
            "event": "final_sources",
            "data": {"citations": [{"citation_id": 1}], "used_citation_ids": [1]},
        }
    ]


def test_stream_ask_uses_streaming_post(monkeypatch) -> None:
    calls = []
    response = FakeResponse()

    def fake_post(url, **kwargs):
        calls.append({"url": url, **kwargs})
        return response

    monkeypatch.setattr("app.sse_client.requests.post", fake_post)

    events = list(stream_ask("http://api.test/", {"question": "Hello"}))

    assert events[-1]["event"] == "done"
    assert calls[0]["url"] == "http://api.test/ask/stream"
    assert calls[0]["stream"] is True
    assert calls[0]["timeout"] == sse_client.DEFAULT_TIMEOUT
    assert response.iter_lines_calls == [
        {"chunk_size": sse_client.SSE_CHUNK_SIZE, "decode_unicode": True}
    ]


def test_sse_timeout_is_aligned_with_response_deadline() -> None:
    connect_timeout, read_timeout = sse_client.DEFAULT_TIMEOUT

    assert connect_timeout <= 3
    assert 10 <= read_timeout <= 12
    assert sse_client.SSE_CHUNK_SIZE == 1


def test_stream_ask_yields_error_on_connection_failure(monkeypatch) -> None:
    def fake_post(url, **kwargs):
        raise requests.ConnectionError("no route")

    monkeypatch.setattr("app.sse_client.requests.post", fake_post)

    events = list(stream_ask("http://api.test", {"question": "Hello"}))

    assert events == [
        {
            "event": "error",
            "data": {"message": "Could not connect to API: no route"},
        }
    ]


class FakeResponse:
    def __init__(self):
        self.iter_lines_calls = []

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        return False

    def raise_for_status(self) -> None:
        return None

    def iter_lines(self, chunk_size: int = 512, decode_unicode: bool = False):
        self.iter_lines_calls.append(
            {"chunk_size": chunk_size, "decode_unicode": decode_unicode}
        )
        return iter(
            [
                "event: answer_delta",
                'data: {"text":"Follow"}',
                "",
                "event: done",
                'data: {"ask_run_id":"abc","status":"success"}',
                "",
            ]
        )
