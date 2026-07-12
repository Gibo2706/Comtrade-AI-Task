from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Protocol

from src.retrieval.query_intent import classify_query


FOLLOW_UP_PREFIXES = (
    "and ",
    "also ",
    "what about",
    "what if",
    "if ",
    "then ",
    "does it",
    "do i",
    "should i",
    "who then",
)


class StoredMessage(Protocol):
    role: str
    content: str


def build_conversation_context(
    messages: Iterable[StoredMessage],
    max_turns: int | None = None,
    summary_text: str | None = None,
) -> tuple[dict[str, str], ...]:
    context: list[dict[str, str]] = []
    summary = _compact_history(summary_text or "")
    if summary:
        context.append(
            {
                "role": "summary",
                "content": summary[:8000],
            }
        )
    if max_turns is not None and max_turns <= 0:
        return tuple(context)
    allowed_messages = [
        {"role": message.role, "content": _compact_history(message.content)}
        for message in messages
        if message.role in {"user", "assistant"} and _compact_history(message.content)
    ]
    if max_turns is not None:
        allowed_messages = allowed_messages[-max_turns * 2 :]
    context.extend(allowed_messages)
    return tuple(context)


def expand_follow_up_query(question: str, messages: Iterable[StoredMessage]) -> str:
    current = _compact(question)
    if not current:
        return current
    if not _looks_like_follow_up(current):
        return current
    intent = classify_query(current)
    if intent.detected_topics or intent.query_type in {
        "access_request",
        "security_incident",
        "service_desk_sla",
        "software_request",
        "policy_reference",
    }:
        return current

    previous_user_question = _last_user_message(messages)
    if not previous_user_question:
        return current
    return f"{previous_user_question} {current}"


def _looks_like_follow_up(question: str) -> bool:
    normalized = question.casefold()
    if any(normalized.startswith(prefix) for prefix in FOLLOW_UP_PREFIXES):
        return True
    word_count = len(re.findall(r"[a-z0-9]+", normalized))
    return word_count <= 5 and bool(
        re.search(r"\b(it|that|this|those|they|them|there|then)\b", normalized)
    )


def _last_user_message(messages: Iterable[StoredMessage]) -> str | None:
    for message in reversed(list(messages)):
        if message.role == "user":
            content = _compact(message.content)
            if content:
                return content
    return None


def _compact(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def _compact_history(value: str) -> str:
    # Prior answer markers are not valid citations for the current retrieved
    # context and must not be copied into a new answer.
    without_markers = re.sub(r"\[\d+\]", "", value)
    return _compact(without_markers)
