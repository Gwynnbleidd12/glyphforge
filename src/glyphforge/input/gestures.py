"""What the raw input means. Deterministic, computed once per tick."""

from __future__ import annotations

import math
from dataclasses import dataclass

from glyphforge.input.state import InputState


@dataclass(frozen=True)
class GestureConfig:
    """Thresholds, in scene units and seconds."""

    velocity_smoothing: float = 0.04  # time constant of the smoothed velocity
    approach_memory: float = 0.15  # how long a fast approach still counts at the click
    hard_speed: float = 6.0  # approach speed that gives strength 1
    soft_strength: float = 0.25  # strength of a click without any approach


@dataclass(frozen=True)
class Poke:
    """A press, reported in the tick it happens."""

    pos: tuple[float, float]
    strength: float  # soft_strength..1, from the approach speed
    button: str = "left"


class Gestures:
    """Gestures of the current tick. Scenes only read this."""

    def __init__(self, config: GestureConfig | None = None) -> None:
        self.config = config or GestureConfig()
        self.velocity: tuple[float, float] = (0.0, 0.0)  # smoothed, units per second
        self.speed: float = 0.0
        self.pokes: tuple[Poke, ...] = ()
        self._cursor: tuple[float, float] | None = None
        self._approach = 0.0

    def update(self, state: InputState, dt: float) -> None:
        """Advance by one tick. Called by the engine."""
        cfg = self.config
        raw = (0.0, 0.0)
        if state.cursor is not None and self._cursor is not None:
            raw = (
                (state.cursor[0] - self._cursor[0]) / dt,
                (state.cursor[1] - self._cursor[1]) / dt,
            )
        self._cursor = state.cursor

        k = 1.0 - math.exp(-dt / cfg.velocity_smoothing)
        vx, vy = self.velocity
        self.velocity = (vx + (raw[0] - vx) * k, vy + (raw[1] - vy) * k)
        self.speed = math.hypot(*self.velocity)

        # A hand slows down just before clicking, so remember the recent peak speed.
        self._approach = max(self.speed, self._approach * math.exp(-dt / cfg.approach_memory))
        strength = cfg.soft_strength + (1.0 - cfg.soft_strength) * min(
            1.0, self._approach / cfg.hard_speed
        )
        self.pokes = tuple(Poke((x, y), strength, button) for button, x, y in state.pressed)
