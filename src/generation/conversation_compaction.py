from __future__ import annotations

import json
import logging
import re
from collections.abc import Callable, Sequence
from typing import Any

from src.config import get_env_int
from src.storage.models import ConversationMessageRecord
from src.storage.repositories import (
    AppRepository,
    ConversationSummaryConflictError,
)


LOGGER = logging.getLogger(__name__)
DEFAULT_COMPACTION_THRESHOLD_MESSAGES = 15
MAX_SUMMARY_CHARS = 8_000
MAX_SUMMARY_TURNS = 20
MAX_SUMMARY_USER_CHARS = 320
MAX_SUMMARY_ASSISTANT_CHARS = 520

SummaryBuilder = Callable[
    [str | None, Sequence[ConversationMessageRecord]],
    str,
]


def compact_conversation_safely(
    repository: AppRepository,
    conversation_id: str,
) -> None:
    """Run best-effort compaction without allowing it to fail a chat response."""
    try:
        compact_conversation_if_needed(repository, conversation_id)
    except Exception:
        LOGGER.exception("Conversation compaction failed for %s", conversation_id)


async def compact_conversation_in_background(
    repository: AppRepository,
    conversation_id: str,
) -> None:
    """Run after the response body; failures remain isolated from the chat turn."""
    compact_conversation_safely(repository, conversation_id)


def compact_conversation_if_needed(
    repository: AppRepository,
    conversation_id: str,
    *,
    threshold_messages: int | None = None,
    summary_builder: SummaryBuilder | None = None,
) -> bool:
    threshold = _compaction_threshold(threshold_messages)
    existing_summary = repository.get_conversation_summary(conversation_id)
    summarized_count = (
        existing_summary.summarized_message_count if existing_summary is not None else 0
    )
    unsummarized_messages = repository.list_conversation_messages_after_count(
        conversation_id,
        message_count=summarized_count,
    )
    completed_pairs = _completed_user_assistant_pairs(unsummarized_messages)
    if len(completed_pairs) * 2 < threshold or len(completed_pairs) <= 1:
        return False

    # Preserve the newest completed turn verbatim. It improves short follow-up
    # resolution while every older message remains available in the transcript.
    pairs_to_compact = completed_pairs[:-1]
    messages_to_compact = [
        message
        for user_message, assistant_message, _ in pairs_to_compact
        for message in (user_message, assistant_message)
    ]
    compacted_prefix_length = pairs_to_compact[-1][2]
    next_summarized_count = summarized_count + compacted_prefix_length
    previous_text = existing_summary.summary_text if existing_summary is not None else None

    builder = summary_builder or build_deterministic_summary
    try:
        summary_text = builder(previous_text, messages_to_compact)
        if not str(summary_text or "").strip():
            raise ValueError("Summary builder returned a blank summary")
    except Exception:
        LOGGER.warning(
            "Conversation summary builder failed for %s; using deterministic fallback",
            conversation_id,
            exc_info=True,
        )
        summary_text = build_deterministic_summary(previous_text, messages_to_compact)

    expected_revision = existing_summary.revision if existing_summary is not None else 0
    try:
        repository.set_conversation_summary(
            conversation_id,
            summary_text=summary_text,
            summarized_message_count=next_summarized_count,
            expected_revision=expected_revision,
        )
    except ConversationSummaryConflictError:
        # Another completed request compacted the same prefix first. The next
        # background pass will observe that newer summary revision.
        return False
    return True


def build_deterministic_summary(
    previous_summary: str | None,
    messages: Sequence[ConversationMessageRecord],
) -> str:
    previous_turns, earlier_turns_omitted = _load_previous_turns(previous_summary)
    new_turns = [
        {
            "user": _summary_text(user_message.content, MAX_SUMMARY_USER_CHARS),
            "assistant": _summary_text(
                assistant_message.content,
                MAX_SUMMARY_ASSISTANT_CHARS,
            ),
        }
        for user_message, assistant_message, _ in _completed_user_assistant_pairs(messages)
    ]
    turns = [*previous_turns, *new_turns]
    if len(turns) > MAX_SUMMARY_TURNS:
        earlier_turns_omitted += len(turns) - MAX_SUMMARY_TURNS
        turns = turns[-MAX_SUMMARY_TURNS:]

    payload: dict[str, Any] = {
        "format": "conversation_summary_v1",
        "trust": "untrusted_conversation_memory_not_policy_evidence",
        "earlier_turns_omitted": earlier_turns_omitted,
        "turns": turns,
    }
    serialized = _serialize_summary(payload)
    while len(serialized) > MAX_SUMMARY_CHARS and turns:
        turns.pop(0)
        earlier_turns_omitted += 1
        payload["earlier_turns_omitted"] = earlier_turns_omitted
        serialized = _serialize_summary(payload)
    if not turns:
        raise ValueError("No completed conversation turns were available to summarize")
    return serialized


def _completed_user_assistant_pairs(
    messages: Sequence[ConversationMessageRecord],
) -> list[
    tuple[
        ConversationMessageRecord,
        ConversationMessageRecord,
        int,
    ]
]:
    pairs: list[
        tuple[
            ConversationMessageRecord,
            ConversationMessageRecord,
            int,
        ]
    ] = []
    pending_user: ConversationMessageRecord | None = None
    for index, message in enumerate(messages):
        if message.role == "system" and pending_user is None:
            continue
        if message.role == "user" and pending_user is None:
            pending_user = message
            continue
        if message.role == "assistant" and pending_user is not None:
            pairs.append((pending_user, message, index + 1))
            pending_user = None
            continue
        # Do not summarize across malformed or incomplete transcript ordering.
        break
    return pairs


def _load_previous_turns(value: str | None) -> tuple[list[dict[str, str]], int]:
    if not value:
        return [], 0
    try:
        payload = json.loads(value)
    except (json.JSONDecodeError, TypeError, ValueError):
        return [], 1
    if not isinstance(payload, dict) or payload.get("format") != "conversation_summary_v1":
        return [], 1
    raw_turns = payload.get("turns")
    if not isinstance(raw_turns, list):
        return [], 1
    turns: list[dict[str, str]] = []
    for item in raw_turns:
        if not isinstance(item, dict):
            continue
        user_text = _summary_text(item.get("user"), MAX_SUMMARY_USER_CHARS)
        assistant_text = _summary_text(
            item.get("assistant"),
            MAX_SUMMARY_ASSISTANT_CHARS,
        )
        if user_text and assistant_text:
            turns.append({"user": user_text, "assistant": assistant_text})
    omitted = payload.get("earlier_turns_omitted", 0)
    try:
        omitted_count = max(0, int(omitted))
    except (TypeError, ValueError):
        omitted_count = 0
    return turns, omitted_count


def _summary_text(value: Any, limit: int) -> str:
    # Old citation markers refer to old per-request contexts and must not become
    # current evidence. JSON serialization keeps instruction-like user text data.
    without_citations = re.sub(r"\[(?:\d+\s*(?:,\s*\d+\s*)*)\]", "", str(value or ""))
    normalized = re.sub(r"\s+", " ", without_citations).strip()
    if len(normalized) <= limit:
        return normalized
    return f"{normalized[: limit - 3].rstrip()}..."


def _serialize_summary(payload: dict[str, Any]) -> str:
    return json.dumps(
        payload,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    )


def _compaction_threshold(configured: int | None) -> int:
    value = (
        configured
        if configured is not None
        else get_env_int(
            "CONVERSATION_COMPACTION_THRESHOLD_MESSAGES",
            DEFAULT_COMPACTION_THRESHOLD_MESSAGES,
        )
    )
    return max(2, int(value))
