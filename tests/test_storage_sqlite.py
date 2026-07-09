from pathlib import Path

from src.storage.models import AskRunCreate, BusinessRequestCreate, FeedbackCreate
from src.storage.repositories import AppRepository


def test_sqlite_repository_initializes_and_stores_records(tmp_path: Path) -> None:
    repository = AppRepository(tmp_path / "app.sqlite")

    ask_run = repository.create_ask_run(
        AskRunCreate(
            question="What should I do if I clicked a phishing link?",
            answer="Report it. [1]",
            status="success",
            citations=[{"citation_id": 1}],
            used_citation_ids=[1],
            retrieval={"query_intent": {"query_type": "security_incident"}},
            timing={"total_ms": 20, "llm_ms": 10, "qdrant_search_ms": 2},
            llm_provider="fake",
            llm_model="fake-model",
            prompt_tokens=10,
            completion_tokens=8,
            total_tokens=18,
        )
    )
    feedback = repository.create_feedback(
        FeedbackCreate(
            ask_run_id=ask_run.id,
            rating="up",
            comment="Helpful answer with good citations.",
        )
    )
    request = repository.create_business_request(
        BusinessRequestCreate(
            request_type="software",
            requester_name="Bogdan",
            requester_email="bogdan@example.com",
            title="Request non-standard software: Figma",
            description="Need Figma for UI design work.",
            priority="normal",
            source_ask_run_id=ask_run.id,
            metadata={"software_name": "Figma"},
        )
    )

    stored_request = repository.get_business_request(request.id)
    stats = repository.get_stats()

    assert repository.healthcheck() is True
    assert repository.get_ask_run(ask_run.id).question.startswith("What should I do")
    assert feedback.rating == "up"
    assert stored_request is not None
    assert stored_request.metadata == {"software_name": "Figma"}
    assert stats.ask_runs_total == 1
    assert stats.feedback_total == 1
    assert stats.business_requests_total == 1
    assert stats.average_total_latency_ms == 20
    assert stats.average_llm_latency_ms == 10
    assert stats.average_qdrant_search_ms == 2
