"""Fixed 60 Hz stepping, independent of any window and of the frame rate."""

from __future__ import annotations

from typing import Any, NamedTuple

import numpy as np

from glyphforge.core.config import DT, MAX_TICKS_PER_FRAME
from glyphforge.core.context import RenderContext, UpdateContext
from glyphforge.core.frame import Shading
from glyphforge.core.grid import Grid
from glyphforge.input.gestures import Gestures
from glyphforge.input.state import InputSource, InputState
from glyphforge.react.buffers import CellBuffer
from glyphforge.scene.scene import Scene

_EVENT_HISTORY = 64


class Event(NamedTuple):
    """Something a scene announced with ``ctx.emit``."""

    tick: int
    name: str
    data: dict[str, Any]


class Simulation:
    """One running scene: its state, its clock and its input source."""

    def __init__(
        self,
        scene: Scene,
        grid: Grid,
        source: InputSource,
        seed: int | None = None,
        state: dict[str, Any] | None = None,
    ) -> None:
        self.scene = scene
        self.grid = grid
        self.source = source
        self.seed = scene.seed if seed is None else seed
        self.gestures = Gestures()
        self.tick_count = 0
        self.events: list[Event] = []  # most recent last
        self._rng = np.random.default_rng(self.seed)
        self._accumulator = 0.0
        scene.setup(self._context(InputState()))
        if state is not None:
            scene.load_state(state)

    @property
    def alpha(self) -> float:
        """How far real time is between the previous tick (0) and the current one (1)."""
        return min(1.0, self._accumulator / DT)

    def tick(self) -> None:
        """Advance by exactly one tick."""
        self.tick_count += 1
        state = self.source.take(self.tick_count)
        self.gestures.update(state, DT)
        self.scene.update(self._context(state))

    def advance(self, elapsed: float) -> int:
        """Run the ticks that ``elapsed`` real seconds ask for; returns how many ran.

        At most 5 run per call. After a longer stall the missing time is dropped.
        """
        self._accumulator += max(0.0, elapsed)
        due = int(self._accumulator / DT)
        self._accumulator -= due * DT
        due = min(due, MAX_TICKS_PER_FRAME)
        for _ in range(due):
            self.tick()
        return due

    def render(self, alpha: float | None = None) -> Shading:
        """Ask the scene to draw itself. Changes nothing in the simulation."""
        alpha = self.alpha if alpha is None else alpha
        return self.scene.render(
            RenderContext(
                t=max(0.0, (self.tick_count - 1 + alpha) * DT),
                alpha=alpha,
                grid=self.grid,
                rng=np.random.default_rng((self.seed, self.tick_count)),
            )
        )

    def resize(self, grid: Grid) -> None:
        """Switch to a new grid; the scene's cell buffers follow."""
        self.grid = grid
        for value in vars(self.scene).values():
            if isinstance(value, CellBuffer):
                value.resize(grid)
        self.scene.on_resize(grid)

    def _context(self, state: InputState) -> UpdateContext:
        return UpdateContext(
            t=self.tick_count * DT,
            dt=DT,
            tick=self.tick_count,
            input=state,
            gestures=self.gestures,
            grid=self.grid,
            rng=self._rng,
            emit=self._emit,
        )

    def _emit(self, name: str, **data: Any) -> None:
        self.events.append(Event(self.tick_count, name, data))
        del self.events[:-_EVENT_HISTORY]
        self.scene.on_event(name, data)
