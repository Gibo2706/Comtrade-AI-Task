from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

import requests

from src.config import get_env_bool, get_env_int, get_env_str, load_environment
from src.evaluation.dataset import DEFAULT_QUESTIONS_PATH, EVALUATION_ROOT, EvaluationQuestion, load_questions
from src.evaluation.metrics import (
    AnswerEvalItem,
    RetrievalEvalItem,
    answer_metrics,
    quality_gate_failures,
    retrieval_metrics,
)
from src.retrieval.hybrid_search import run_hybrid_search_with_diagnostics
from src.retrieval.lexical_search import run_lexical_search_with_diagnostics
from src.retrieval.models import RetrievalMode, SearchFilters, SearchResult, SemanticSearchRun
from src.retrieval.semantic_search import run_semantic_search_with_diagnostics


DEFAULT_RETRIEVAL_GATES = {"expected_source_hit_at_3": 0.85}
DEFAULT_ANSWER_GATES = {
    "expected_refusal_accuracy": 0.8,
    "unsupported_refusal_accuracy": 0.8,
    "citation_presence_rate": 0.8,
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run deterministic quality evaluation.")
    parser.add_argument("--mode", choices=["retrieval", "answer"], default="retrieval")
    parser.add_argument("--questions", type=Path, default=DEFAULT_QUESTIONS_PATH)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument(
        "--retrieval-mode",
        choices=["vector", "lexical", "hybrid"],
        default=get_env_str("RETRIEVAL_MODE", "hybrid"),
    )
    parser.add_argument("--top-k", type=int, default=get_env_int("RAG_RETRIEVAL_TOP_K", 8))
    parser.add_argument("--candidate-k", type=int, default=get_env_int("RAG_CANDIDATE_K", 30))
    parser.add_argument("--fail-under", action="append", default=[])
    parser.add_argument("--strict", action="store_true")
    return parser


def main() -> None:
    load_environment()
    parser = build_parser()
    args = parser.parse_args()
    questions = load_questions(args.questions, limit=args.limit)

    if args.mode == "retrieval":
        report = run_retrieval_evaluation(
            questions=questions,
            retrieval_mode=args.retrieval_mode,  # type: ignore[arg-type]
            top_k=args.top_k,
            candidate_k=args.candidate_k,
        )
        gates = {**DEFAULT_RETRIEVAL_GATES, **_parse_fail_under(args.fail_under)}
        output_base = EVALUATION_ROOT / "retrieval_eval_report"
    else:
        report = run_answer_evaluation(
            questions=questions,
            base_url=args.base_url,
            retrieval_mode=args.retrieval_mode,  # type: ignore[arg-type]
        )
        gates = {**DEFAULT_ANSWER_GATES, **_parse_fail_under(args.fail_under)}
        output_base = EVALUATION_ROOT / "answer_eval_report"

    failures = quality_gate_failures(report["metrics"], gates)
    report["quality_gates"] = {"thresholds": gates, "failures": failures}
    write_reports(report, output_base)
    print(format_report_summary(report, output_base))
    if failures and args.strict:
        raise SystemExit(2)


def run_retrieval_evaluation(
    questions: list[EvaluationQuestion],
    retrieval_mode: RetrievalMode,
    top_k: int,
    candidate_k: int,
) -> dict[str, Any]:
    items: list[RetrievalEvalItem] = []
    details: list[dict[str, Any]] = []
    for question in questions:
        started = time.monotonic()
        run = _run_retrieval(question.question, retrieval_mode, top_k, candidate_k)
        latency_ms = int((time.monotonic() - started) * 1000)
        returned_sources = tuple(_doc_id(result) for result in run.results)
        returned_scores = tuple(_score(result) for result in run.results)
        item = RetrievalEvalItem(
            question=question,
            returned_sources=returned_sources,
            returned_scores=returned_scores,
            latency_ms=latency_ms,
            timing=dict(run.diagnostics.timing),
        )
        items.append(item)
        details.append(
            {
                "id": question.id,
                "question": question.question,
                "expected_behavior": question.expected_behavior,
                "expected_sources": list(question.expected_sources),
                "returned_sources": list(returned_sources),
                "returned_scores": list(returned_scores),
                "timing": dict(run.diagnostics.timing),
            }
        )
    return {
        "mode": "retrieval",
        "retrieval_mode": retrieval_mode,
        "metrics": retrieval_metrics(items),
        "questions": details,
    }


def run_answer_evaluation(
    questions: list[EvaluationQuestion],
    base_url: str,
    retrieval_mode: RetrievalMode,
) -> dict[str, Any]:
    items: list[AnswerEvalItem] = []
    details: list[dict[str, Any]] = []
    for question in questions:
        response = requests.post(
            f"{base_url.rstrip('/')}/ask",
            json={"question": question.question, "retrieval_mode": retrieval_mode},
            timeout=180,
        )
        response.raise_for_status()
        data = response.json()
        guardrails = data.get("guardrails", {})
        item = AnswerEvalItem(
            question=question,
            answer=str(data.get("answer") or ""),
            citations=tuple(data.get("citations") or []),
            refused=bool(guardrails.get("refused")),
            timing=dict(data.get("timing") or {}),
        )
        items.append(item)
        details.append(
            {
                "id": question.id,
                "question": question.question,
                "expected_behavior": question.expected_behavior,
                "answer": item.answer,
                "citations": list(item.citations),
                "guardrail_refused": item.refused,
                "timing": item.timing,
                "source_hits": _source_hits(question, item.citations),
            }
        )
    return {
        "mode": "answer",
        "retrieval_mode": retrieval_mode,
        "base_url": base_url,
        "metrics": answer_metrics(items),
        "questions": details,
        "warning": "Answer evaluation calls /ask and may consume LLM usage.",
    }


def write_reports(report: dict[str, Any], output_base: Path) -> None:
    output_base.parent.mkdir(parents=True, exist_ok=True)
    json_path = output_base.with_suffix(".json")
    md_path = output_base.with_suffix(".md")
    json_path.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    md_path.write_text(format_markdown_report(report), encoding="utf-8")


def format_markdown_report(report: dict[str, Any]) -> str:
    lines = [
        f"# {str(report['mode']).title()} Evaluation Report",
        "",
        f"- Retrieval mode: `{report.get('retrieval_mode')}`",
        f"- Total questions: `{report['metrics'].get('total_questions', 0)}`",
        "",
        "## Metrics",
        "",
    ]
    for key, value in report["metrics"].items():
        lines.append(f"- `{key}`: {value}")
    if report["mode"] == "retrieval":
        lines.extend(
            [
                "",
                "## No-Answer Caveat",
                "",
                (
                    "- Retrieval-only metrics validate source ranking, but they cannot "
                    "prove no-answer behavior, LLM bypass, or citation leakage. Use "
                    "`--mode answer` for unsupported-question refusal checks."
                ),
            ]
        )
    failures = report.get("quality_gates", {}).get("failures", {})
    lines.extend(["", "## Quality Gates", ""])
    if failures:
        for name, failure in failures.items():
            lines.append(
                f"- `{name}` failed: {failure['value']} < {failure['threshold']}"
            )
    else:
        lines.append("- All configured gates passed.")
    lines.extend(["", "## Questions", ""])
    for item in report["questions"]:
        lines.append(f"- `{item['id']}` {item['question']}")
    return "\n".join(lines).rstrip() + "\n"


def format_report_summary(report: dict[str, Any], output_base: Path) -> str:
    failures = report.get("quality_gates", {}).get("failures", {})
    status = "passed" if not failures else "completed with gate warnings"
    return (
        f"{report['mode']} evaluation {status}. "
        f"Wrote {output_base.with_suffix('.json')} and {output_base.with_suffix('.md')}"
    )


def _run_retrieval(
    query: str,
    retrieval_mode: RetrievalMode,
    top_k: int,
    candidate_k: int,
) -> SemanticSearchRun:
    filters = SearchFilters()
    if retrieval_mode == "vector":
        return run_semantic_search_with_diagnostics(
            query=query,
            top_k=top_k,
            filters=filters,
            candidate_k=candidate_k,
            use_post_ranking=True,
        )
    if retrieval_mode == "lexical":
        return run_lexical_search_with_diagnostics(
            query=query,
            top_k=max(top_k, candidate_k),
            filters=filters,
        )
    if retrieval_mode == "hybrid":
        return run_hybrid_search_with_diagnostics(
            query=query,
            top_k=top_k,
            filters=filters,
            vector_top_k=get_env_int("HYBRID_VECTOR_TOP_K", 30),
            lexical_top_k=get_env_int("HYBRID_LEXICAL_TOP_K", 30),
            rrf_k=get_env_int("HYBRID_RRF_K", 60),
            enable_lexical=get_env_bool("HYBRID_ENABLE_LEXICAL", True),
            use_post_ranking=True,
        )
    raise ValueError(f"Unsupported retrieval mode: {retrieval_mode!r}")


def _parse_fail_under(values: list[str]) -> dict[str, float]:
    gates: dict[str, float] = {}
    for value in values:
        if "=" not in value:
            raise ValueError("--fail-under values must use metric=value")
        name, raw_threshold = value.split("=", 1)
        gates[name.strip()] = float(raw_threshold)
    return gates


def _doc_id(result: SearchResult) -> str:
    return str(result.payload.get("doc_id") or "")


def _score(result: SearchResult) -> float:
    if result.adjusted_score is not None:
        return float(result.adjusted_score)
    return float(result.score)


def _source_hits(question: EvaluationQuestion, citations: tuple[dict[str, Any], ...]) -> list[str]:
    expected = set(question.expected_sources)
    return [
        str(citation.get("doc_id") or "")
        for citation in citations
        if str(citation.get("doc_id") or "") in expected
    ]


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"Evaluation failed: {exc}", file=sys.stderr)
        raise
