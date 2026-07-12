from app import api_client


def test_get_health_wraps_successful_response(monkeypatch) -> None:
    def fake_request(method, url, json=None, timeout=None):
        assert method == "GET"
        assert url == "http://api.test/health"
        assert timeout == api_client.DEFAULT_TIMEOUT
        return FakeResponse(ok=True, status_code=200, data={"status": "ok"})

    monkeypatch.setattr("app.api_client.requests.request", fake_request)

    result = api_client.get_health("http://api.test/")

    assert result.ok is True
    assert result.data == {"status": "ok"}
    assert result.status_code == 200


def test_submit_feedback_wraps_api_error(monkeypatch) -> None:
    def fake_request(method, url, json=None, timeout=None):
        assert method == "POST"
        assert url == "http://api.test/feedback"
        assert json["rating"] == "down"
        return FakeResponse(
            ok=False,
            status_code=404,
            data={"detail": "ask_run_id was not found"},
        )

    monkeypatch.setattr("app.api_client.requests.request", fake_request)

    result = api_client.submit_feedback(
        "http://api.test",
        ask_run_id="missing",
        rating="down",
        comment="Not useful",
    )

    assert result.ok is False
    assert result.error == "HTTP 404: ask_run_id was not found"


def test_conversation_api_helpers_use_expected_paths(monkeypatch) -> None:
    calls = []

    def fake_request(method, url, json=None, timeout=None):
        calls.append((method, url, json, timeout))
        if method == "GET" and url.endswith("/messages"):
            data = {"conversation_id": "conversation/1", "messages": []}
        elif method == "DELETE":
            data = {"conversation_id": "conversation/1", "deleted": True}
        else:
            data = {"conversations": []}
        return FakeResponse(ok=True, status_code=200, data=data)

    monkeypatch.setattr("app.api_client.requests.request", fake_request)

    listed = api_client.list_conversations("http://api.test/", limit=25, offset=5)
    messages = api_client.get_conversation_messages(
        "http://api.test",
        "conversation/1",
    )
    deleted = api_client.delete_conversation("http://api.test", "conversation/1")

    assert listed.ok is True
    assert messages.data["messages"] == []
    assert deleted.data["deleted"] is True
    assert calls == [
        (
            "GET",
            "http://api.test/conversations?limit=25&offset=5",
            None,
            api_client.DEFAULT_TIMEOUT,
        ),
        (
            "GET",
            "http://api.test/conversations/conversation%2F1/messages",
            None,
            api_client.DEFAULT_TIMEOUT,
        ),
        (
            "DELETE",
            "http://api.test/conversations/conversation%2F1",
            None,
            api_client.DEFAULT_TIMEOUT,
        ),
    ]


def test_control_plane_timeout_is_short() -> None:
    connect_timeout, read_timeout = api_client.DEFAULT_TIMEOUT

    assert connect_timeout <= 2
    assert read_timeout <= 3


class FakeResponse:
    def __init__(self, ok: bool, status_code: int, data: dict[str, object]) -> None:
        self.ok = ok
        self.status_code = status_code
        self._data = data
        self.text = ""

    def json(self):
        return self._data
