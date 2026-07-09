from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.config import DATA_ROOT, get_env_int, load_environment
from src.retrieval.models import SearchFilters, SearchResult
from src.retrieval.query_intent import classify_query
from src.retrieval.semantic_search import run_semantic_search


RETRIEVAL_REPORT_ROOT = DATA_ROOT / "retrieval"


@dataclass(frozen=True)
class SmokeTestCase:
    name: str
    query: str
    expected_strong_sources: tuple[str, ...]
    supporting_sources: tuple[str, ...] = ()


SMOKE_TESTS: tuple[SmokeTestCase, ...] = (
    SmokeTestCase(
        name="phishing_clicked_link",
        query="What should I do if I clicked a phishing link?",
        expected_strong_sources=("int_internal_security_escalation_matrix",),
        supporting_sources=("pub_cisa_phishing_guidance",),
    ),
    SmokeTestCase(
        name="non_standard_software_request",
        query="How do I request non-standard software?",
        expected_strong_sources=("int_internal_software_request_process",),
        supporting_sources=("pub_new_hampshire_non_standard_software_request_procedure",),
    ),
    SmokeTestCase(
        name="admin_access_approval",
        query="Who approves admin access to production systems?",
        expected_strong_sources=("int_internal_access_request_process",),
        supporting_sources=("pub_trinity_user_access_management_policy",),
    ),
    SmokeTestCase(
        name="p1_p2_incidents",
        query="What are P1 and P2 incidents?",
        expected_strong_sources=("int_internal_it_service_catalog",),
        supporting_sources=("pub_eu_oots_service_desk_sla",),
    ),
    SmokeTestCase(
        name="stolen_laptop",
        query="What should I do if my laptop is stolen?",
        expected_strong_sources=("int_internal_security_escalation_matrix",),
    ),
    SmokeTestCase(
        name="confidential_data_classification",
        query="How is confidential data classified?",
        expected_strong_sources=("pub_lshtm_data_classification_policy",),
    ),
    SmokeTestCase(
        name="lost_mfa_device",
        query="What should I do if I lost my MFA device?",
        expected_strong_sources=(
            "int_internal_it_service_catalog",
            "int_internal_security_escalation_matrix",
        ),
        supporting_sources=("pub_nist_sp_800_63b4",),
    ),
)


def run_smoke_tests(
    top_k: int = 8,
    candidate_k: int = 30,
    report_root: Path = RETRIEVAL_REPORT_ROOT,
) -> dict[str, Any]:
    load_environment()
    started_at = _utc_now()
    test_results = [
        _run_case(case=case, top_k=top_k, candidate_k=candidate_k)
        for case in SMOKE_TESTS
    ]
    report = _build_report(
        test_results=test_results,
        top_k=top_k,
        candidate_k=candidate_k,
        started_at=started_at,
        finished_at=_utc_now(),
    )
    write_smoke_reports(report, report_root)
    return report


def write_smoke_reports(report: dict[str, Any], report_root: Path = RETRIEVAL_REPORT_ROOT) -> None:
    report_root.mkdir(parents=True, exist_ok=True)
    (report_root / "smoke_test_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    (report_root / "smoke_test_report.md").write_text(
        render_markdown_report(report),
        encoding="utf-8",
    )


def render_markdown_report(report: dict[str, Any]) -> str:
    summary = report["summary"]
    lines = [
        "# Retrieval Smoke Test Report",
        "",
        f"- total_tests: `{summary['total_tests']}`",
        f"- expected_source_in_top_1_count: `{summary['expected_source_in_top_1_count']}`",
        f"- expected_source_in_top_3_count: `{summary['expected_source_in_top_3_count']}`",
        f"- expected_source_in_top_1_rate: `{summary['expected_source_in_top_1_rate']}`",
        f"- expected_source_in_top_3_rate: `{summary['expected_source_in_top_3_rate']}`",
        f"- failed_tests: `{len(summary['failed_tests'])}`",
        f"- top_k: `{report['top_k']}`",
        f"- candidate_k: `{report['candidate_k']}`",
        f"- started_at: `{report['started_at']}`",
        f"- finished_at: `{report['finished_at']}`",
        "",
        "## Tests",
        "",
    ]

    for result in report["tests"]:
        status = "PASS" if result["expected_source_in_top_3"] else "FAIL"
        lines.extend(
            [
                f"### {result['name']} - {status}",
                "",
                f"- query: {result['query']}",
                f"- query_type: `{result['query_intent']['query_type']}`",
                f"- expected_strong_sources: `{', '.join(result['expected_strong_sources'])}`",
                f"- expected_source_rank: `{result.get('expected_source_rank') or 'not found'}`",
                f"- expected_source_in_top_1: `{result['expected_source_in_top_1']}`",
                f"- expected_source_in_top_3: `{result['expected_source_in_top_3']}`",
            ]
        )
        if result.get("error"):
            lines.append(f"- error: `{result['error']}`")
        top_result = result.get("top_result")
        if top_result:
            lines.append(
                f"- top_result: `{top_result['doc_id']}` / `{top_result['chunk_id']}` "
                f"adjusted={top_result['adjusted_score']}"
            )
        lines.extend(["", "Top results:", ""])
        for item in result["top_results"]:
            lines.append(
                f"- {item['rank']}. `{item['doc_id']}` | `{item['title']}` | "
                f"vector={item['score']:.4f} | adjusted={item.get('adjusted_score')}"
            )
        lines.append("")

    return "\n".join(lines)


def build_parser(default_top_k: int, default_candidate_k: int) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run retrieval smoke tests against Qdrant.")
    parser.add_argument("--top-k", type=int, default=default_top_k)
    parser.add_argument("--candidate-k", type=int, default=default_candidate_k)
    parser.add_argument("--report-root", type=Path, default=RETRIEVAL_REPORT_ROOT)
    return parser


def main() -> None:
    load_environment()
    parser = build_parser(
        default_top_k=get_env_int("TOP_K", 8),
        default_candidate_k=get_env_int("CANDIDATE_K", 30),
    )
    args = parser.parse_args()

    try:
        report = run_smoke_tests(
            top_k=args.top_k,
            candidate_k=args.candidate_k,
            report_root=args.report_root,
        )
    except Exception as exc:
        print(f"Retrieval smoke tests failed: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc

    summary = report["summary"]
    print("Retrieval smoke tests complete")
    print(f"Total tests: {summary['total_tests']}")
    print(f"Expected source in top 1: {summary['expected_source_in_top_1_count']}")
    print(f"Expected source in top 3: {summary['expected_source_in_top_3_count']}")
    print(f"Reports written to: {args.report_root}")


def _run_case(case: SmokeTestCase, top_k: int, candidate_k: int) -> dict[str, Any]:
    intent = classify_query(case.query)
    try:
        results = run_semantic_search(
            case.query,
            top_k=top_k,
            filters=SearchFilters(),
            candidate_k=candidate_k,
            use_post_ranking=True,
        )
        expected_rank = _first_expected_rank(results, case.expected_strong_sources)
        return {
            "name": case.name,
            "query": case.query,
            "query_intent": _intent_to_dict(intent),
            "expected_strong_sources": list(case.expected_strong_sources),
            "supporting_sources": list(case.supporting_sources),
            "expected_source_rank": expected_rank,
            "expected_source_in_top_1": expected_rank == 1,
            "expected_source_in_top_3": expected_rank is not None and expected_rank <= 3,
            "top_result": _result_summary(results[0]) if results else None,
            "top_results": [_result_summary(result) for result in results],
            "error": None,
        }
    except Exception as exc:
        return {
            "name": case.name,
            "query": case.query,
            "query_intent": _intent_to_dict(intent),
            "expected_strong_sources": list(case.expected_strong_sources),
            "supporting_sources": list(case.supporting_sources),
            "expected_source_rank": None,
            "expected_source_in_top_1": False,
            "expected_source_in_top_3": False,
            "top_result": None,
            "top_results": [],
            "error": str(exc),
        }


def _build_report(
    test_results: list[dict[str, Any]],
    top_k: int,
    candidate_k: int,
    started_at: str,
    finished_at: str,
) -> dict[str, Any]:
    total_tests = len(test_results)
    top_1_count = sum(1 for result in test_results if result["expected_source_in_top_1"])
    top_3_count = sum(1 for result in test_results if result["expected_source_in_top_3"])
    failed_tests = [
        result["name"] for result in test_results if not result["expected_source_in_top_3"]
    ]
    return {
        "summary": {
            "total_tests": total_tests,
            "expected_source_in_top_1_count": top_1_count,
            "expected_source_in_top_3_count": top_3_count,
            "expected_source_in_top_1_rate": _rate(top_1_count, total_tests),
            "expected_source_in_top_3_rate": _rate(top_3_count, total_tests),
            "failed_tests": failed_tests,
        },
        "top_k": top_k,
        "candidate_k": candidate_k,
        "started_at": started_at,
        "finished_at": finished_at,
        "tests": test_results,
    }


def _first_expected_rank(
    results: list[SearchResult],
    expected_sources: tuple[str, ...],
) -> int | None:
    for result in results:
        if result.payload.get("doc_id") in expected_sources:
            return result.rank
    return None


def _result_summary(result: SearchResult) -> dict[str, Any]:
    payload = result.payload
    return {
        "rank": result.rank,
        "score": result.score,
        "adjusted_score": result.adjusted_score,
        "ranking_reasons": list(result.ranking_reasons),
        "chunk_id": payload.get("chunk_id"),
        "doc_id": payload.get("doc_id"),
        "title": payload.get("title"),
        "source": payload.get("source"),
        "section": payload.get("section"),
        "page_start": payload.get("page_start"),
        "page_end": payload.get("page_end"),
        "topic": payload.get("topic"),
        "confidentiality": payload.get("confidentiality"),
        "authority_rank": payload.get("authority_rank"),
    }


def _intent_to_dict(intent: Any) -> dict[str, Any]:
    return {
        "query_type": intent.query_type,
        "detected_topics": list(intent.detected_topics),
        "prefer_internal": intent.prefer_internal,
        "is_procedural": intent.is_procedural,
        "is_request_or_approval": intent.is_request_or_approval,
        "is_incident_or_security_action": intent.is_incident_or_security_action,
    }


def _rate(count: int, total: int) -> float:
    if total == 0:
        return 0.0
    return round(count / total, 4)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


if __name__ == "__main__":
    main()
