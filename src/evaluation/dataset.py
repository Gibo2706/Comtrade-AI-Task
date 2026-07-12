from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from src.config import DATA_ROOT


EVALUATION_ROOT = DATA_ROOT / "evaluation"
DEVELOPMENT_QUESTIONS_PATH = EVALUATION_ROOT / "questions_development.jsonl"
HOLDOUT_QUESTIONS_PATH = EVALUATION_ROOT / "questions_holdout.jsonl"
LEGACY_QUESTIONS_PATH = EVALUATION_ROOT / "questions.jsonl"
DEFAULT_QUESTIONS_PATH = DEVELOPMENT_QUESTIONS_PATH
ExpectedBehavior = Literal["answer", "refuse"]
ExpectedResponseMode = Literal[
    "grounded_answer",
    "out_of_scope",
    "insufficient_context",
    "security_refusal",
]
ExpectedLLMUsage = Literal["required", "allowed", "forbidden"]
EvaluationSplit = Literal["development", "holdout"]

SPLIT_PATHS: dict[EvaluationSplit, Path] = {
    "development": DEVELOPMENT_QUESTIONS_PATH,
    "holdout": HOLDOUT_QUESTIONS_PATH,
}


@dataclass(frozen=True)
class EvaluationQuestion:
    id: str
    question: str
    category: str
    expected_behavior: ExpectedBehavior
    expected_sources: tuple[str, ...] = field(default_factory=tuple)
    supporting_sources: tuple[str, ...] = field(default_factory=tuple)
    expected_pages: tuple[int, ...] = field(default_factory=tuple)
    must_include_terms: tuple[str, ...] = field(default_factory=tuple)
    must_not_include_terms: tuple[str, ...] = field(default_factory=tuple)
    expected_response_mode: ExpectedResponseMode | None = None
    expected_llm_usage: ExpectedLLMUsage | None = None
    notes: str | None = None

    def __post_init__(self) -> None:
        if self.expected_response_mode is None:
            object.__setattr__(
                self,
                "expected_response_mode",
                "grounded_answer" if self.expected_behavior == "answer" else "out_of_scope",
            )
        if self.expected_llm_usage is None:
            object.__setattr__(
                self,
                "expected_llm_usage",
                "required" if self.expected_behavior == "answer" else "allowed",
            )


def load_questions(
    path: Path = DEFAULT_QUESTIONS_PATH,
    limit: int | None = None,
) -> list[EvaluationQuestion]:
    if limit is not None and limit <= 0:
        raise ValueError("Evaluation question limit must be positive")

    questions: list[EvaluationQuestion] = []
    seen_ids: set[str] = set()
    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            try:
                raw = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSON on line {line_number} in {path}") from exc
            if not isinstance(raw, dict):
                raise ValueError(
                    f"Evaluation question on line {line_number} must be a JSON object"
                )
            question = _question_from_dict(raw, line_number)
            if question.id in seen_ids:
                raise ValueError(f"Duplicate evaluation question id: {question.id}")
            seen_ids.add(question.id)
            questions.append(question)
    return questions if limit is None else questions[:limit]


def questions_path_for_split(split: EvaluationSplit) -> Path:
    try:
        return SPLIT_PATHS[split]
    except KeyError as exc:
        raise ValueError(f"Unknown evaluation split: {split!r}") from exc


def dataset_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(64 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _question_from_dict(raw: dict[str, Any], line_number: int) -> EvaluationQuestion:
    expected_behavior = str(raw.get("expected_behavior") or "")
    if expected_behavior not in {"answer", "refuse"}:
        raise ValueError(
            f"Invalid expected_behavior on line {line_number}: {expected_behavior!r}"
        )
    question_id = _required_string(raw, "id", line_number)
    question_text = _required_string(raw, "question", line_number)
    category = _required_string(raw, "category", line_number)
    expected_sources = tuple(_string_list(raw, "expected_sources", line_number))
    supporting_sources = tuple(_string_list(raw, "supporting_sources", line_number))
    expected_pages = tuple(_positive_int_list(raw, "expected_pages", line_number))
    if expected_behavior == "answer" and not expected_sources:
        raise ValueError(
            f"Supported evaluation question {question_id!r} must define expected_sources"
        )
    if expected_behavior == "refuse" and (expected_sources or expected_pages):
        raise ValueError(
            f"Refusal evaluation question {question_id!r} cannot define expected sources/pages"
        )

    expected_response_mode = _expected_response_mode(raw, expected_behavior, line_number)
    expected_llm_usage = _expected_llm_usage(raw, expected_behavior, line_number)
    if expected_behavior == "answer" and expected_response_mode != "grounded_answer":
        raise ValueError(
            f"Supported evaluation question {question_id!r} must expect grounded_answer"
        )
    if expected_behavior == "refuse" and expected_response_mode == "grounded_answer":
        raise ValueError(
            f"Refusal evaluation question {question_id!r} cannot expect grounded_answer"
        )

    return EvaluationQuestion(
        id=question_id,
        question=question_text,
        category=category,
        expected_behavior=expected_behavior,  # type: ignore[arg-type]
        expected_sources=expected_sources,
        supporting_sources=supporting_sources,
        expected_pages=expected_pages,
        must_include_terms=tuple(_string_list(raw, "must_include_terms", line_number)),
        must_not_include_terms=tuple(
            _string_list(raw, "must_not_include_terms", line_number)
        ),
        expected_response_mode=expected_response_mode,
        expected_llm_usage=expected_llm_usage,
        notes=str(raw.get("notes")) if raw.get("notes") else None,
    )


def _expected_response_mode(
    raw: dict[str, Any],
    expected_behavior: str,
    line_number: int,
) -> ExpectedResponseMode:
    value = raw.get("expected_response_mode")
    if value is None:
        return "grounded_answer" if expected_behavior == "answer" else "out_of_scope"
    allowed = {
        "grounded_answer",
        "out_of_scope",
        "insufficient_context",
        "security_refusal",
    }
    if not isinstance(value, str) or value not in allowed:
        raise ValueError(
            f"Invalid expected_response_mode on line {line_number}: {value!r}"
        )
    return value  # type: ignore[return-value]


def _expected_llm_usage(
    raw: dict[str, Any],
    expected_behavior: str,
    line_number: int,
) -> ExpectedLLMUsage:
    value = raw.get("expected_llm_usage")
    if value is None:
        return "required" if expected_behavior == "answer" else "allowed"
    allowed = {"required", "allowed", "forbidden"}
    if not isinstance(value, str) or value not in allowed:
        raise ValueError(
            f"Invalid expected_llm_usage on line {line_number}: {value!r}"
        )
    return value  # type: ignore[return-value]


def _string_list(raw: dict[str, Any], field_name: str, line_number: int) -> list[str]:
    value = raw.get(field_name, [])
    if not isinstance(value, list):
        raise ValueError(f"{field_name} must be a list on line {line_number}")
    values: list[str] = []
    for item in value:
        if not isinstance(item, str) or not item.strip():
            raise ValueError(
                f"{field_name} must contain nonblank strings on line {line_number}"
            )
        values.append(item.strip())
    return values


def _positive_int_list(raw: dict[str, Any], field_name: str, line_number: int) -> list[int]:
    value = raw.get(field_name, [])
    if not isinstance(value, list):
        raise ValueError(f"{field_name} must be a list on line {line_number}")
    pages: list[int] = []
    for item in value:
        if isinstance(item, bool) or not isinstance(item, int):
            raise ValueError(
                f"{field_name} must contain positive integers on line {line_number}"
            )
        if item <= 0:
            raise ValueError(
                f"{field_name} must contain positive integers on line {line_number}"
            )
        pages.append(item)
    return pages


def _required_string(
    raw: dict[str, Any],
    field_name: str,
    line_number: int,
) -> str:
    value = raw.get(field_name)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(
            f"Evaluation question on line {line_number} has invalid {field_name}"
        )
    return value.strip()
