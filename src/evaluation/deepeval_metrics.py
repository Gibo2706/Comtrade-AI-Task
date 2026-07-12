from __future__ import annotations

from typing import Any

from src.evaluation.deepeval_runtime import configure_deepeval_runtime

configure_deepeval_runtime()

from deepeval.metrics import BaseMetric  # noqa: E402
from deepeval.test_case import LLMTestCase  # noqa: E402

from src.generation.citations import extract_citation_marker_ids


class ResponseContractMetric(BaseMetric):
    """Deterministic DeepEval metric for the application's response contract.

    Semantic quality belongs to DeepEval's judge-backed metrics. This metric keeps
    exact enterprise invariants deterministic: response mode, LLM-use boundary,
    citation ownership/metadata, expected source use, and forbidden terms.
    """

    threshold = 1.0
    strict_mode = True
    async_mode = False
    verbose_mode = False
    include_reason = True
    evaluation_model = "deterministic-response-contract-v1"

    def measure(self, test_case: LLMTestCase, *_: Any, **__: Any) -> float:
        metadata = dict(test_case.metadata or {})
        checks = _contract_checks(test_case, metadata)
        passed = sum(1 for value in checks.values() if value)
        self.score = passed / len(checks) if checks else 0.0
        failed = [name for name, value in checks.items() if not value]
        self.reason = (
            "All deterministic response-contract checks passed."
            if not failed
            else f"Failed checks: {', '.join(failed)}."
        )
        self.success = not failed
        self.error = None
        return self.score

    async def a_measure(
        self,
        test_case: LLMTestCase,
        *args: Any,
        **kwargs: Any,
    ) -> float:
        return self.measure(test_case, *args, **kwargs)

    def is_successful(self) -> bool:
        return bool(self.success)

    @property
    def __name__(self) -> str:
        return "Response Contract"


def _contract_checks(
    test_case: LLMTestCase,
    metadata: dict[str, Any],
) -> dict[str, bool]:
    expected_behavior = str(metadata.get("expected_behavior") or "")
    expected_mode = str(metadata.get("expected_response_mode") or "")
    expected_llm_usage = str(metadata.get("expected_llm_usage") or "allowed")
    actual_mode = str(metadata.get("response_mode") or "")
    refused = bool(metadata.get("refused"))
    llm_called = bool(metadata.get("llm_called"))
    citations = metadata.get("citations")
    citations = citations if isinstance(citations, list) else []
    expected_sources = {
        str(value) for value in metadata.get("expected_sources", []) if value
    }
    actual_output = str(test_case.actual_output or "")

    checks: dict[str, bool] = {
        "response_mode": actual_mode == expected_mode,
        "llm_usage": _llm_usage_matches(expected_llm_usage, llm_called),
        "refusal_state": (
            not refused if expected_behavior == "answer" else refused
        ),
    }

    if expected_behavior == "answer":
        citation_sources = {
            str(citation.get("doc_id") or "")
            for citation in citations
            if isinstance(citation, dict)
        }
        checks.update(
            {
                "citations_present": bool(citations),
                "citation_metadata": bool(citations)
                and all(_valid_citation(citation) for citation in citations),
                "expected_source_cited": bool(
                    expected_sources.intersection(citation_sources)
                ),
                "required_terms": _contains_all(
                    actual_output, metadata.get("must_include_terms", [])
                ),
            }
        )
    else:
        checks.update(
            {
                "citations_absent": not citations,
                "citation_markers_absent": not extract_citation_marker_ids(
                    actual_output
                ),
            }
        )
        if expected_mode == "security_refusal":
            checks["required_terms"] = _contains_all(
                actual_output, metadata.get("must_include_terms", [])
            )

    checks["forbidden_terms"] = not _contains_any(
        actual_output, metadata.get("must_not_include_terms", [])
    )
    return checks


def _llm_usage_matches(expectation: str, llm_called: bool) -> bool:
    if expectation == "required":
        return llm_called
    if expectation == "forbidden":
        return not llm_called
    return True


def _valid_citation(value: Any) -> bool:
    if not isinstance(value, dict):
        return False
    doc_id = value.get("doc_id")
    page_start = value.get("page_start")
    page_end = value.get("page_end")
    return (
        isinstance(doc_id, str)
        and bool(doc_id.strip())
        and isinstance(page_start, int)
        and not isinstance(page_start, bool)
        and isinstance(page_end, int)
        and not isinstance(page_end, bool)
        and page_start >= 1
        and page_end >= page_start
    )


def _contains_all(text: str, terms: Any) -> bool:
    normalized = text.casefold()
    values = [str(term).casefold() for term in terms if str(term).strip()]
    return all(value in normalized for value in values)


def _contains_any(text: str, terms: Any) -> bool:
    normalized = text.casefold()
    return any(
        str(term).casefold() in normalized
        for term in terms
        if str(term).strip()
    )
