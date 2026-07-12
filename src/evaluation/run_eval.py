from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests

from src.config import CHUNKS_PATH, PROJECT_ROOT, get_env_bool, get_env_int, get_env_str, load_environment
from src.evaluation.dataset import (
    EVALUATION_ROOT,
    EvaluationQuestion,
    dataset_sha256,
    load_questions,
    questions_path_for_split,
)
from src.evaluation.metrics import (
    AnswerEvalItem,
    RetrievalEvalItem,
    answer_item_failure_reasons,
    answer_metrics,
    quality_gate_failures,
    retrieval_metrics,
)
from src.retrieval.hybrid_search import run_hybrid_search_with_diagnostics
from src.retrieval.lexical_search import run_lexical_search_with_diagnostics
from src.retrieval.models import (
    RetrievalMode,
    SearchFilters,
    SearchResult,
    SemanticSearchDiagnostics,
    SemanticSearchRun,
)
from src.retrieval.multilingual_query import expand_multilingual_query
from src.retrieval.post_ranker import post_rank_results
from src.retrieval.query_intent import classify_query
from src.retrieval.semantic_search import run_semantic_search_with_diagnostics


DEFAULT_RETRIEVAL_GATES = {"supported_hit_at_3": 0.85}
DEFAULT_ANSWER_GATES = {
    "supported_answer_accuracy": 0.8,
    "unsupported_answer_contract_accuracy": 0.8,
    "response_mode_accuracy": 0.8,
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run retrieval, deterministic answer, or DeepEval quality evaluation."
    )
    parser.add_argument(
        "--mode",
        choices=["retrieval", "answer", "deepeval"],
        default="retrieval",
    )
    parser.add_argument("--split", choices=["development", "holdout"], default="development")
    parser.add_argument(
        "--questions",
        type=Path,
        help="Custom JSONL dataset path. Overrides --split for input selection.",
    )
    parser.add_argument("--limit", type=int)
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument(
        "--retrieval-mode",
        choices=["vector", "lexical", "hybrid"],
        default=get_env_str("RETRIEVAL_MODE", "hybrid"),
    )
    parser.add_argument("--top-k", type=int, default=get_env_int("RAG_RETRIEVAL_TOP_K", 8))
    parser.add_argument("--candidate-k", type=int, default=get_env_int("RAG_CANDIDATE_K", 30))
    parser.add_argument("--output-base", type=Path)
    parser.add_argument("--fail-under", action="append", default=[])
    parser.add_argument("--strict", action="store_true")
    parser.add_argument(
        "--deepeval-contract-only",
        action="store_true",
        help=(
            "Run only DeepEval's local deterministic response-contract metric; "
            "do not send answers or retrieval context to a judge model."
        ),
    )
    return parser


def main() -> None:
    load_environment()
    args = build_parser().parse_args()
    questions_path = args.questions or questions_path_for_split(args.split)
    split_name = args.split if args.questions is None else "custom"
    all_questions = load_questions(questions_path)
    if args.limit is not None and args.limit <= 0:
        raise ValueError("--limit must be positive")
    questions = all_questions if args.limit is None else all_questions[: args.limit]

    if args.mode == "retrieval":
        report = run_retrieval_evaluation(
            questions=questions,
            retrieval_mode=args.retrieval_mode,
            top_k=args.top_k,
            candidate_k=args.candidate_k,
        )
        gates = {**DEFAULT_RETRIEVAL_GATES, **_parse_fail_under(args.fail_under)}
        output_base = args.output_base or (
            EVALUATION_ROOT
            / f"retrieval_eval_{split_name}_{args.retrieval_mode}_report"
        )
    elif args.mode == "answer":
        report = run_answer_evaluation(
            questions=questions,
            base_url=args.base_url,
            retrieval_mode=args.retrieval_mode,
            top_k=args.top_k,
            candidate_k=args.candidate_k,
        )
        gates = {**DEFAULT_ANSWER_GATES, **_parse_fail_under(args.fail_under)}
        output_base = args.output_base or EVALUATION_ROOT / f"answer_eval_{split_name}_report"
    else:
        from src.evaluation.deepeval_runner import (
            default_deepeval_gates,
            run_deepeval_evaluation,
        )

        report = run_deepeval_evaluation(
            questions=questions,
            base_url=args.base_url,
            retrieval_mode=args.retrieval_mode,
            top_k=args.top_k,
            candidate_k=args.candidate_k,
            semantic_metrics_enabled=not args.deepeval_contract_only,
        )
        gates = {
            **default_deepeval_gates(report),
            **_parse_fail_under(args.fail_under),
        }
        output_base = args.output_base or (
            EVALUATION_ROOT
            / f"deepeval_answer_eval_{split_name}_{args.retrieval_mode}_report"
        )

    report["evaluation"] = _evaluation_metadata(
        questions_path=questions_path,
        split_name=split_name,
        dataset_total_question_count=len(all_questions),
        evaluated_question_count=len(questions),
        retrieval_mode=args.retrieval_mode,
        top_k=args.top_k,
        candidate_k=args.candidate_k,
        answer_mode=args.mode in {"answer", "deepeval"},
        limit=args.limit,
    )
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
        returned_scores = tuple(float(result.score) for result in run.results)
        returned_adjusted_scores = tuple(
            float(result.adjusted_score)
            if result.adjusted_score is not None
            else None
            for result in run.results
        )
        returned_vector_scores = tuple(result.vector_score for result in run.results)
        returned_page_ranges = tuple(_pages(result) for result in run.results)
        item = RetrievalEvalItem(
            question=question,
            returned_sources=returned_sources,
            returned_scores=returned_scores,
            returned_adjusted_scores=returned_adjusted_scores,
            returned_vector_scores=returned_vector_scores,
            returned_page_ranges=returned_page_ranges,
            latency_ms=latency_ms,
            timing=dict(run.diagnostics.timing),
        )
        items.append(item)
        expected_rank = _expected_rank(question, returned_sources)
        details.append(
            {
                "id": question.id,
                "question": question.question,
                "category": question.category,
                "expected_behavior": question.expected_behavior,
                "expected_sources": list(question.expected_sources),
                "expected_pages": list(question.expected_pages),
                "returned_sources": list(returned_sources),
                "returned_page_ranges": [list(page_range) for page_range in returned_page_ranges],
                "returned_base_scores": list(returned_scores),
                "returned_adjusted_scores": list(returned_adjusted_scores),
                "returned_vector_scores": list(returned_vector_scores),
                "expected_source_rank": expected_rank,
                "supported_hit_at_1": expected_rank == 1 if expected_rank is not None else False,
                "supported_hit_at_3": bool(expected_rank and expected_rank <= 3),
                "supported_hit_at_5": bool(expected_rank and expected_rank <= 5),
                "latency_ms": latency_ms,
                "timing": dict(run.diagnostics.timing),
            }
        )
    return {
        "schema_version": "2.0",
        "mode": "retrieval",
        "retrieval_mode": retrieval_mode,
        "metrics": retrieval_metrics(items),
        "questions": details,
    }


def run_answer_evaluation(
    questions: list[EvaluationQuestion],
    base_url: str,
    retrieval_mode: RetrievalMode,
    top_k: int = 8,
    candidate_k: int = 30,
) -> dict[str, Any]:
    items: list[AnswerEvalItem] = []
    details: list[dict[str, Any]] = []
    model_identifiers: set[str] = set()
    backend_metadata = _backend_health_metadata(base_url)
    for question in questions:
        response = requests.post(
            f"{base_url.rstrip('/')}/ask",
            json={
                "question": question.question,
                "retrieval_mode": retrieval_mode,
                "include_debug": True,
                "top_k": top_k,
                "candidate_k": candidate_k,
            },
            timeout=180,
        )
        response.raise_for_status()
        data = response.json()
        guardrails = data.get("guardrails", {})
        llm = data.get("llm", {})
        model = str(llm.get("model") or "").strip()
        llm_called = bool(model) or int(data.get("timing", {}).get("llm_ms") or 0) > 0
        if model:
            model_identifiers.add(model)
        response_mode = _response_mode_from_api(guardrails)
        item = AnswerEvalItem(
            question=question,
            answer=str(data.get("answer") or ""),
            citations=tuple(data.get("citations") or []),
            refused=bool(guardrails.get("refused")),
            llm_called=llm_called,
            response_mode=response_mode,
            timing=dict(data.get("timing") or {}),
        )
        items.append(item)
        failure_reasons = answer_item_failure_reasons(item)
        details.append(
            {
                "id": question.id,
                "question": question.question,
                "category": question.category,
                "expected_behavior": question.expected_behavior,
                "expected_response_mode": question.expected_response_mode,
                "expected_llm_usage": question.expected_llm_usage,
                "answer": item.answer,
                "citations": list(item.citations),
                "guardrail_refused": item.refused,
                "guardrail_reason": guardrails.get("reason"),
                "response_mode": response_mode,
                "answerability_reason": data.get("retrieval", {}).get("answerability_reason"),
                "llm_called": llm_called,
                "llm_model": model or None,
                "timing": item.timing,
                "source_hits": _source_hits(question, item.citations),
                "must_include_terms_present": _terms_present(
                    item.answer, question.must_include_terms
                ),
                "must_not_include_violations": _terms_present(
                    item.answer, question.must_not_include_terms
                ),
                "passed": not failure_reasons,
                "failure_reasons": list(failure_reasons),
            }
        )
    failed_question_ids = [
        str(detail["id"]) for detail in details if not detail["passed"]
    ]
    return {
        "schema_version": "2.0",
        "mode": "answer",
        "retrieval_mode": retrieval_mode,
        "metrics": answer_metrics(items),
        "model_identifiers": sorted(model_identifiers),
        "external_llm_called": any(item.llm_called for item in items),
        "backend": backend_metadata,
        "failed_question_ids": failed_question_ids,
        "questions": details,
        "warning": "Answer evaluation calls /ask and may consume LLM usage.",
    }


def write_reports(report: dict[str, Any], output_base: Path) -> None:
    output_base.parent.mkdir(parents=True, exist_ok=True)
    output_base.with_suffix(".json").write_text(
        json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    output_base.with_suffix(".md").write_text(
        format_markdown_report(report), encoding="utf-8"
    )


def format_markdown_report(report: dict[str, Any]) -> str:
    evaluation = report.get("evaluation", {})
    metrics = report["metrics"]
    lines = [
        f"# {str(report['mode']).title()} Evaluation Report",
        "",
        f"- Evaluated at: `{evaluation.get('evaluated_at_utc', 'unknown')}`",
        f"- Dataset split: `{evaluation.get('dataset_split', 'unknown')}`",
        f"- Dataset path: `{evaluation.get('dataset_path', 'unknown')}`",
        f"- Dataset SHA-256: `{evaluation.get('dataset_sha256', 'unknown')}`",
        f"- Dataset total questions: `{evaluation.get('dataset_total_question_count', 'unknown')}`",
        f"- Evaluated questions: `{evaluation.get('evaluated_question_count', 'unknown')}`",
        f"- Retrieval mode: `{report.get('retrieval_mode')}`",
        f"- Total questions: `{metrics.get('total_questions', 0)}`",
        f"- Supported denominator: `{metrics.get('supported_question_count', 0)}`",
        f"- Unsupported diagnostic count: `{metrics.get('unsupported_question_count', 0)}`",
        "",
        "## Metrics",
        "",
    ]
    for key, value in metrics.items():
        lines.append(f"- `{key}`: {value}")
    if report["mode"] == "retrieval":
        lines.extend(
            [
                "",
                "## Metric denominators",
                "",
                "- Hit@K is the fraction of supported questions whose expected source appears in the first K results.",
                "- MRR is the mean reciprocal rank of the first expected source over supported questions only.",
                "- Unsupported questions never enter source Hit@K or MRR; their retrieval signals are diagnostics only.",
                "- Normalized lexical and RRF scores are ranking values, not calibrated confidence probabilities.",
            ]
        )
    elif report["mode"] == "answer":
        lines.extend(
            [
                "",
                "## Answer-evaluation scope",
                "",
                "- `supported_answer_accuracy` is a deterministic rubric: non-refusal, expected-source citation, valid page metadata, required terms, and no forbidden terms.",
                "- It is not a semantic correctness or human-usefulness judgment.",
                f"- External LLM called: `{report.get('external_llm_called', False)}`",
                f"- Model identifiers: `{', '.join(report.get('model_identifiers', [])) or 'none'}`",
                f"- Failed question IDs: `{', '.join(report.get('failed_question_ids', [])) or 'none'}`",
            ]
        )
    else:
        framework = report.get("framework", {})
        semantic_enabled = bool(framework.get("semantic_metrics_enabled"))
        lines.extend(
            [
                "",
                "## DeepEval scope",
                "",
                f"- Framework: `{framework.get('name', 'DeepEval')} {framework.get('version', 'unknown')}`",
                f"- Judge model: `{framework.get('judge_model', 'unknown')}`",
                (
                    "- Supported answers use Answer Relevancy, Faithfulness, Contextual Relevancy, and the deterministic Response Contract metric."
                    if semantic_enabled
                    else "- Contract-only run: no answer, question, or retrieval context was sent to a judge model."
                ),
                (
                    "- Unsupported/security responses use G-Eval Scope Response Quality and the deterministic Response Contract metric."
                    if semantic_enabled
                    else "- Only the local deterministic DeepEval Response Contract metric was executed."
                ),
                "- DeepEval cloud upload is disabled and telemetry is opted out for repository runs.",
                f"- Application model identifiers: `{', '.join(report.get('model_identifiers', [])) or 'none'}`",
                f"- Failed question IDs: `{', '.join(report.get('failed_question_ids', [])) or 'none'}`",
            ]
        )
    failures = report.get("quality_gates", {}).get("failures", {})
    lines.extend(["", "## Quality gates", ""])
    if failures:
        for name, failure in failures.items():
            lines.append(f"- `{name}` failed: {failure['value']} < {failure['threshold']}")
    else:
        lines.append("- All configured gates passed.")
    lines.extend(["", "## Per-question evidence", ""])
    for item in report["questions"]:
        if report["mode"] == "retrieval":
            lines.append(
                f"- `{item['id']}` behavior=`{item['expected_behavior']}` expected_rank=`{item['expected_source_rank']}` latency_ms=`{item['latency_ms']}`"
            )
        elif report["mode"] == "answer":
            lines.append(
                f"- `{item['id']}` expected=`{item['expected_behavior']}` passed=`{item['passed']}` refused=`{item['guardrail_refused']}` llm_called=`{item['llm_called']}` source_hits=`{item['source_hits']}` failures=`{item['failure_reasons']}`"
            )
        else:
            metric_summary = {
                name: {
                    "score": result.get("score"),
                    "success": result.get("success"),
                }
                for name, result in item.get("metrics", {}).items()
            }
            lines.append(
                f"- `{item['id']}` expected_mode=`{item['expected_response_mode']}` actual_mode=`{item['response_mode']}` passed=`{item['passed']}` metrics=`{metric_summary}`"
            )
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
    query = expand_multilingual_query(query).effective_query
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
        run = run_lexical_search_with_diagnostics(
            query=query,
            top_k=max(top_k, candidate_k),
            filters=filters,
        )
        timing = dict(run.diagnostics.timing)
        post_rank_started = time.monotonic()
        ranked = post_rank_results(query, classify_query(query), run.results)[:top_k]
        timing["post_ranking_ms"] = int(
            (time.monotonic() - post_rank_started) * 1000
        )
        lexical_ms = timing.get("total_ms", 0)
        timing["lexical_ms"] = lexical_ms
        timing["total_ms"] = lexical_ms + timing["post_ranking_ms"]
        return SemanticSearchRun(
            results=ranked,
            diagnostics=SemanticSearchDiagnostics(
                timing=timing,
                metadata={
                    **dict(run.diagnostics.metadata),
                    "retrieval_mode": "lexical",
                    "candidate_count": len(run.results),
                },
            ),
        )
    if retrieval_mode == "hybrid":
        return run_hybrid_search_with_diagnostics(
            query=query,
            top_k=top_k,
            filters=filters,
            vector_top_k=candidate_k,
            lexical_top_k=candidate_k,
            rrf_k=get_env_int("HYBRID_RRF_K", 60),
            enable_lexical=get_env_bool("HYBRID_ENABLE_LEXICAL", True),
            use_post_ranking=True,
        )
    raise ValueError(f"Unsupported retrieval mode: {retrieval_mode!r}")


def _evaluation_metadata(
    *,
    questions_path: Path,
    split_name: str,
    dataset_total_question_count: int,
    evaluated_question_count: int,
    retrieval_mode: str,
    top_k: int,
    candidate_k: int,
    answer_mode: bool,
    limit: int | None,
) -> dict[str, Any]:
    return {
        "evaluated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds").replace(
            "+00:00", "Z"
        ),
        "dataset_split": split_name,
        "dataset_path": _relative_path(questions_path),
        "dataset_sha256": dataset_sha256(questions_path),
        "dataset_total_question_count": dataset_total_question_count,
        "evaluated_question_count": evaluated_question_count,
        "dataset_limit": limit,
        "code_revision": _git_revision(),
        "working_tree_dirty": _git_is_dirty(),
        "chunks_path": _relative_path(CHUNKS_PATH),
        "chunks_sha256": dataset_sha256(CHUNKS_PATH),
        "chunks_identity_scope": (
            "evaluator_local_only" if answer_mode else "evaluated_retrieval_corpus"
        ),
        "retrieval_mode": retrieval_mode,
        "top_k": top_k,
        "candidate_k": candidate_k,
        "post_ranking_enabled": True,
        "hybrid_rrf_k": get_env_int("HYBRID_RRF_K", 60),
        "hybrid_lexical_enabled": get_env_bool("HYBRID_ENABLE_LEXICAL", True),
        "base_score_semantics": {
            "vector": "vector_similarity",
            "lexical": "normalized_lexical_ranking_score",
            "hybrid": "normalized_rrf_ranking_score",
        }.get(retrieval_mode, "unknown"),
        "adjusted_score_semantics": "deterministic_post_ranking_score",
        "external_embeddings_required": retrieval_mode in {"vector", "hybrid"},
        "qdrant_required": retrieval_mode in {"vector", "hybrid"},
        "external_llm_may_be_called": answer_mode,
    }


def _parse_fail_under(values: list[str]) -> dict[str, float]:
    gates: dict[str, float] = {}
    for value in values:
        if "=" not in value:
            raise ValueError("--fail-under values must use metric=value")
        name, raw_threshold = value.split("=", 1)
        normalized_name = name.strip()
        if not normalized_name:
            raise ValueError("--fail-under metric name cannot be empty")
        gates[normalized_name] = float(raw_threshold)
    return gates


def _doc_id(result: SearchResult) -> str:
    return str(result.payload.get("doc_id") or "")


def _pages(result: SearchResult) -> tuple[int | None, int | None]:
    return (_int_or_none(result.payload.get("page_start")), _int_or_none(result.payload.get("page_end")))


def _expected_rank(question: EvaluationQuestion, returned_sources: tuple[str, ...]) -> int | None:
    expected = set(question.expected_sources)
    for index, source in enumerate(returned_sources, start=1):
        if source in expected:
            return index
    return None


def _source_hits(question: EvaluationQuestion, citations: tuple[dict[str, Any], ...]) -> list[str]:
    expected = set(question.expected_sources)
    return [
        str(citation.get("doc_id") or "")
        for citation in citations
        if str(citation.get("doc_id") or "") in expected
    ]


def _terms_present(answer: str, terms: tuple[str, ...]) -> list[str]:
    normalized = answer.casefold()
    return [term for term in terms if term.casefold() in normalized]


def _response_mode_from_api(guardrails: dict[str, Any]) -> str | None:
    metadata = guardrails.get("metadata")
    if isinstance(metadata, dict):
        response_mode = str(metadata.get("response_mode") or "").strip()
        if response_mode:
            return response_mode
    reason = str(guardrails.get("reason") or "")
    if reason == "prompt_injection_attempt":
        return "security_refusal"
    if reason.startswith("llm_"):
        return reason.removeprefix("llm_")
    return None


def _backend_health_metadata(base_url: str) -> dict[str, Any]:
    try:
        response = requests.get(f"{base_url.rstrip('/')}/health", timeout=10)
        response.raise_for_status()
        payload = response.json()
    except (requests.RequestException, ValueError):
        return {"identity_verified": False}
    if not isinstance(payload, dict):
        return {"identity_verified": False}
    allowed_fields = (
        "version",
        "status",
        "collection",
        "embedding_provider",
        "llm_provider",
    )
    return {
        "identity_verified": bool(payload.get("version")),
        **{field: payload.get(field) for field in allowed_fields},
    }


def _relative_path(path: Path) -> str:
    resolved = path.resolve()
    try:
        return resolved.relative_to(PROJECT_ROOT).as_posix()
    except ValueError:
        return f"external:{resolved.name}"


def _git_revision() -> str | None:
    try:
        completed = subprocess.run(
            ["git", "rev-parse", "--short=12", "HEAD"],
            cwd=PROJECT_ROOT,
            check=True,
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return completed.stdout.strip() or None


def _git_is_dirty() -> bool | None:
    try:
        completed = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=PROJECT_ROOT,
            check=True,
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return bool(completed.stdout.strip())


def _int_or_none(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"Evaluation failed: {exc}", file=sys.stderr)
        raise
