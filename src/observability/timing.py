from __future__ import annotations

from contextlib import contextmanager
from time import perf_counter
from typing import Iterator


class StageTimer:
    """Collects simple millisecond timings for CLI diagnostics."""

    def __init__(self) -> None:
        self._started = perf_counter()
        self._durations: dict[str, int] = {}

    @contextmanager
    def stage(self, name: str) -> Iterator[None]:
        if not name:
            raise ValueError("Timing stage name is required")
        started = perf_counter()
        try:
            yield
        finally:
            self.add(name, _elapsed_ms(started))

    def add(self, name: str, duration_ms: int) -> None:
        if not name:
            raise ValueError("Timing stage name is required")
        self._durations[name] = self._durations.get(name, 0) + max(0, int(duration_ms))

    def set(self, name: str, duration_ms: int) -> None:
        if not name:
            raise ValueError("Timing stage name is required")
        self._durations[name] = max(0, int(duration_ms))

    def total_ms(self) -> int:
        return _elapsed_ms(self._started)

    def to_dict(self, include_total: bool = True) -> dict[str, int]:
        values = dict(self._durations)
        if include_total:
            values["total_ms"] = self.total_ms()
        return values


def _elapsed_ms(started: float) -> int:
    return int((perf_counter() - started) * 1000)
