"""Rolling timings of the stages of a frame."""

from __future__ import annotations

from collections import deque
from collections.abc import Iterator
from contextlib import contextmanager
from time import perf_counter

import numpy as np

# DESIGN section 15, in milliseconds.
BUDGET_MS = {"update": 3.0, "render": 6.0, "map": 2.0, "gpu": 3.0}


class Profiler:
    """Keeps the last ``window`` durations of each named stage."""

    def __init__(self, window: int = 240) -> None:
        self._window = window
        self._samples: dict[str, deque[float]] = {}

    def add(self, name: str, seconds: float) -> None:
        """Record one duration."""
        self._samples.setdefault(name, deque(maxlen=self._window)).append(seconds)

    @contextmanager
    def stage(self, name: str) -> Iterator[None]:
        """Time a ``with`` block."""
        start = perf_counter()
        try:
            yield
        finally:
            self.add(name, perf_counter() - start)

    def stats_ms(self, name: str) -> tuple[float, float]:
        """(median, 95th percentile) in milliseconds; zeros when nothing was recorded."""
        samples = self._samples.get(name)
        if not samples:
            return 0.0, 0.0
        median, p95 = np.percentile(np.asarray(samples) * 1000.0, (50, 95))
        return float(median), float(p95)

    @property
    def fps(self) -> float:
        """Average frame rate over the window, from the ``frame`` stage."""
        samples = self._samples.get("frame")
        return len(samples) / sum(samples) if samples else 0.0

    def report(self) -> list[str]:
        """One line per stage, with the budget where there is one."""
        lines = [f"fps {self.fps:5.1f}      median    p95  budget"]
        for name in self._samples:
            median, p95 = self.stats_ms(name)
            budget = f"{BUDGET_MS[name]:6.1f}" if name in BUDGET_MS else "     -"
            lines.append(f"{name:<12}{median:8.2f}{p95:7.2f}  {budget} ms")
        return lines
