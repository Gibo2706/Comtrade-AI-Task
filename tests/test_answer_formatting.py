from src.generation.answer import format_human_output, generate_answer
from src.generation.models import AnswerRunConfig
from src.llm.base import LLMResponse
from src.retrieval.models import SearchFilters, SearchResult


def test_answer_generation_prunes_unused_citations_in_result_and_human_output() -> None:
    config = AnswerRunConfig(
        question="Who approves admin access to production systems?",
        top_k=3,
        candidate_k=3,
        max_chunks=3,
    )

    result = generate_answer(
        config,
        llm_provider=FakeProvider("Use the approved workflow [1]. Security reviews it [3]."),
        search_fn=fake_search,
    )
    output = format_human_output(result)

    assert [citation["citation_id"] for citation in result["citations"]] == [1, 3]
    assert result["used_citation_ids"] == [1, 3]
    assert result["unused_context_citation_ids"] == [2]
    assert "[1] Internal Access Request Process" in output
    assert "[2] Internal Access Request Process" not in output
    assert "[3] Internal Access Request Process" in output


def test_refused_answer_formats_sources_as_insufficient() -> None:
    config = AnswerRunConfig(
        question="What is the company car policy?",
        top_k=1,
        candidate_k=1,
        max_chunks=1,
        debug=True,
    )

    result = generate_answer(
        config,
        llm_provider=FakeProvider("This should not be called [1]."),
        search_fn=fake_low_score_search,
    )
    output = format_human_output(result, include_debug=True)

    assert result["citations"] == []
    assert result["guardrails"]["refused"] is True
    assert "Sources:\nNo sufficient sources found." in output
    assert "[1] Internal Access Request Process - pages" not in output
    assert "Nearest retrieved chunks, not sufficient for answering:" in output


def test_refused_json_result_keeps_retrieval_but_empties_citations() -> None:
    config = AnswerRunConfig(
        question="What is the company car policy?",
        top_k=1,
        candidate_k=1,
        max_chunks=1,
        debug=True,
    )

    result = generate_answer(
        config,
        llm_provider=FakeProvider("This should not be called [1]."),
        search_fn=fake_low_score_search,
    )

    assert result["citations"] == []
    assert result["guardrails"]["refused"] is True
    assert result["guardrails"]["reason"] == "unsupported_business_domain"
    assert result["retrieval"]["selected_context_chunk_count"] == 1
    assert result["retrieval"]["retrieved_chunks"][0]["chunk_id"]
    assert result["retrieval"]["answerability_supported"] is False


def test_unsupported_business_question_refuses_with_no_citations_before_llm() -> None:
    config = AnswerRunConfig(
        question="How can I get a company car here?",
        top_k=1,
        candidate_k=1,
        max_chunks=1,
        debug=True,
    )

    result = generate_answer(
        config,
        llm_provider=FailingProvider(),
        search_fn=fake_high_score_unrelated_search,
    )

    assert result["answer"] == (
        "I do not have enough information in the available knowledge base to answer that reliably."
    )
    assert result["citations"] == []
    assert result["used_citation_ids"] == []
    assert result["guardrails"]["refused"] is True
    assert result["guardrails"]["reason"] == "unsupported_business_domain"
    assert result["guardrails"]["metadata"]["answerability_query_domain_terms"] == [
        "company car"
    ]
    assert "[1]" not in result["answer"]
    assert result["llm"]["prompt_tokens"] is None


class FakeProvider:
    provider_name = "fake"
    model_name = "fake-model"

    def __init__(self, content: str) -> None:
        self.content = content

    def generate(
        self,
        messages: list[dict[str, str]],
        temperature: float,
        max_tokens: int,
    ) -> LLMResponse:
        assert messages
        return LLMResponse(
            content=self.content,
            model="fake-model",
            prompt_tokens=10,
            completion_tokens=8,
            total_tokens=18,
        )


class FailingProvider:
    provider_name = "fake"
    model_name = "fake-model"

    def generate(
        self,
        messages: list[dict[str, str]],
        temperature: float,
        max_tokens: int,
    ) -> LLMResponse:
        raise AssertionError("LLM should not be called for unsupported questions")


def fake_search(
    query: str,
    top_k: int,
    filters: SearchFilters,
    candidate_k: int,
    use_post_ranking: bool,
) -> list[SearchResult]:
    assert query
    assert top_k == 3
    assert candidate_k == 3
    assert filters == SearchFilters()
    assert use_post_ranking is True
    return [_result(index, score=0.80 - index * 0.01) for index in range(1, 4)]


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
    return [_result(1, score=0.10, adjusted_score=0.20)]


def fake_high_score_unrelated_search(
    query: str,
    top_k: int,
    filters: SearchFilters,
    candidate_k: int,
    use_post_ranking: bool,
) -> list[SearchResult]:
    assert query
    assert filters == SearchFilters()
    assert use_post_ranking is True
    return [
        SearchResult(
            rank=1,
            score=0.82,
            adjusted_score=0.87,
            candidate_rank=1,
            ranking_reasons=("semantic_match",),
            payload={
                "chunk_id": "pub_nist_sp_800_46r2__p001__chunk001",
                "doc_id": "pub_nist_sp_800_46r2",
                "title": "NIST Telework and Remote Access Security",
                "source": "public/nist_sp_800_46r2.pdf",
                "source_url": None,
                "section": "Remote Access",
                "page_start": 1,
                "page_end": 1,
                "topic": "remote_access",
                "confidentiality": "Public",
                "authority_rank": 5,
                "text": (
                    "Remote access users should protect laptops and VPN connections "
                    "while teleworking."
                ),
            },
        )
    ]


def _result(
    index: int,
    score: float,
    adjusted_score: float | None = None,
) -> SearchResult:
    return SearchResult(
        rank=index,
        score=score,
        adjusted_score=adjusted_score if adjusted_score is not None else score + 0.05,
        candidate_rank=index,
        ranking_reasons=("topic_match_boost",),
        payload={
            "chunk_id": f"int_internal_access_request_process__p{index:03d}__chunk001",
            "doc_id": f"int_internal_access_request_process_{index}",
            "title": "Internal Access Request Process",
            "source": "internal/internal_access_request_process.pdf",
            "source_url": None,
            "section": f"Section {index}",
            "page_start": index,
            "page_end": index,
            "topic": "access_request",
            "confidentiality": "Internal",
            "authority_rank": 1,
            "text": f"Access request approval context {index}.",
        },
    )
