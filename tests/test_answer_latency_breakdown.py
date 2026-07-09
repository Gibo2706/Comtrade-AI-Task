from src.generation.answer import format_human_output, generate_answer
from src.generation.models import AnswerRunConfig
from src.llm.base import LLMResponse
from src.retrieval.models import (
    SearchFilters,
    SearchResult,
    SemanticSearchDiagnostics,
    SemanticSearchRun,
)


def test_answer_debug_formats_timing_breakdown_without_live_apis() -> None:
    result = generate_answer(
        AnswerRunConfig(
            question="What should I do if I clicked a phishing link?",
            top_k=1,
            candidate_k=1,
            max_chunks=1,
            debug=True,
        ),
        llm_provider=FakeProvider(),
        search_fn=fake_search_with_diagnostics,
    )

    output = format_human_output(result, include_debug=True)

    assert result["timing"]["embedding_ms"] == 11
    assert result["timing"]["qdrant_search_ms"] == 2
    assert result["timing"]["post_ranking_ms"] == 1
    assert "Timing:" in output
    assert "embedding_ms: 11" in output
    assert "query_embedding_cache_hit: True" in output


class FakeProvider:
    provider_name = "fake"
    model_name = "fake-model"

    def generate(
        self,
        messages: list[dict[str, str]],
        temperature: float,
        max_tokens: int,
    ) -> LLMResponse:
        assert messages
        return LLMResponse(
            content="Report it to the service desk. [1]",
            model="fake-model",
            prompt_tokens=10,
            completion_tokens=8,
            total_tokens=18,
        )


def fake_search_with_diagnostics(
    query: str,
    top_k: int,
    filters: SearchFilters,
    candidate_k: int,
    use_post_ranking: bool,
) -> SemanticSearchRun:
    assert query
    assert top_k == 1
    assert candidate_k == 1
    assert filters == SearchFilters()
    assert use_post_ranking is True
    return SemanticSearchRun(
        results=[
            SearchResult(
                rank=1,
                score=0.72,
                adjusted_score=0.81,
                candidate_rank=1,
                ranking_reasons=("internal_procedure_boost",),
                payload={
                    "chunk_id": "int_internal_security_escalation_matrix__p005__chunk001",
                    "doc_id": "int_internal_security_escalation_matrix",
                    "title": "Internal Security Escalation Matrix",
                    "source": "internal/internal_security_escalation_matrix.pdf",
                    "source_url": None,
                    "section": "Employee Instructions",
                    "page_start": 5,
                    "page_end": 6,
                    "topic": "security_escalation",
                    "confidentiality": "Internal",
                    "authority_rank": 1,
                    "text": "If you clicked a phishing link, report it to the service desk.",
                },
            )
        ],
        diagnostics=SemanticSearchDiagnostics(
            timing={
                "embedding_ms": 11,
                "qdrant_search_ms": 2,
                "post_ranking_ms": 1,
                "total_ms": 14,
            },
            query_embedding_cache={
                "enabled": True,
                "hit": True,
                "path": "data/cache/query_embeddings.sqlite",
                "query_hash": "abc123",
                "invalidated": False,
                "warning": None,
            },
        ),
    )
