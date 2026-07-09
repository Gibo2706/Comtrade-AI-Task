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


def test_streaming_answer_service_final_citations_are_pruned() -> None:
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

    preliminary_sources = next(event for event in events if event.event == "sources")
    final_event = next(event for event in events if event.event == "answer_final")

    assert [citation["citation_id"] for citation in preliminary_sources.data["citations"]] == [1, 2]
    assert [citation["citation_id"] for citation in final_event.data["citations"]] == [1]
    assert final_event.data["used_citation_ids"] == [1]


def test_streaming_answer_service_refusal_does_not_call_llm() -> None:
    provider = FakeStreamingProvider()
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

    assert provider.stream_calls == 0
    assert [event.event for event in events] == [
        "status",
        "sources",
        "answer_delta",
        "answer_final",
    ]
    assert events[-1].result is not None
    assert events[-1].result["guardrails"]["refused"] is True
    assert events[-1].result["guardrails"]["reason"] == "unsupported_business_domain"
    assert events[-1].data["citations"] == []
    assert events[-1].data["used_citation_ids"] == []


class FakeStreamingProvider:
    provider_name = "fake"
    model_name = "fake-model"

    def __init__(self) -> None:
        self.stream_calls = 0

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
        yield LLMStreamDelta(text="Follow")
        yield LLMStreamDelta(text=" these")
        yield LLMStreamDelta(
            text=" steps. [1]",
            finish_reason="stop",
            usage={"prompt_tokens": 10, "completion_tokens": 3, "total_tokens": 13},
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
