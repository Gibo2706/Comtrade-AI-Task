from src.observability.timing import StageTimer


def test_stage_timer_records_named_stages_and_total() -> None:
    timer = StageTimer()

    with timer.stage("embedding_ms"):
        pass
    timer.set("qdrant_search_ms", 3)
    timer.add("qdrant_search_ms", 2)
    values = timer.to_dict()

    assert "embedding_ms" in values
    assert values["qdrant_search_ms"] == 5
    assert "total_ms" in values
    assert all(isinstance(value, int) for value in values.values())
