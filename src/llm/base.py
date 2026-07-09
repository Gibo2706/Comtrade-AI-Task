from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable


ChatMessage = dict[str, str]


@dataclass(frozen=True)
class LLMResponse:
    content: str
    model: str
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None
    raw_metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class LLMStreamDelta:
    text: str = ""
    finish_reason: str | None = None
    usage: dict[str, Any] | None = None
    raw_metadata: dict[str, Any] | None = None


@runtime_checkable
class LLMProvider(Protocol):
    @property
    def model_name(self) -> str:
        ...

    @property
    def provider_name(self) -> str:
        ...

    def generate(
        self,
        messages: list[ChatMessage],
        temperature: float,
        max_tokens: int,
    ) -> LLMResponse:
        ...

    def stream_complete(
        self,
        messages: list[ChatMessage],
        temperature: float,
        max_tokens: int,
    ) -> Iterator[LLMStreamDelta]:
        ...
