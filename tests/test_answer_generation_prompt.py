from src.generation.answer import build_messages, generate_answer
from src.generation.models import AnswerRunConfig
from src.llm.base import LLMResponse
from src.retrieval.models import SearchFilters, SearchResult


def test_rag_prompt_includes_context_and_grounding_instruction() -> None:
    messages = build_messages("What should I do?", "[1]\nText:\nUse the help desk.")
    joined = "\n".join(message["content"] for message in messages)

    assert "Use only the provided context for a grounded_answer." in joined
    assert "RESPONSE_MODE: conversational" in joined
    assert 'Do not start with labels like "Short answer:"' in joined
    assert "[1]\nText:\nUse the help desk." in joined
    assert "What should I do?" in joined


def test_answer_generation_runs_with_mocked_llm_provider() -> None:
    config = AnswerRunConfig(
        question="What should I do if I clicked a phishing link?",
        top_k=1,
        candidate_k=1,
        max_chunks=1,
    )

    result = generate_answer(config, llm_provider=FakeProvider(), search_fn=fake_search)

    assert result["answer"] == "Report it to the service desk. [1]"
    assert result["citations"][0]["citation_id"] == 1
    assert result["citations"][0]["chunk_id"] == "int_internal_security_escalation_matrix__p005__chunk001"
    assert result["guardrails"]["refused"] is False
    assert result["llm"]["model"] == "fake-model"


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
        assert temperature == 0.1
        assert max_tokens == 700
        return LLMResponse(
            content="Report it to the service desk. [1]",
            model="fake-model",
            prompt_tokens=10,
            completion_tokens=8,
            total_tokens=18,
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
    return [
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
                "section": "8. Example Employee Instructions",
                "page_start": 5,
                "page_end": 6,
                "topic": "security_escalation",
                "confidentiality": "Internal",
                "authority_rank": 1,
                "text": "If you clicked a phishing link, report it to the service desk.",
            },
        )
    ]
