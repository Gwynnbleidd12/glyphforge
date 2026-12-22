"""What the raw input means. Deterministic, computed once per tick."""

from __future__ import annotations

import math
from dataclasses import dataclass

from glyphforge.input.state import InputState

Point = tuple[float, float]


@dataclass(frozen=True)
class GestureConfig:
    """Every threshold, in scene units and seconds."""

    velocity_smoothing: float = 0.04  # time constant of the smoothed velocity
    approach_memory: float = 0.15  # how long a fast approach still counts at the click
    hard_speed: float = 6.0  # approach speed that gives a poke strength 1
    soft_strength: float = 0.25  # strength of a click without any approach

    hold_delay: float = 0.2  # a press shorter than this is only a poke
    drag_distance: float = 0.05  # moving further than this while pressed is a drag

    shake_speed: float = 1.5  # slower strokes never count as shaking
    shake_step: float = 0.3  # how much each reversal adds
    shake_decay: float = 1.6  # how much is lost per second
    shake_memory: float = 0.2  # a pause longer than this ends the stroke

    still_distance: float = 0.003  # smaller movements are hand tremor


@dataclass(frozen=True)
class Poke:
    """A press, reported in the tick the button goes down."""

    pos: Point
    strength: float  # soft_strength..1, from the approach speed
    button: str = "left"


@dataclass(frozen=True)
class Hold:
    """A button kept down in place."""

    pos: Point
    duration: float  # seconds since the press
    button: str = "left"


@dataclass(frozen=True)
class Drag:
    """The cursor moving with a button down."""

    start: Point  # where the button went down
    pos: Point
    delta: Point  # movement in this tick; the deltas of a drag add up to pos - start
    just_started: bool = False
    just_ended: bool = False  # true in the last tick, when the button went up
    button: str = "left"


class Gestures:
    """Gestures of the current tick. Scenes only read this."""

    def __init__(self, config: GestureConfig | None = None) -> None:
        self.config = config or GestureConfig()
        self.velocity: Point = (0.0, 0.0)  # smoothed, units per second
        self.speed: float = 0.0
        self.pokes: tuple[Poke, ...] = ()
        self.hold: Hold | None = None
        self.drag: Drag | None = None
        self.shake: float = 0.0  # 0..1
        self.stillness: float = 0.0  # seconds the cursor has not moved
        self.idle: float = 0.0  # seconds without any input at all
        self._cursor: Point | None = None
        self._approach = 0.0
        self._press: tuple[str, Point] | None = None  # button and position being tracked
        self._press_time = 0.0
        self._stroke: Point | None = None  # direction of the current stroke
        self._slow_time = 0.0
        self._anchor: Point | None = None  # where the cursor came to rest

    def near(self, pos: Point, radius: float) -> float:
        """1 with the cursor at ``pos``, falling to 0 at ``radius`` and outside the window."""
        if self._cursor is None:
            return 0.0
        return max(0.0, 1.0 - math.dist(self._cursor, pos) / radius)

    def update(self, state: InputState, dt: float) -> None:
        """Advance by one tick. Called by the engine."""
        self._update_motion(state, dt)
        self._update_pokes(state, dt)
        self._update_press(state, dt)
        self._update_shake(dt)
        self._update_rest(state, dt)

    def _update_motion(self, state: InputState, dt: float) -> None:
        raw = (0.0, 0.0)
        if state.cursor is not None and self._cursor is not None:
            raw = (
                (state.cursor[0] - self._cursor[0]) / dt,
                (state.cursor[1] - self._cursor[1]) / dt,
            )
        self._cursor = state.cursor
        k = 1.0 - math.exp(-dt / self.config.velocity_smoothing)
        vx, vy = self.velocity
        self.velocity = (vx + (raw[0] - vx) * k, vy + (raw[1] - vy) * k)
        self.speed = math.hypot(*self.velocity)

    def _update_pokes(self, state: InputState, dt: float) -> None:
        cfg = self.config
        # A hand slows down just before clicking, so remember the recent peak speed.
        self._approach = max(self.speed, self._approach * math.exp(-dt / cfg.approach_memory))
        strength = cfg.soft_strength + (1.0 - cfg.soft_strength) * min(
            1.0, self._approach / cfg.hard_speed
        )
        self.pokes = tuple(Poke((x, y), strength, button) for button, x, y in state.pressed)

    def _update_press(self, state: InputState, dt: float) -> None:
        cfg = self.config
        drag = self.drag if self.drag and not self.drag.just_ended else None
        self.drag, self.hold = None, None

        if self._press is not None:
            button, start = self._press
            self._press_time += dt
            let_go = next(((x, y) for b, x, y in state.released if b == button), None)
            ended = let_go is not None or button not in state.buttons
            before = drag.pos if drag else start
            pos = let_go or state.cursor or before
            if drag or math.dist(start, pos) > cfg.drag_distance:
                self.drag = Drag(
                    start=start,
                    pos=pos,
                    delta=(pos[0] - before[0], pos[1] - before[1]),
                    just_started=drag is None,
                    just_ended=ended,
                    button=button,
                )
            elif not ended and self._press_time >= cfg.hold_delay:
                self.hold = Hold(pos, self._press_time, button)
            if ended:
                self._press = None

        if self._press is None:
            for button, x, y in reversed(state.pressed):
                if button in state.buttons:  # still down at the end of the tick
                    self._press, self._press_time = (button, (x, y)), 0.0
                    break

    def _update_shake(self, dt: float) -> None:
        cfg = self.config
        self.shake = max(0.0, self.shake - cfg.shake_decay * dt)
        if self.speed < cfg.shake_speed:
            self._slow_time += dt
            if self._slow_time > cfg.shake_memory:
                self._stroke = None
            return
        self._slow_time = 0.0
        direction = (self.velocity[0] / self.speed, self.velocity[1] / self.speed)
        if self._stroke is not None:
            turn = direction[0] * self._stroke[0] + direction[1] * self._stroke[1]
            if turn < -0.3:  # circles turn gradually and never get here
                self.shake = min(1.0, self.shake + cfg.shake_step)
        self._stroke = direction

    def _update_rest(self, state: InputState, dt: float) -> None:
        cursor, anchor = state.cursor, self._anchor
        if cursor is None or anchor is None:
            moved = cursor is not anchor  # entered or left the window
        else:
            moved = math.dist(cursor, anchor) > self.config.still_distance
        if moved:
            self._anchor = cursor
            self.stillness = 0.0
        else:
            self.stillness += dt
        active = state.buttons or state.pressed or state.keys_down or state.keys_pressed
        self.idle = 0.0 if moved or active or state.wheel else self.idle + dt
