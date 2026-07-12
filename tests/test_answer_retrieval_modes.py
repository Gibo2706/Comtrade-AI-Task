from src.generation.answer_service import prepare_answer_run
from src.generation.models import AnswerRunConfig


def test_configured_lexical_answer_path_returns_diagnostics_without_external_services() -> None:
    prepared = prepare_answer_run(
        AnswerRunConfig(
            question="How do I request Figma?",
            retrieval_mode="lexical",
            top_k=3,
            candidate_k=10,
        )
    )

    assert prepared.retrieved_results
    assert prepared.retrieval_metadata["retrieval_mode"] == "lexical"
    assert prepared.retrieval_metadata["vector_candidate_count"] == 0
    assert "lexical_index_cache" in prepared.retrieval_metadata
    assert all(
        result.retrieval_source == "lexical"
        for result in prepared.retrieved_results
    )
