from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from src.config import DATA_ROOT


EVALUATION_ROOT = DATA_ROOT / "evaluation"
DEFAULT_QUESTIONS_PATH = EVALUATION_ROOT / "questions.jsonl"
ExpectedBehavior = Literal["answer", "refuse"]


@dataclass(frozen=True)
class EvaluationQuestion:
    id: str
    question: str
    category: str
    expected_behavior: ExpectedBehavior
    expected_sources: tuple[str, ...] = field(default_factory=tuple)
    supporting_sources: tuple[str, ...] = field(default_factory=tuple)
    must_include_terms: tuple[str, ...] = field(default_factory=tuple)
    must_not_include_terms: tuple[str, ...] = field(default_factory=tuple)
    notes: str | None = None


def load_questions(path: Path = DEFAULT_QUESTIONS_PATH, limit: int | None = None) -> list[EvaluationQuestion]:
    questions: list[EvaluationQuestion] = []
    seen_ids: set[str] = set()
    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if limit is not None and len(questions) >= limit:
                break
            if not line.strip():
                continue
            try:
                raw = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSON on line {line_number} in {path}") from exc
            question = _question_from_dict(raw, line_number)
            if question.id in seen_ids:
                raise ValueError(f"Duplicate evaluation question id: {question.id}")
            seen_ids.add(question.id)
            questions.append(question)
    return questions


def _question_from_dict(raw: dict[str, Any], line_number: int) -> EvaluationQuestion:
    expected_behavior = str(raw.get("expected_behavior") or "")
    if expected_behavior not in {"answer", "refuse"}:
        raise ValueError(
            f"Invalid expected_behavior on line {line_number}: {expected_behavior!r}"
        )
    question_id = str(raw.get("id") or "").strip()
    question_text = str(raw.get("question") or "").strip()
    category = str(raw.get("category") or "").strip()
    if not question_id or not question_text or not category:
        raise ValueError(f"Evaluation question on line {line_number} is missing id/question/category")
    return EvaluationQuestion(
        id=question_id,
        question=question_text,
        category=category,
        expected_behavior=expected_behavior,  # type: ignore[arg-type]
        expected_sources=tuple(_strings(raw.get("expected_sources", []))),
        supporting_sources=tuple(_strings(raw.get("supporting_sources", []))),
        must_include_terms=tuple(_strings(raw.get("must_include_terms", []))),
        must_not_include_terms=tuple(_strings(raw.get("must_not_include_terms", []))),
        notes=str(raw.get("notes")) if raw.get("notes") else None,
    )


def _strings(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item) for item in value if str(item).strip()]
