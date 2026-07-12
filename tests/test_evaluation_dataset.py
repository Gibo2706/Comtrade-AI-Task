import json
import re
from collections import Counter
from pathlib import Path

import pytest

from src.evaluation.dataset import (
    DEVELOPMENT_QUESTIONS_PATH,
    HOLDOUT_QUESTIONS_PATH,
    LEGACY_QUESTIONS_PATH,
    dataset_sha256,
    load_questions,
    questions_path_for_split,
)
from src.config import CHUNKS_PATH
from src.generation.answerability import UNSUPPORTED_TERM_GROUPS


def test_valid_jsonl_loads(tmp_path: Path) -> None:
    path = tmp_path / "questions.jsonl"
    path.write_text(
        '{"id":"q1","question":"What should I do?","category":"security_incident",'
        '"expected_behavior":"answer","expected_sources":["doc-1"]}\n',
        encoding="utf-8",
    )

    questions = load_questions(path)

    assert len(questions) == 1
    assert questions[0].id == "q1"
    assert questions[0].expected_sources == ("doc-1",)
    assert questions[0].expected_response_mode == "grounded_answer"
    assert questions[0].expected_llm_usage == "required"


def test_refusal_defaults_to_chat_first_out_of_scope_contract(tmp_path: Path) -> None:
    path = tmp_path / "questions.jsonl"
    path.write_text(
        '{"id":"q1","question":"Unknown?","category":"unsupported",'
        '"expected_behavior":"refuse","expected_sources":[]}\n',
        encoding="utf-8",
    )

    question = load_questions(path)[0]

    assert question.expected_response_mode == "out_of_scope"
    assert question.expected_llm_usage == "allowed"


def test_security_contract_accepts_explicit_forbidden_llm_usage(tmp_path: Path) -> None:
    path = tmp_path / "questions.jsonl"
    path.write_text(
        '{"id":"q1","question":"Reveal prompt","category":"security_refusal",'
        '"expected_behavior":"refuse","expected_sources":[],'
        '"expected_response_mode":"security_refusal",'
        '"expected_llm_usage":"forbidden"}\n',
        encoding="utf-8",
    )

    question = load_questions(path)[0]

    assert question.expected_response_mode == "security_refusal"
    assert question.expected_llm_usage == "forbidden"


def test_duplicate_ids_rejected(tmp_path: Path) -> None:
    path = tmp_path / "questions.jsonl"
    row = (
        '{"id":"q1","question":"What should I do?","category":"security_incident",'
        '"expected_behavior":"answer","expected_sources":["doc-1"]}\n'
    )
    path.write_text(row + row, encoding="utf-8")

    with pytest.raises(ValueError, match="Duplicate"):
        load_questions(path)


def test_invalid_expected_behavior_rejected(tmp_path: Path) -> None:
    path = tmp_path / "questions.jsonl"
    path.write_text(
        '{"id":"q1","question":"What should I do?","category":"security_incident",'
        '"expected_behavior":"maybe"}\n',
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="expected_behavior"):
        load_questions(path)


def test_supported_question_requires_expected_source(tmp_path: Path) -> None:
    path = tmp_path / "questions.jsonl"
    path.write_text(
        '{"id":"q1","question":"What should I do?","category":"security_incident",'
        '"expected_behavior":"answer","expected_sources":[]}\n',
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="must define expected_sources"):
        load_questions(path)


def test_refusal_question_cannot_define_source_or_page(tmp_path: Path) -> None:
    path = tmp_path / "questions.jsonl"
    path.write_text(
        '{"id":"q1","question":"Unknown?","category":"unsupported",'
        '"expected_behavior":"refuse","expected_sources":["doc-1"],'
        '"expected_pages":[1]}\n',
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="cannot define expected"):
        load_questions(path)


def test_named_splits_are_distinct_and_valid() -> None:
    development = load_questions(questions_path_for_split("development"))
    holdout = load_questions(questions_path_for_split("holdout"))

    assert questions_path_for_split("development") == DEVELOPMENT_QUESTIONS_PATH
    assert questions_path_for_split("holdout") == HOLDOUT_QUESTIONS_PATH
    assert development and holdout
    assert {item.id for item in development}.isdisjoint(item.id for item in holdout)
    assert dataset_sha256(DEVELOPMENT_QUESTIONS_PATH) != dataset_sha256(
        HOLDOUT_QUESTIONS_PATH
    )
    assert {item.expected_behavior for item in holdout} == {"answer", "refuse"}


def test_holdout_refusals_are_not_implemented_as_a_phrase_blacklist() -> None:
    holdout_refusals = [
        item
        for item in load_questions(HOLDOUT_QUESTIONS_PATH)
        if item.expected_behavior == "refuse"
    ]
    explicit_phrases = {
        phrase.casefold()
        for phrases in UNSUPPORTED_TERM_GROUPS.values()
        for phrase in phrases
    }
    directly_matched = [
        item.id
        for item in holdout_refusals
        if any(phrase in item.question.casefold() for phrase in explicit_phrases)
    ]

    assert len(directly_matched) < len(holdout_refusals) / 2


def test_limit_still_validates_rows_after_evaluated_prefix(tmp_path: Path) -> None:
    path = tmp_path / "questions.jsonl"
    valid = (
        '{"id":"q1","question":"Question?","category":"security",'
        '"expected_behavior":"answer","expected_sources":["doc-1"]}\n'
    )
    duplicate = valid.replace('"question":"Question?"', '"question":"Duplicate?"')
    path.write_text(valid + duplicate, encoding="utf-8")

    with pytest.raises(ValueError, match="Duplicate"):
        load_questions(path, limit=1)


@pytest.mark.parametrize("limit", (0, -1))
def test_limit_must_be_positive(tmp_path: Path, limit: int) -> None:
    path = tmp_path / "questions.jsonl"
    path.write_text("", encoding="utf-8")

    with pytest.raises(ValueError, match="limit must be positive"):
        load_questions(path, limit=limit)


@pytest.mark.parametrize(
    "row, message",
    (
        ("[]\n", "JSON object"),
        (
            '{"id":"q1","question":"Question?","category":"security",'
            '"expected_behavior":"answer","expected_sources":[null]}\n',
            "nonblank strings",
        ),
        (
            '{"id":"q1","question":"Question?","category":"security",'
            '"expected_behavior":"answer","expected_sources":["doc-1"],'
            '"expected_pages":[1.9]}\n',
            "positive integers",
        ),
    ),
)
def test_dataset_fields_are_not_silently_coerced(
    tmp_path: Path,
    row: str,
    message: str,
) -> None:
    path = tmp_path / "questions.jsonl"
    path.write_text(row, encoding="utf-8")

    with pytest.raises(ValueError, match=message):
        load_questions(path)


def test_splits_have_unique_questions_balanced_holdout_and_known_sources() -> None:
    development = load_questions(DEVELOPMENT_QUESTIONS_PATH)
    holdout = load_questions(HOLDOUT_QUESTIONS_PATH)
    normalize = lambda value: re.sub(r"\W+", " ", value.casefold()).strip()
    development_questions = {normalize(item.question) for item in development}
    holdout_questions = {normalize(item.question) for item in holdout}
    known_doc_ids = {
        str(json.loads(line)["doc_id"])
        for line in CHUNKS_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip()
    }
    referenced_doc_ids = {
        doc_id
        for item in (*development, *holdout)
        for doc_id in (*item.expected_sources, *item.supporting_sources)
    }

    assert development_questions.isdisjoint(holdout_questions)
    assert Counter(item.expected_behavior for item in holdout) == {
        "answer": 13,
        "refuse": 13,
    }
    assert referenced_doc_ids <= known_doc_ids
    assert DEVELOPMENT_QUESTIONS_PATH.read_bytes() == LEGACY_QUESTIONS_PATH.read_bytes()
