from __future__ import annotations

import json
from collections.abc import Iterable, Iterator
from typing import Any

import requests


DEFAULT_TIMEOUT = (3.0, 12.0)
SSE_CHUNK_SIZE = 1


def stream_ask(
    base_url: str,
    payload: dict[str, Any],
    timeout: tuple[float, float] = DEFAULT_TIMEOUT,
) -> Iterator[dict[str, Any]]:
    url = f"{base_url.rstrip('/')}/ask/stream"
    try:
        with requests.post(
            url,
            json=payload,
            stream=True,
            timeout=timeout,
            headers={"Accept": "text/event-stream"},
        ) as response:
            response.raise_for_status()
            yield from parse_sse_lines(
                response.iter_lines(
                    chunk_size=SSE_CHUNK_SIZE,
                    decode_unicode=True,
                )
            )
    except requests.RequestException as exc:
        yield {"event": "error", "data": {"message": _safe_connection_error(exc)}}


def parse_sse_lines(lines: Iterable[str | bytes]) -> Iterator[dict[str, Any]]:
    event_name = "message"
    data_lines: list[str] = []

    for raw_line in lines:
        line = _decode_line(raw_line)
        if line == "":
            if data_lines:
                yield _event_from_parts(event_name, data_lines)
            event_name = "message"
            data_lines = []
            continue
        if line.startswith(":"):
            continue
        if line.startswith("event:"):
            event_name = line.split(":", 1)[1].strip() or "message"
            continue
        if line.startswith("data:"):
            data_lines.append(line.split(":", 1)[1].lstrip())

    if data_lines:
        yield _event_from_parts(event_name, data_lines)


def _event_from_parts(event_name: str, data_lines: list[str]) -> dict[str, Any]:
    data_text = "\n".join(data_lines)
    try:
        data = json.loads(data_text)
    except json.JSONDecodeError:
        data = {"raw": data_text}
    return {"event": event_name, "data": data}


def _decode_line(line: str | bytes) -> str:
    if isinstance(line, bytes):
        return line.decode("utf-8", errors="replace").strip("\r")
    return line.strip("\r")


def _safe_connection_error(exc: requests.RequestException) -> str:
    message = str(exc).strip()
    if not message:
        message = exc.__class__.__name__
    return f"Could not connect to API: {message[:240]}"
