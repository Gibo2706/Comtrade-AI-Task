from pathlib import Path

import pytest

from src.evaluation.dataset import load_questions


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


def test_duplicate_ids_rejected(tmp_path: Path) -> None:
    path = tmp_path / "questions.jsonl"
    row = (
        '{"id":"q1","question":"What should I do?","category":"security_incident",'
        '"expected_behavior":"answer"}\n'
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
