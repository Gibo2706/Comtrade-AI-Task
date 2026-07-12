from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal


ResponseMode = Literal[
    "grounded_answer",
    "clarification",
    "insufficient_context",
    "out_of_scope",
    "conversational",
    "draft",
    "security_refusal",
]

RESPONSE_MODE_PREFIX = "RESPONSE_MODE:"
VALID_RESPONSE_MODES: frozenset[str] = frozenset(
    {
        "grounded_answer",
        "clarification",
        "insufficient_context",
        "out_of_scope",
        "conversational",
        "draft",
        "security_refusal",
    }
)


class ResponseEnvelopeError(ValueError):
    """Raised when the model emits an explicit but invalid response envelope."""


def parse_response_envelope(text: str) -> tuple[ResponseMode, str]:
    stripped = text.lstrip()
    if not stripped.casefold().startswith(RESPONSE_MODE_PREFIX.casefold()):
        return "grounded_answer", text
    first_line, separator, remainder = stripped.partition("\n")
    mode = _parse_mode_line(first_line)
    body = remainder.lstrip("\r\n") if separator else ""
    return mode, body


@dataclass
class ResponseEnvelopeStreamParser:
    _buffer: str = ""
    _decided: bool = False
    mode: ResponseMode | None = None
    _prefix: str = field(default=RESPONSE_MODE_PREFIX, init=False, repr=False)

    def feed(self, text: str) -> tuple[str, ...]:
        if not text:
            return ()
        if self._decided:
            return (text,)

        self._buffer += text
        candidate = self._buffer.lstrip()
        expected = self._prefix.casefold()
        candidate_prefix = candidate[: len(self._prefix)].casefold()
        if not expected.startswith(candidate_prefix) and not candidate_prefix.startswith(expected):
            return self._decide_legacy()
        if len(candidate) < len(self._prefix):
            return ()
        if not candidate.casefold().startswith(expected):
            return self._decide_legacy()
        if "\n" not in candidate:
            if len(candidate) > 96:
                raise ResponseEnvelopeError("Response mode header is too long.")
            return ()

        first_line, _, remainder = candidate.partition("\n")
        self.mode = _parse_mode_line(first_line)
        self._decided = True
        self._buffer = ""
        visible = remainder.lstrip("\r\n")
        return (visible,) if visible else ()

    def finish(self) -> tuple[str, ...]:
        if self._decided:
            return ()
        candidate = self._buffer.lstrip()
        if candidate.casefold().startswith(self._prefix.casefold()):
            self.mode = _parse_mode_line(candidate)
            self._decided = True
            self._buffer = ""
            return ()
        return self._decide_legacy()

    def _decide_legacy(self) -> tuple[str, ...]:
        self.mode = "grounded_answer"
        self._decided = True
        visible = self._buffer
        self._buffer = ""
        return (visible,) if visible else ()


def _parse_mode_line(line: str) -> ResponseMode:
    prefix, separator, raw_mode = line.partition(":")
    if not separator or prefix.strip().casefold() != "response_mode":
        raise ResponseEnvelopeError("Malformed response mode header.")
    mode = raw_mode.strip().casefold()
    if mode not in VALID_RESPONSE_MODES:
        raise ResponseEnvelopeError(f"Unsupported response mode: {mode or '<empty>'}.")
    return mode  # type: ignore[return-value]
