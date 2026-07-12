from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal


AskRunStatus = Literal["success", "refused", "error"]
FeedbackRating = Literal["up", "down", "neutral"]
RequestType = Literal["software", "access", "security_incident", "hardware", "general_it"]
RequestPriority = Literal["low", "normal", "high", "urgent"]
DialogueStateAction = Literal["preserve", "upsert", "delete"]


@dataclass(frozen=True)
class AskRunCreate:
    question: str
    status: AskRunStatus
    answer: str | None = None
    guardrail_refused: bool = False
    guardrail_reason: str | None = None
    query_intent: dict[str, Any] | None = None
    citations: list[dict[str, Any]] = field(default_factory=list)
    used_citation_ids: list[int] = field(default_factory=list)
    retrieval: dict[str, Any] = field(default_factory=dict)
    timing: dict[str, Any] = field(default_factory=dict)
    llm_provider: str | None = None
    llm_model: str | None = None
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None
    error_message: str | None = None


@dataclass(frozen=True)
class AskRunRecord:
    id: str
    question: str
    status: str
    answer: str | None
    guardrail_refused: bool
    guardrail_reason: str | None
    query_intent: dict[str, Any] | None
    citations: list[dict[str, Any]]
    used_citation_ids: list[int]
    retrieval: dict[str, Any]
    timing: dict[str, Any]
    llm_provider: str | None
    llm_model: str | None
    prompt_tokens: int | None
    completion_tokens: int | None
    total_tokens: int | None
    error_message: str | None
    created_at: str


@dataclass(frozen=True)
class FeedbackCreate:
    ask_run_id: str | None
    rating: FeedbackRating
    reason: str | None = None
    comment: str | None = None


@dataclass(frozen=True)
class FeedbackRecord:
    id: str
    ask_run_id: str | None
    rating: str
    reason: str | None
    comment: str | None
    created_at: str


@dataclass(frozen=True)
class BusinessRequestCreate:
    request_type: RequestType
    title: str
    description: str
    requester_name: str | None = None
    requester_email: str | None = None
    priority: RequestPriority | None = "normal"
    source_ask_run_id: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class BusinessRequestRecord:
    id: str
    request_type: str
    requester_name: str | None
    requester_email: str | None
    title: str
    description: str
    priority: str | None
    status: str
    source_ask_run_id: str | None
    metadata: dict[str, Any]
    created_at: str
    updated_at: str


@dataclass(frozen=True)
class ConversationCreate:
    title: str | None = None
    conversation_id: str | None = None


@dataclass(frozen=True)
class ConversationRecord:
    id: str
    title: str | None
    created_at: str
    updated_at: str


@dataclass(frozen=True)
class ConversationListRecord:
    id: str
    title: str | None
    created_at: str
    updated_at: str
    message_count: int
    preview: str | None


@dataclass(frozen=True)
class ConversationMessageCreate:
    conversation_id: str
    role: Literal["user", "assistant", "system"]
    content: str
    ask_run_id: str | None = None
    citations: list[dict[str, Any]] = field(default_factory=list)
    timing: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ConversationMessageRecord:
    id: str
    conversation_id: str
    role: str
    content: str
    ask_run_id: str | None
    citations: list[dict[str, Any]]
    timing: dict[str, Any]
    created_at: str


@dataclass(frozen=True)
class ConversationDialogueStateRecord:
    conversation_id: str
    state: dict[str, Any]
    revision: int
    created_at: str
    updated_at: str


@dataclass(frozen=True)
class ConversationSummaryRecord:
    conversation_id: str
    summary_text: str
    summarized_message_count: int
    revision: int
    created_at: str
    updated_at: str


@dataclass(frozen=True)
class DialogueStateTransition:
    action: DialogueStateAction = "preserve"
    state: dict[str, Any] | None = None
    expected_revision: int | None = None

    def __post_init__(self) -> None:
        if self.action not in {"preserve", "upsert", "delete"}:
            raise ValueError(f"Unsupported dialogue-state action: {self.action!r}")
        if self.action == "upsert" and self.state is None:
            raise ValueError("upsert dialogue-state transition requires state")
        if self.action != "upsert" and self.state is not None:
            raise ValueError("only upsert dialogue-state transitions may include state")
        if self.expected_revision is not None:
            if isinstance(self.expected_revision, bool) or not isinstance(
                self.expected_revision, int
            ):
                raise TypeError("expected_revision must be an integer")
            if self.expected_revision < 0:
                raise ValueError("expected_revision cannot be negative")
        if self.action == "preserve" and self.expected_revision is not None:
            raise ValueError("preserve dialogue-state transition cannot use expected_revision")


@dataclass(frozen=True)
class FinalizedConversationTurn:
    ask_run: AskRunRecord
    user_message: ConversationMessageRecord
    assistant_message: ConversationMessageRecord
    dialogue_state: ConversationDialogueStateRecord | None


@dataclass(frozen=True)
class StorageStats:
    ask_runs_total: int
    feedback_total: int
    business_requests_total: int
    last_ask_run_at: str | None
    average_total_latency_ms: int | None
    average_llm_latency_ms: int | None
    average_qdrant_search_ms: int | None
    average_lexical_ms: int | None = None
    average_hybrid_ms: int | None = None
    retrieval_mode_counts: dict[str, int] = field(default_factory=dict)
    guardrail_refusal_count: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "ask_runs_total": self.ask_runs_total,
            "feedback_total": self.feedback_total,
            "business_requests_total": self.business_requests_total,
            "last_ask_run_at": self.last_ask_run_at,
            "average_total_latency_ms": self.average_total_latency_ms,
            "average_llm_latency_ms": self.average_llm_latency_ms,
            "average_qdrant_search_ms": self.average_qdrant_search_ms,
            "average_lexical_ms": self.average_lexical_ms,
            "average_hybrid_ms": self.average_hybrid_ms,
            "retrieval_mode_counts": dict(self.retrieval_mode_counts),
            "guardrail_refusal_count": self.guardrail_refusal_count,
        }
