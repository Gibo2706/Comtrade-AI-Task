import json
import sys
from pathlib import Path
from typing import Any

import pytest

from src.evaluation.dataset import EvaluationQuestion, dataset_sha256
from src.evaluation import run_eval


def test_parser_accepts_named_splits_and_custom_question_paths() -> None:
    holdout = run_eval.build_parser().parse_args(["--split", "holdout"])
    custom = run_eval.build_parser().parse_args(
        ["--questions", "custom.jsonl"]
    )

    assert holdout.split == "holdout"
    assert custom.questions == Path("custom.jsonl")


def test_parser_accepts_deepeval_mode() -> None:
    args = run_eval.build_parser().parse_args(["--mode", "deepeval"])

    assert args.mode == "deepeval"


def test_parser_accepts_deepeval_contract_only_mode() -> None:
    args = run_eval.build_parser().parse_args(
        ["--mode", "deepeval", "--deepeval-contract-only"]
    )

    assert args.deepeval_contract_only is True


def test_custom_dataset_report_records_deterministic_provenance(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    questions_path = _write_questions(tmp_path / "custom.jsonl")
    output_base = tmp_path / "custom-report"
    monkeypatch.setattr(
        run_eval,
        "run_retrieval_evaluation",
        lambda **_: _retrieval_report(hit_at_3=1.0),
    )
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "run_eval",
            "--mode",
            "retrieval",
            "--questions",
            str(questions_path),
            "--retrieval-mode",
            "lexical",
            "--output-base",
            str(output_base),
        ],
    )

    run_eval.main()

    report = json.loads(output_base.with_suffix(".json").read_text(encoding="utf-8"))
    evaluation = report["evaluation"]
    assert evaluation["dataset_split"] == "custom"
    assert evaluation["dataset_path"] == "external:custom.jsonl"
    assert evaluation["dataset_sha256"] == dataset_sha256(questions_path)
    assert evaluation["dataset_total_question_count"] == 1
    assert evaluation["evaluated_question_count"] == 1
    assert evaluation["chunks_identity_scope"] == "evaluated_retrieval_corpus"
    assert evaluation["base_score_semantics"] == "normalized_lexical_ranking_score"


def test_named_split_uses_split_specific_filename_and_strict_exit(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    questions_path = _write_questions(tmp_path / "holdout.jsonl")
    monkeypatch.setattr(run_eval, "EVALUATION_ROOT", tmp_path)
    monkeypatch.setattr(run_eval, "questions_path_for_split", lambda _: questions_path)
    monkeypatch.setattr(
        run_eval,
        "run_retrieval_evaluation",
        lambda **_: _retrieval_report(hit_at_3=0.5),
    )
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "run_eval",
            "--mode",
            "retrieval",
            "--split",
            "holdout",
            "--retrieval-mode",
            "lexical",
            "--strict",
        ],
    )

    with pytest.raises(SystemExit) as exc_info:
        run_eval.main()

    report_path = tmp_path / "retrieval_eval_holdout_lexical_report.json"
    assert exc_info.value.code == 2
    assert report_path.exists()
    assert json.loads(report_path.read_text(encoding="utf-8"))["evaluation"][
        "dataset_split"
    ] == "holdout"


def test_answer_evaluation_sends_retrieval_limits_and_records_backend_identity(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[dict[str, Any]] = []

    def fake_get(url: str, timeout: int) -> _FakeResponse:
        assert url == "http://api.test/health"
        assert timeout == 10
        return _FakeResponse(
            {
                "version": "1.0.0",
                "status": "ok",
                "collection": "enterprise_knowledge",
                "embedding_provider": "openai",
                "llm_provider": "openai_compatible",
            }
        )

    def fake_post(url: str, json: dict[str, Any], timeout: int) -> _FakeResponse:
        calls.append({"url": url, "json": json, "timeout": timeout})
        return _FakeResponse(
            {
                "answer": "Use MFA and report it. [1]",
                "citations": [
                    {
                        "doc_id": "doc-a",
                        "page_start": 1,
                        "page_end": 1,
                    }
                ],
                "guardrails": {
                    "refused": False,
                    "reason": None,
                    "metadata": {"response_mode": "grounded_answer"},
                },
                "retrieval": {},
                "timing": {"llm_ms": 5, "total_ms": 10},
                "llm": {"model": "test-model"},
            }
        )

    monkeypatch.setattr(run_eval.requests, "get", fake_get)
    monkeypatch.setattr(run_eval.requests, "post", fake_post)
    question = EvaluationQuestion(
        id="q1",
        question="How do I reset MFA?",
        category="mfa",
        expected_behavior="answer",
        expected_sources=("doc-a",),
        must_include_terms=("MFA",),
    )

    report = run_eval.run_answer_evaluation(
        questions=[question],
        base_url="http://api.test",
        retrieval_mode="lexical",
        top_k=4,
        candidate_k=12,
    )

    assert calls[0]["json"]["top_k"] == 4
    assert calls[0]["json"]["candidate_k"] == 12
    assert report["backend"]["identity_verified"] is True
    assert report["model_identifiers"] == ["test-model"]
    assert report["failed_question_ids"] == []
    assert report["questions"][0]["passed"] is True


class _FakeResponse:
    def __init__(self, payload: dict[str, Any]) -> None:
        self._payload = payload

    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict[str, Any]:
        return self._payload


def _write_questions(path: Path) -> Path:
    path.write_text(
        '{"id":"q1","question":"Question?","category":"security",'
        '"expected_behavior":"answer","expected_sources":["doc-a"]}\n',
        encoding="utf-8",
    )
    return path


def _retrieval_report(hit_at_3: float) -> dict[str, Any]:
    return {
        "schema_version": "2.0",
        "mode": "retrieval",
        "retrieval_mode": "lexical",
        "metrics": {
            "total_questions": 1,
            "supported_question_count": 1,
            "unsupported_question_count": 0,
            "supported_hit_at_3": hit_at_3,
        },
        "questions": [],
    }
