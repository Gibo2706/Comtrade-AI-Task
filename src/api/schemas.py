from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, PrivateAttr, field_validator


class RetrievalFiltersRequest(BaseModel):
    topic: str | None = Field(None, max_length=100)
    source_type: str | None = Field(None, max_length=100)
    confidentiality: str | None = Field(None, max_length=100)
    subtopic: str | None = Field(None, max_length=100)
    authority_rank_lte: int | None = Field(None, ge=1, le=10)


class AskRequest(BaseModel):
    _conversation_context: list[dict[str, str]] = PrivateAttr(default_factory=list)
    _retrieval_query: str | None = PrivateAttr(default=None)
    _dialogue_context: dict[str, Any] = PrivateAttr(default_factory=dict)
    _dialogue_state_before: dict[str, Any] | None = PrivateAttr(default=None)
    _dialogue_resolution: Any | None = PrivateAttr(default=None)

    question: str = Field(..., min_length=2, max_length=2000)
    conversation_id: str | None = Field(None, max_length=80)
    retrieval_mode: Literal["vector", "lexical", "hybrid"] = "hybrid"
    filters: RetrievalFiltersRequest | None = None
    top_k: int = Field(8, ge=1, le=50)
    candidate_k: int = Field(30, ge=1, le=200)
    max_context_chars: int = Field(7000, ge=500, le=50000)
    max_chunks: int = Field(3, ge=1, le=20)
    concise: bool = True
    include_debug: bool = False
    no_post_ranking: bool = False

    @field_validator("question")
    @classmethod
    def question_must_not_be_blank(cls, value: str) -> str:
        stripped = value.strip()
        if len(stripped) < 2:
            raise ValueError("question must contain at least 2 non-whitespace characters")
        return stripped


class GuardrailsResponse(BaseModel):
    refused: bool
    reason: str | None = None
    warnings: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] | None = None


class RetrievalResponse(BaseModel):
    retrieval_mode: str | None = None
    retrieval_query: str | None = None
    filters: dict[str, Any] = Field(default_factory=dict)
    query_intent: dict[str, Any] = Field(default_factory=dict)
    used_citation_ids: list[int] = Field(default_factory=list)
    unused_context_citation_ids: list[int] = Field(default_factory=list)
    selected_context_chunks: list[dict[str, Any]] | None = None
    excluded_chunks: list[dict[str, Any]] | None = None
    retrieved_chunks: list[dict[str, Any]] | None = None
    answerability_supported: bool | None = None
    answerability_reason: str | None = None
    answerability_query_domain_terms: list[str] | None = None
    answerability_unsupported_domain_terms: list[str] | None = None
    answerability_retrieved_topics: list[str] | None = None
    answerability_retrieved_subtopics: list[str] | None = None
    answerability_top_source_titles: list[str] | None = None
    answerability_evidence_overlap_terms: list[str] | None = None
    answerability_aligned_topics: list[str] | None = None
    answerability_evidence_authority_ranks: list[int] | None = None
    answerability_decision_signals: list[str] | None = None
    raw_question: str | None = None
    contextual_retrieval_query: str | None = None
    follow_up_detected: bool | None = None
    follow_up_reason: str | None = None
    inherited_intent: str | None = None
    active_task: str | None = None
    requested_fields: list[str] | None = None
    collected_fields: dict[str, Any] | None = None
    state_expired: bool | None = None
    domain_switch_detected: bool | None = None
    dialogue_outcome: str | None = None


class LLMResponseMetadata(BaseModel):
    provider: str | None = None
    model: str | None = None
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None


class AskResponse(BaseModel):
    ask_run_id: str
    conversation_id: str | None = None
    question: str
    answer: str
    citations: list[dict[str, Any]] = Field(default_factory=list)
    guardrails: GuardrailsResponse
    retrieval: RetrievalResponse
    timing: dict[str, Any] = Field(default_factory=dict)
    llm: LLMResponseMetadata


class FeedbackRequest(BaseModel):
    ask_run_id: str | None = None
    rating: Literal["up", "down", "neutral"]
    reason: str | None = Field(None, max_length=200)
    comment: str | None = Field(None, max_length=2000)


class FeedbackResponse(BaseModel):
    feedback_id: str
    status: str


class BusinessRequestCreateRequest(BaseModel):
    request_type: Literal["software", "access", "security_incident", "hardware", "general_it"]
    requester_name: str | None = Field(None, max_length=200)
    requester_email: str | None = Field(None, max_length=320)
    title: str = Field(..., min_length=1, max_length=300)
    description: str = Field(..., min_length=1, max_length=5000)
    priority: Literal["low", "normal", "high", "urgent"] | None = "normal"
    source_ask_run_id: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("title", "description")
    @classmethod
    def text_must_not_be_blank(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("value must not be blank")
        return stripped


class BusinessRequestCreateResponse(BaseModel):
    request_id: str
    status: str


class BusinessRequestResponse(BaseModel):
    id: str
    request_type: str
    requester_name: str | None = None
    requester_email: str | None = None
    title: str
    description: str
    priority: str | None = None
    status: str
    source_ask_run_id: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: str
    updated_at: str


class HealthResponse(BaseModel):
    version: str
    status: str
    qdrant: str
    database: str
    embedding_provider: str
    llm_provider: str
    collection: str
    streaming: str


class SourceMetadataResponse(BaseModel):
    doc_id: str
    title: str
    filename: str
    source_type: str
    topic: str
    confidentiality: str
    pdf_url: str


class StatsResponse(BaseModel):
    ask_runs_total: int
    feedback_total: int
    business_requests_total: int
    last_ask_run_at: str | None = None
    average_total_latency_ms: int | None = None
    average_llm_latency_ms: int | None = None
    average_qdrant_search_ms: int | None = None
    average_lexical_ms: int | None = None
    average_hybrid_ms: int | None = None
    retrieval_mode_counts: dict[str, int] = Field(default_factory=dict)
    guardrail_refusal_count: int = 0


class ConversationCreateRequest(BaseModel):
    title: str | None = Field(None, max_length=200)


class ConversationResponse(BaseModel):
    id: str
    title: str | None = None
    created_at: str
    updated_at: str


class ConversationListItem(ConversationResponse):
    message_count: int = 0
    preview: str | None = None


class ConversationListResponse(BaseModel):
    conversations: list[ConversationListItem] = Field(default_factory=list)


class ConversationMessageResponse(BaseModel):
    id: str
    conversation_id: str
    role: str
    content: str
    ask_run_id: str | None = None
    citations: list[dict[str, Any]] = Field(default_factory=list)
    timing: dict[str, Any] = Field(default_factory=dict)
    created_at: str


class ConversationMessagesResponse(BaseModel):
    conversation_id: str
    messages: list[ConversationMessageResponse]


class DeleteConversationResponse(BaseModel):
    conversation_id: str
    deleted: bool
