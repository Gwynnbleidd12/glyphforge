"""How long the GPU works on each pass."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager

import moderngl

_AGE = 4  # frames until a result is read, so that nobody waits for the GPU


class GpuTimer:
    """Timer queries around named passes. Off by default; then it does nothing."""

    def __init__(self, ctx: moderngl.Context) -> None:
        self._ctx = ctx
        self._free: list[moderngl.Query] = []
        self._frames: list[list[tuple[str, moderngl.Query]]] = []
        self.report: Callable[[str, float], None] | None = None  # (name, seconds)

    def begin(self) -> None:
        """Start a frame and hand out the results of an old one."""
        if self.report is None and not self._frames:
            return
        self._frames.append([])
        while len(self._frames) > _AGE:
            total = 0.0
            for name, query in self._frames.pop(0):
                seconds = query.elapsed * 1e-9
                total += seconds
                if self.report is not None:
                    self.report(name, seconds)
                self._free.append(query)
            if total and self.report is not None:
                self.report("gpu total", total)
        if self.report is None:
            self._frames.clear()

    @contextmanager
    def stage(self, name: str) -> Iterator[None]:
        """Measure everything drawn inside the ``with`` block. Blocks must not overlap."""
        if self.report is None or not self._frames:
            yield
            return
        query = self._free.pop() if self._free else self._ctx.query(time=True)
        with query:
            yield
        self._frames[-1].append((name, query))
