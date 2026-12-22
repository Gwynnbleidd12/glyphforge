"""The only things a scene is allowed to see."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from glyphforge.core.grid import Grid
from glyphforge.input.gestures import Gestures
from glyphforge.input.state import InputState


@dataclass
class UpdateContext:
    """Passed to ``Scene.setup`` and ``Scene.update``."""

    t: float  # simulated seconds
    dt: float  # always 1/60
    tick: int
    input: InputState
    gestures: Gestures
    grid: Grid
    rng: np.random.Generator  # simulation generator, seeded at start
    emit: Callable[..., None]  # ctx.emit("flinch", strength=0.8, pos=(x, y))


@dataclass
class RenderContext:
    """Passed to ``Scene.render``, which must not change scene state."""

    t: float  # simulated seconds, interpolated between ticks
    alpha: float  # 0 = previous tick, 1 = current tick
    grid: Grid
    rng: np.random.Generator  # visual noise only, seeded from (seed, tick)
