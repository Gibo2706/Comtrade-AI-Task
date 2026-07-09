from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import dataclass
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin
from urllib.request import Request, urlopen


@dataclass(frozen=True)
class CheckResult:
    label: str
    passed: bool
    skipped: bool = False
    detail: str | None = None


def main() -> None:
    parser = argparse.ArgumentParser(description="Run a smoke test against the FastAPI backend.")
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument("--skip-llm", action="store_true")
    parser.add_argument("--timeout", type=float, default=60.0)
    args = parser.parse_args()

    results = run_smoke_test(
        base_url=args.base_url,
        skip_llm=args.skip_llm,
        timeout=args.timeout,
    )
    for result in results:
        status = "SKIP" if result.skipped else "PASS" if result.passed else "FAIL"
        line = f"[{status}] {result.label}"
        if result.detail:
            line = f"{line} - {result.detail}"
        print(line)

    passed = sum(1 for result in results if result.passed)
    failed = sum(1 for result in results if not result.passed and not result.skipped)
    skipped = sum(1 for result in results if result.skipped)
    summary = f"Summary: {passed} passed, {failed} failed"
    if skipped:
        summary = f"{summary}, {skipped} skipped"
    print(summary)
    raise SystemExit(0 if failed == 0 else 1)


def run_smoke_test(base_url: str, skip_llm: bool, timeout: float) -> list[CheckResult]:
    client = SmokeClient(base_url=base_url, timeout=timeout)
    results: list[CheckResult] = []

    health = _check_health(client)
    results.append(health)

    ask_run_id: str | None = None
    if skip_llm:
        results.extend(
            [
                CheckResult("/ask phishing", passed=False, skipped=True, detail="--skip-llm"),
                CheckResult("/ask no-answer", passed=False, skipped=True, detail="--skip-llm"),
                CheckResult("/feedback", passed=False, skipped=True, detail="requires ask_run_id"),
                CheckResult(
                    "/ask/stream true streaming",
                    passed=False,
                    skipped=True,
                    detail="--skip-llm",
                ),
            ]
        )
    else:
        ask_result = _check_ask_phishing(client)
        results.append(ask_result.result)
        ask_run_id = ask_result.ask_run_id
        results.append(_check_ask_no_answer(client))

    request_result = _check_business_request(client)
    results.append(request_result.result)
    if request_result.request_id:
        results.append(_check_business_request_detail(client, request_result.request_id))
    else:
        results.append(CheckResult("/requests/{request_id}", passed=False, detail="no request_id"))

    if not skip_llm:
        results.append(_check_feedback(client, ask_run_id))

    results.append(_check_stats(client))
    results.extend(
        [
            _check_source_pdf(client),
            _check_source_pdf_head(client),
            _check_source_metadata(client),
            _check_source_unknown_404(client),
        ]
    )

    if not skip_llm:
        results.append(_check_streaming(client))

    return results


@dataclass(frozen=True)
class AskCheck:
    result: CheckResult
    ask_run_id: str | None = None


@dataclass(frozen=True)
class RequestCheck:
    result: CheckResult
    request_id: str | None = None


class SmokeClient:
    def __init__(self, base_url: str, timeout: float) -> None:
        self.base_url = base_url.rstrip("/") + "/"
        self.timeout = timeout

    def get_json(self, path: str) -> tuple[int, dict[str, Any]]:
        return self.request_json("GET", path)

    def post_json(self, path: str, payload: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        return self.request_json("POST", path, payload)

    def request_headers(self, method: str, path: str) -> tuple[int, dict[str, str], bytes]:
        request = Request(
            urljoin(self.base_url, path.lstrip("/")),
            method=method,
        )
        try:
            with urlopen(request, timeout=self.timeout) as response:
                preview = b"" if method == "HEAD" else response.read(16)
                return response.status, dict(response.headers), preview
        except HTTPError as exc:
            return exc.code, dict(exc.headers), exc.read(16)
        except URLError as exc:
            raise RuntimeError(f"Could not connect to API: {exc}") from exc

    def request_json(
        self,
        method: str,
        path: str,
        payload: dict[str, Any] | None = None,
    ) -> tuple[int, dict[str, Any]]:
        body = None if payload is None else json.dumps(payload).encode("utf-8")
        request = Request(
            urljoin(self.base_url, path.lstrip("/")),
            data=body,
            method=method,
            headers={"Content-Type": "application/json"},
        )
        try:
            with urlopen(request, timeout=self.timeout) as response:
                return response.status, _json_loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            return exc.code, _json_loads(exc.read().decode("utf-8"))
        except URLError as exc:
            raise RuntimeError(f"Could not connect to API: {exc}") from exc

    def stream_events(self, path: str, payload: dict[str, Any]) -> list[str]:
        request = Request(
            urljoin(self.base_url, path.lstrip("/")),
            data=json.dumps(payload).encode("utf-8"),
            method="POST",
            headers={"Content-Type": "application/json", "Accept": "text/event-stream"},
        )
        events: list[str] = []
        with urlopen(request, timeout=self.timeout) as response:
            started = time.monotonic()
            while True:
                if time.monotonic() - started > self.timeout:
                    raise TimeoutError("stream timed out")
                raw_line = response.readline()
                if not raw_line:
                    break
                line = raw_line.decode("utf-8").strip()
                if not line.startswith("event:"):
                    continue
                event_name = line.split(":", 1)[1].strip()
                events.append(event_name)
                if event_name in {"done", "error"}:
                    break
        return events


def _check_health(client: SmokeClient) -> CheckResult:
    try:
        status, body = client.get_json("/health")
    except Exception as exc:
        return CheckResult("/health", passed=False, detail=str(exc))
    required_keys = {
        "status",
        "qdrant",
        "database",
        "embedding_provider",
        "llm_provider",
        "collection",
        "streaming",
    }
    missing = sorted(required_keys - set(body))
    passed = status == 200 and not missing
    return CheckResult(
        "/health",
        passed=passed,
        detail=None if passed else f"status={status}, missing={missing}",
    )


def _check_ask_phishing(client: SmokeClient) -> AskCheck:
    try:
        status, body = client.post_json(
            "/ask",
            {
                "question": "What should I do if I clicked a phishing link?",
                "include_debug": False,
            },
        )
    except Exception as exc:
        return AskCheck(CheckResult("/ask phishing", passed=False, detail=str(exc)))
    ask_run_id = body.get("ask_run_id")
    passed = status == 200 and isinstance(ask_run_id, str) and bool(body.get("answer"))
    return AskCheck(
        CheckResult(
            "/ask phishing",
            passed=passed,
            detail=None if passed else f"status={status}, body={_short_body(body)}",
        ),
        ask_run_id=ask_run_id if isinstance(ask_run_id, str) else None,
    )


def _check_ask_no_answer(client: SmokeClient) -> CheckResult:
    try:
        status, body = client.post_json(
            "/ask",
            {"question": "What is the company car policy?", "include_debug": False},
        )
    except Exception as exc:
        return CheckResult("/ask no-answer", passed=False, detail=str(exc))
    refused = bool(body.get("guardrails", {}).get("refused"))
    citations = body.get("citations") or []
    passed = status == 200 and refused and citations == []
    return CheckResult(
        "/ask no-answer",
        passed=passed,
        detail=None if passed else f"status={status}, refused={refused}, citations={citations}",
    )


def _check_business_request(client: SmokeClient) -> RequestCheck:
    try:
        status, body = client.post_json(
            "/requests",
            {
                "request_type": "general_it",
                "requester_name": "API Smoke Test",
                "requester_email": "smoke@example.com",
                "title": "API smoke test request",
                "description": "Created by the API smoke test command.",
                "priority": "low",
                "metadata": {"source": "api_smoke_test"},
            },
        )
    except Exception as exc:
        return RequestCheck(CheckResult("/requests", passed=False, detail=str(exc)))
    request_id = body.get("request_id")
    passed = status == 200 and isinstance(request_id, str) and body.get("status") == "submitted"
    return RequestCheck(
        CheckResult(
            "/requests",
            passed=passed,
            detail=None if passed else f"status={status}, body={_short_body(body)}",
        ),
        request_id=request_id if isinstance(request_id, str) else None,
    )


def _check_business_request_detail(client: SmokeClient, request_id: str) -> CheckResult:
    try:
        status, body = client.get_json(f"/requests/{request_id}")
    except Exception as exc:
        return CheckResult("/requests/{request_id}", passed=False, detail=str(exc))
    passed = status == 200 and body.get("id") == request_id
    return CheckResult(
        "/requests/{request_id}",
        passed=passed,
        detail=None if passed else f"status={status}, body={_short_body(body)}",
    )


def _check_feedback(client: SmokeClient, ask_run_id: str | None) -> CheckResult:
    if not ask_run_id:
        return CheckResult("/feedback", passed=False, detail="no ask_run_id")
    try:
        status, body = client.post_json(
            "/feedback",
            {
                "ask_run_id": ask_run_id,
                "rating": "up",
                "comment": "API smoke test feedback.",
            },
        )
    except Exception as exc:
        return CheckResult("/feedback", passed=False, detail=str(exc))
    passed = status == 200 and body.get("status") == "stored"
    return CheckResult(
        "/feedback",
        passed=passed,
        detail=None if passed else f"status={status}, body={_short_body(body)}",
    )


def _check_stats(client: SmokeClient) -> CheckResult:
    try:
        status, body = client.get_json("/stats")
    except Exception as exc:
        return CheckResult("/stats", passed=False, detail=str(exc))
    passed = status == 200 and "ask_runs_total" in body
    return CheckResult(
        "/stats",
        passed=passed,
        detail=None if passed else f"status={status}, body={_short_body(body)}",
    )


def _check_source_pdf(client: SmokeClient) -> CheckResult:
    try:
        status, headers, preview = client.request_headers(
            "GET",
            "/sources/int_internal_security_escalation_matrix/pdf",
        )
    except Exception as exc:
        return CheckResult("/sources/{doc_id}/pdf", passed=False, detail=str(exc))
    content_type = _header(headers, "content-type")
    content_disposition = _header(headers, "content-disposition")
    passed = (
        status == 200
        and content_type.startswith("application/pdf")
        and "inline" in content_disposition.casefold()
        and preview.startswith(b"%PDF")
    )
    return CheckResult(
        "/sources/{doc_id}/pdf",
        passed=passed,
        detail=None
        if passed
        else f"status={status}, content_type={content_type}, disposition={content_disposition}",
    )


def _check_source_pdf_head(client: SmokeClient) -> CheckResult:
    try:
        status, headers, preview = client.request_headers(
            "HEAD",
            "/sources/int_internal_security_escalation_matrix/pdf",
        )
    except Exception as exc:
        return CheckResult("/sources/{doc_id}/pdf HEAD", passed=False, detail=str(exc))
    content_type = _header(headers, "content-type")
    content_disposition = _header(headers, "content-disposition")
    passed = (
        status == 200
        and content_type.startswith("application/pdf")
        and "inline" in content_disposition.casefold()
        and preview == b""
    )
    return CheckResult(
        "/sources/{doc_id}/pdf HEAD",
        passed=passed,
        detail=None
        if passed
        else f"status={status}, content_type={content_type}, disposition={content_disposition}",
    )


def _check_source_metadata(client: SmokeClient) -> CheckResult:
    try:
        status, body = client.get_json(
            "/sources/int_internal_security_escalation_matrix/metadata"
        )
    except Exception as exc:
        return CheckResult("/sources/{doc_id}/metadata", passed=False, detail=str(exc))
    passed = (
        status == 200
        and body.get("doc_id") == "int_internal_security_escalation_matrix"
        and str(body.get("pdf_url", "")).endswith(
            "/sources/int_internal_security_escalation_matrix/pdf"
        )
    )
    return CheckResult(
        "/sources/{doc_id}/metadata",
        passed=passed,
        detail=None if passed else f"status={status}, body={_short_body(body)}",
    )


def _check_source_unknown_404(client: SmokeClient) -> CheckResult:
    try:
        status, _, _ = client.request_headers("GET", "/sources/unknown_doc/pdf")
    except Exception as exc:
        return CheckResult("/sources unknown 404", passed=False, detail=str(exc))
    passed = status == 404
    return CheckResult(
        "/sources unknown 404",
        passed=passed,
        detail=None if passed else f"status={status}",
    )


def _check_streaming(client: SmokeClient) -> CheckResult:
    try:
        events = client.stream_events(
            "/ask/stream",
            {
                "question": "What should I do if I clicked a phishing link?",
                "include_debug": False,
            },
        )
    except Exception as exc:
        return CheckResult("/ask/stream true streaming", passed=False, detail=str(exc))
    delta_count = events.count("answer_delta")
    passed = "done" in events and delta_count > 5
    return CheckResult(
        "/ask/stream true streaming",
        passed=passed,
        detail=None if passed else f"answer_delta_count={delta_count}, events={events}",
    )


def _json_loads(value: str) -> dict[str, Any]:
    try:
        loaded = json.loads(value or "{}")
    except json.JSONDecodeError:
        return {"raw": value[:500]}
    return loaded if isinstance(loaded, dict) else {"value": loaded}


def _short_body(body: dict[str, Any]) -> str:
    return json.dumps(body, sort_keys=True)[:300]


def _header(headers: dict[str, str], name: str) -> str:
    for key, value in headers.items():
        if key.casefold() == name.casefold():
            return value
    return ""


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("Smoke test interrupted.", file=sys.stderr)
        raise SystemExit(130)
