import pytest

import src.generation.answer_service as answer_service_module
from src.generation.models import AnswerRunConfig
from src.generation.streaming import stream_answer_result
from src.llm.base import LLMResponse, LLMStreamDelta
from src.retrieval.models import SearchFilters, SearchResult


def test_streaming_answer_service_uses_stream_complete_not_generate() -> None:
    provider = FakeStreamingProvider()
    events = list(
        stream_answer_result(
            AnswerRunConfig(
                question="What should I do if I clicked a phishing link?",
                top_k=1,
                candidate_k=1,
                max_chunks=1,
            ),
            llm_provider=provider,
            search_fn=fake_search,
        )
    )

    answer_delta_events = [event for event in events if event.event == "answer_delta"]
    final_event = next(event for event in events if event.event == "answer_final")

    assert [event.data["text"] for event in answer_delta_events] == [
        "Follow",
        " these",
        " steps. [1]",
    ]
    assert provider.stream_calls == 1
    assert final_event.data["text"] == "Follow these steps. [1]"
    assert [citation["citation_id"] for citation in final_event.data["citations"]] == [1]
    assert final_event.data["used_citation_ids"] == [1]
    assert final_event.result is not None
    assert final_event.result["answer"] == "Follow these steps. [1]"


def test_streaming_answer_service_exposes_only_final_pruned_citations() -> None:
    provider = FakeStreamingProvider()
    events = list(
        stream_answer_result(
            AnswerRunConfig(
                question="What should I do if I clicked a phishing link?",
                top_k=2,
                candidate_k=2,
                max_chunks=2,
            ),
            llm_provider=provider,
            search_fn=fake_search_with_two_context_chunks,
        )
    )

    final_event = next(event for event in events if event.event == "answer_final")

    assert not [event for event in events if event.event == "sources"]
    assert [citation["citation_id"] for citation in final_event.data["citations"]] == [1]
    assert final_event.data["used_citation_ids"] == [1]


def test_streaming_answer_service_lets_llm_decline_unsupported_question() -> None:
    provider = FakeStreamingProvider(
        chunks=(
            "RESPONSE_MODE: out_of_scope\n\n",
            "I can help with enterprise IT and security questions, not company cars.",
        )
    )
    events = list(
        stream_answer_result(
            AnswerRunConfig(
                question="What is the company car policy?",
                top_k=1,
                candidate_k=1,
                max_chunks=1,
            ),
            llm_provider=provider,
            search_fn=fake_low_score_search,
        )
    )

    assert provider.stream_calls == 1
    assert [event.event for event in events] == [
        "status",
        "status",
        "answer_delta",
        "answer_final",
    ]
    assert events[-1].result is not None
    assert events[-1].result["guardrails"]["refused"] is True
    assert events[-1].result["guardrails"]["reason"] == "llm_out_of_scope"
    assert events[-1].data["citations"] == []
    assert events[-1].data["used_citation_ids"] == []


def test_streaming_requested_draft_remains_authoritative_without_citations() -> None:
    provider = FakeStreamingProvider(
        chunks=(
            "RESPONSE_MODE: draft\n\n",
            "Subject: Lost company laptop\n\n",
            "Asset tag: Not provided.",
        )
    )
    events = list(
        stream_answer_result(
            AnswerRunConfig(
                question="Yes please, can you help me draft it?",
                top_k=1,
                candidate_k=1,
                max_chunks=1,
                conversation_context=(
                    {"role": "user", "content": "Someone stole my laptop."},
                    {
                        "role": "assistant",
                        "content": "Would you like me to draft the report message?",
                    },
                ),
                dialogue_context={
                    "active_task": "draft_security_incident_report",
                    "follow_up_reason": "best_effort_draft_requested",
                    "collected_fields": {},
                    "newly_collected_fields": {},
                    "missing_fields": ["device_identifier"],
                },
            ),
            llm_provider=provider,
            search_fn=fake_search,
        )
    )

    deltas = [event.data["text"] for event in events if event.event == "answer_delta"]
    final = next(event for event in events if event.event == "answer_final")

    assert deltas == [
        "Subject: Lost company laptop\n\n",
        "Asset tag: Not provided.",
    ]
    assert final.data["text"].startswith("Subject: Lost company laptop")
    assert final.data["citations"] == []
    assert final.result is not None
    assert final.result["guardrails"]["refused"] is False
    assert final.result["guardrails"]["metadata"]["response_mode"] == "draft"


def test_streaming_uncited_grounded_answer_is_not_replaced_at_finalization() -> None:
    provider = FakeStreamingProvider(
        chunks=(
            "RESPONSE_MODE: grounded_answer\n\n",
            "Submit a Figma request ",
            "with your business need.",
        )
    )
    events = list(
        stream_answer_result(
            AnswerRunConfig(
                question="I need access to Figma software.",
                top_k=1,
                candidate_k=1,
                max_chunks=1,
            ),
            llm_provider=provider,
            search_fn=fake_search,
        )
    )

    streamed = "".join(
        event.data["text"] for event in events if event.event == "answer_delta"
    )
    final = next(event for event in events if event.event == "answer_final")

    assert final.data["text"] == streamed
    assert final.data["text"] == "Submit a Figma request with your business need."
    assert final.data["citations"] == []
    assert final.result is not None
    assert final.result["guardrails"]["refused"] is False
    assert final.result["guardrails"]["metadata"]["citation_validation_status"] == (
        "missing_advisory"
    )


def test_streaming_deadline_only_applies_until_initial_model_output(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = {"now": 0.0}
    monkeypatch.setenv("RAG_INITIAL_RESPONSE_TIMEOUT_SECONDS", "1.0")
    monkeypatch.setattr(answer_service_module.time, "monotonic", lambda: clock["now"])
    provider = DeadlineCrossingStreamingProvider(clock)

    events = list(
        stream_answer_result(
            AnswerRunConfig(
                question="What should I do if I clicked a phishing link?",
                top_k=1,
                candidate_k=1,
                max_chunks=1,
            ),
            llm_provider=provider,
            search_fn=fake_search,
        )
    )

    final = next(event for event in events if event.event == "answer_final")
    assert final.data["text"] == "Follow these steps. [1]"
    assert clock["now"] == 2.0


class FakeStreamingProvider:
    provider_name = "fake"
    model_name = "fake-model"

    def __init__(self, chunks: tuple[str, ...] | None = None) -> None:
        self.stream_calls = 0
        self.chunks = chunks or ("Follow", " these", " steps. [1]")

    def generate(
        self,
        messages: list[dict[str, str]],
        temperature: float,
        max_tokens: int,
    ) -> LLMResponse:
        raise AssertionError("generate should not be called for streaming answers")

    def stream_complete(
        self,
        messages: list[dict[str, str]],
        temperature: float,
        max_tokens: int,
    ):
        self.stream_calls += 1
        assert messages
        for index, text in enumerate(self.chunks):
            is_last = index == len(self.chunks) - 1
            yield LLMStreamDelta(
                text=text,
                finish_reason="stop" if is_last else None,
                usage=(
                    {"prompt_tokens": 10, "completion_tokens": 3, "total_tokens": 13}
                    if is_last
                    else None
                ),
            )


class DeadlineCrossingStreamingProvider(FakeStreamingProvider):
    def __init__(self, clock: dict[str, float]) -> None:
        super().__init__()
        self.clock = clock

    def stream_complete(
        self,
        messages: list[dict[str, str]],
        temperature: float,
        max_tokens: int,
    ):
        self.stream_calls += 1
        assert messages
        yield LLMStreamDelta(text="RESPONSE_MODE: grounded_answer\n\n")
        self.clock["now"] = 2.0
        yield LLMStreamDelta(
            text="Follow these steps. [1]",
            finish_reason="stop",
            usage={"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
        )


def fake_search(
    query: str,
    top_k: int,
    filters: SearchFilters,
    candidate_k: int,
    use_post_ranking: bool,
) -> list[SearchResult]:
    assert query
    assert top_k == 1
    assert candidate_k == 1
    assert filters == SearchFilters()
    assert use_post_ranking is True
    return [_result(score=0.72, adjusted_score=0.81)]


def fake_low_score_search(
    query: str,
    top_k: int,
    filters: SearchFilters,
    candidate_k: int,
    use_post_ranking: bool,
) -> list[SearchResult]:
    assert query
    assert filters == SearchFilters()
    assert use_post_ranking is True
    return [_result(score=0.10, adjusted_score=0.20)]


def fake_search_with_two_context_chunks(
    query: str,
    top_k: int,
    filters: SearchFilters,
    candidate_k: int,
    use_post_ranking: bool,
) -> list[SearchResult]:
    assert query
    assert top_k == 2
    assert candidate_k == 2
    assert filters == SearchFilters()
    assert use_post_ranking is True
    return [
        _result(score=0.72, adjusted_score=0.81, page_start=5),
        _result(score=0.70, adjusted_score=0.79, page_start=7),
    ]


def _result(score: float, adjusted_score: float, page_start: int = 5) -> SearchResult:
    return SearchResult(
        rank=page_start,
        score=score,
        adjusted_score=adjusted_score,
        candidate_rank=page_start,
        ranking_reasons=("internal_procedure_boost",),
        payload={
            "chunk_id": f"int_internal_security_escalation_matrix__p{page_start:03d}__chunk001",
            "doc_id": "int_internal_security_escalation_matrix",
            "title": "Internal Security Escalation Matrix",
            "source": "internal/internal_security_escalation_matrix.pdf",
            "source_url": None,
            "section": "Employee Instructions",
            "page_start": page_start,
            "page_end": page_start,
            "topic": "security_escalation",
            "confidentiality": "Internal",
            "authority_rank": 1,
            "text": f"If you clicked a phishing link, report it to the service desk. Step {page_start}.",
        },
    )
