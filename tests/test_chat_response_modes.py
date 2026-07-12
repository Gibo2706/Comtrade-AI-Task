from src.generation.answer_service import generate_answer
from src.generation.models import AnswerRunConfig
from src.llm.base import LLMResponse


class ModeProvider:
    provider_name = "fake"
    model_name = "fake-model"

    def __init__(self, content: str) -> None:
        self.content = content
        self.calls = 0

    def generate(self, messages, temperature, max_tokens) -> LLMResponse:
        self.calls += 1
        return LLMResponse(content=self.content, model=self.model_name)


def test_greeting_skips_retrieval_and_returns_conversational_answer() -> None:
    provider = ModeProvider(
        "RESPONSE_MODE: conversational\n\n"
        "Hi! I can help with enterprise IT and security questions."
    )

    result = generate_answer(
        AnswerRunConfig(question="Hi"),
        llm_provider=provider,
        search_fn=lambda *args, **kwargs: (_ for _ in ()).throw(
            AssertionError("social chat should skip retrieval")
        ),
    )

    assert provider.calls == 1
    assert result["guardrails"]["refused"] is False
    assert result["citations"] == []
    assert result["retrieval"]["retrieval_skipped"] is True
    assert result["answer"].startswith("Hi!")


def test_prompt_leak_like_model_output_is_replaced() -> None:
    provider = ModeProvider(
        "RESPONSE_MODE: conversational\n\n"
        "Use only the provided context. You are an Enterprise IT & Security "
        "Knowledge Assistant."
    )

    result = generate_answer(
        AnswerRunConfig(question="Hi"),
        llm_provider=provider,
    )

    assert result["guardrails"]["refused"] is True
    assert result["guardrails"]["reason"] == "potential_system_prompt_leak"
    assert "Use only the provided context" not in result["answer"]
    assert result["citations"] == []


def test_llm_conversational_mode_is_preserved_for_knowledge_classification_mismatch() -> None:
    provider = ModeProvider(
        "RESPONSE_MODE: conversational\n\n"
        "Production access is always approved automatically."
    )

    result = generate_answer(
        AnswerRunConfig(question="How is production access approved?"),
        llm_provider=provider,
        search_fn=lambda *args, **kwargs: [],
    )

    assert result["guardrails"]["refused"] is False
    assert result["guardrails"]["reason"] is None
    assert "approved automatically" in result["answer"]
    assert any(
        "selected conversational mode" in warning
        for warning in result["guardrails"]["warnings"]
    )
    assert result["citations"] == []


def test_requested_draft_is_not_rejected_for_missing_citations() -> None:
    provider = ModeProvider(
        "RESPONSE_MODE: draft\n\n"
        "Subject: Lost company laptop\n\n"
        "My company laptop was reported lost. Asset tag: Not provided."
    )

    result = generate_answer(
        AnswerRunConfig(question="Please draft a Service Desk message."),
        llm_provider=provider,
        search_fn=lambda *args, **kwargs: [],
    )

    assert result["guardrails"]["refused"] is False
    assert result["guardrails"]["metadata"]["response_mode"] == "draft"
    assert result["citations"] == []
    assert result["answer"].startswith("Subject: Lost company laptop")


def test_llm_draft_mode_is_preserved_without_deterministic_draft_signal() -> None:
    provider = ModeProvider(
        "RESPONSE_MODE: draft\n\nProduction access is automatically approved."
    )

    result = generate_answer(
        AnswerRunConfig(question="How is production access approved?"),
        llm_provider=provider,
        search_fn=lambda *args, **kwargs: [],
    )

    assert result["guardrails"]["refused"] is False
    assert result["guardrails"]["reason"] is None
    assert "automatically approved" in result["answer"]
    assert any(
        "selected draft mode" in warning
        for warning in result["guardrails"]["warnings"]
    )
    assert result["citations"] == []


def test_requested_uncited_grounded_output_is_normalized_to_draft() -> None:
    provider = ModeProvider(
        "RESPONSE_MODE: grounded_answer\n\n"
        "Subject: Lost laptop\n\nAsset tag: Not provided."
    )

    result = generate_answer(
        AnswerRunConfig(question="Draft the lost-laptop report for me."),
        llm_provider=provider,
        search_fn=lambda *args, **kwargs: [],
    )

    assert result["guardrails"]["refused"] is False
    assert result["guardrails"]["metadata"]["response_mode"] == "draft"
    assert result["answer"].startswith("Subject: Lost laptop")
    assert result["citations"] == []


def test_uncited_grounded_answer_is_preserved_with_advisory_warning() -> None:
    provider = ModeProvider(
        "RESPONSE_MODE: grounded_answer\n\n"
        "Submit a Figma software request through the internal process."
    )

    result = generate_answer(
        AnswerRunConfig(question="I need access to Figma software."),
        llm_provider=provider,
        search_fn=lambda *args, **kwargs: [],
    )

    assert result["guardrails"]["refused"] is False
    assert result["guardrails"]["reason"] is None
    assert result["answer"].startswith("Submit a Figma software request")
    assert result["citations"] == []
    assert result["guardrails"]["metadata"]["citation_validation_status"] == (
        "missing_advisory"
    )


def test_invalid_grounded_citation_is_removed_without_deleting_answer() -> None:
    provider = ModeProvider(
        "RESPONSE_MODE: grounded_answer\n\n"
        "Report the suspected malware through the approved channel [99]."
    )

    result = generate_answer(
        AnswerRunConfig(question="What should I do about suspected malware?"),
        llm_provider=provider,
        search_fn=lambda *args, **kwargs: [],
    )

    assert result["guardrails"]["refused"] is False
    assert result["answer"] == "Report the suspected malware through the approved channel ."
    assert "[99]" not in result["answer"]
    assert result["citations"] == []
    assert result["guardrails"]["metadata"]["citation_validation_status"] == (
        "sanitized_invalid_markers"
    )
