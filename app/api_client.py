from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import requests


DEFAULT_TIMEOUT = 10.0


@dataclass(frozen=True)
class ApiResult:
    ok: bool
    data: dict[str, Any]
    status_code: int | None = None
    error: str | None = None


def get_health(base_url: str) -> ApiResult:
    return _get(base_url, "/health")


def get_stats(base_url: str) -> ApiResult:
    return _get(base_url, "/stats")


def create_conversation(base_url: str, title: str | None = None) -> ApiResult:
    return _post(base_url, "/conversations", {"title": title})


def submit_feedback(
    base_url: str,
    ask_run_id: str,
    rating: str,
    comment: str | None = None,
) -> ApiResult:
    return _post(
        base_url,
        "/feedback",
        {
            "ask_run_id": ask_run_id,
            "rating": rating,
            "comment": comment or None,
        },
    )


def create_business_request(base_url: str, payload: dict[str, Any]) -> ApiResult:
    return _post(base_url, "/requests", payload)


def get_business_request(base_url: str, request_id: str) -> ApiResult:
    return _get(base_url, f"/requests/{request_id}")


def _get(base_url: str, path: str) -> ApiResult:
    return _request("GET", base_url, path)


def _post(base_url: str, path: str, payload: dict[str, Any]) -> ApiResult:
    return _request("POST", base_url, path, payload)


def _request(
    method: str,
    base_url: str,
    path: str,
    payload: dict[str, Any] | None = None,
) -> ApiResult:
    url = f"{base_url.rstrip('/')}/{path.lstrip('/')}"
    try:
        response = requests.request(
            method,
            url,
            json=payload,
            timeout=DEFAULT_TIMEOUT,
        )
    except requests.RequestException as exc:
        return ApiResult(ok=False, data={}, error=_safe_error(exc))

    data = _response_json(response)
    return ApiResult(
        ok=response.ok,
        data=data,
        status_code=response.status_code,
        error=None if response.ok else _error_detail(data, response.status_code),
    )


def _response_json(response: requests.Response) -> dict[str, Any]:
    try:
        data = response.json()
    except ValueError:
        return {"raw": response.text[:500]}
    return data if isinstance(data, dict) else {"value": data}


def _error_detail(data: dict[str, Any], status_code: int) -> str:
    detail = data.get("detail") or data.get("message") or data.get("raw")
    if detail:
        return f"HTTP {status_code}: {str(detail)[:240]}"
    return f"HTTP {status_code}"


def _safe_error(exc: requests.RequestException) -> str:
    message = str(exc).strip()
    if not message:
        message = exc.__class__.__name__
    return f"Could not connect to API: {message[:240]}"
