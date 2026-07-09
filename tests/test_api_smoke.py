from src.api import smoke_test


def test_smoke_test_includes_source_checks(monkeypatch) -> None:
    monkeypatch.setattr(smoke_test, "SmokeClient", FakeSmokeClient)

    results = smoke_test.run_smoke_test(
        base_url="http://api.test",
        skip_llm=True,
        timeout=1,
    )
    labels = [result.label for result in results]

    assert "/sources/{doc_id}/pdf" in labels
    assert "/sources/{doc_id}/pdf HEAD" in labels
    assert "/sources/{doc_id}/metadata" in labels
    assert "/sources unknown 404" in labels
    assert len(results) > 8


def test_source_smoke_checks_pass() -> None:
    client = FakeSmokeClient("http://api.test", 1)

    assert smoke_test._check_source_pdf(client).passed is True
    assert smoke_test._check_source_pdf_head(client).passed is True
    assert smoke_test._check_source_metadata(client).passed is True
    assert smoke_test._check_source_unknown_404(client).passed is True


class FakeSmokeClient:
    def __init__(self, base_url: str, timeout: float) -> None:
        self.base_url = base_url
        self.timeout = timeout

    def get_json(self, path: str):
        if path == "/health":
            return 200, {
                "status": "ok",
                "qdrant": "ok",
                "database": "ok",
                "embedding_provider": "openai",
                "llm_provider": "openai_compatible",
                "collection": "enterprise_knowledge",
                "streaming": "enabled",
            }
        if path == "/stats":
            return 200, {"ask_runs_total": 0}
        if path == "/requests/request-1":
            return 200, {"id": "request-1"}
        if path == "/sources/int_internal_security_escalation_matrix/metadata":
            return 200, {
                "doc_id": "int_internal_security_escalation_matrix",
                "pdf_url": (
                    "http://api.test/sources/"
                    "int_internal_security_escalation_matrix/pdf"
                ),
            }
        raise AssertionError(f"Unexpected GET JSON path: {path}")

    def post_json(self, path: str, payload: dict[str, object]):
        if path == "/requests":
            return 200, {"request_id": "request-1", "status": "submitted"}
        raise AssertionError(f"Unexpected POST JSON path: {path}")

    def request_headers(self, method: str, path: str):
        if path == "/sources/unknown_doc/pdf":
            return 404, {}, b""
        if path != "/sources/int_internal_security_escalation_matrix/pdf":
            raise AssertionError(f"Unexpected header path: {path}")
        headers = {
            "content-type": "application/pdf",
            "content-disposition": "inline; filename=internal_security_escalation_matrix.pdf",
        }
        preview = b"" if method == "HEAD" else b"%PDF-"
        return 200, headers, preview
