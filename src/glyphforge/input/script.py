"""Input described in code or in a JSON file, for stills, tests and benchmarks.

In code, every call continues where the previous one ended::

    script = ScriptInput().move((0.3, 0.1), over=0.2).poke().wait(0.5).shake(1.0)

A JSON file holds a list of events in any order, times in seconds, positions in scene
units (origin at the center, y down in -1..1)::

    [
      {"t": 0.0, "move": [-0.8, 0.0]},
      {"t": 0.5, "move": [0.3, 0.1], "over": 0.2},
      {"t": 0.7, "press": "left"},
      {"t": 0.9, "release": "left"},
      {"t": 1.5, "poke": [0.2, -0.3]},
      {"t": 2.0, "key": "space"},
      {"t": 2.1, "key_down": "w"},
      {"t": 2.2, "look": [300, 0], "over": 0.5},
      {"t": 2.4, "key_up": "w"},
      {"t": 2.5, "leave": true}
    ]
"""

from __future__ import annotations

import json
import math
import runpy
from collections import defaultdict
from pathlib import Path

from glyphforge.core.config import TICK_RATE
from glyphforge.input.state import InputState, Press

Point = tuple[float, float]

_POKE_TICKS = 4
_KINDS = {"move", "press", "release", "poke", "key", "key_down", "key_up", "look", "leave"}


def _ticks(seconds: float) -> int:
    return max(0, round(seconds * TICK_RATE))


class ScriptInput:
    """Plays scripted input. Every event lands on a fixed tick, so runs are identical."""

    def __init__(self, events: list[dict] | None = None) -> None:
        self._events: dict[int, list[tuple[str, object, int]]] = defaultdict(list)
        self._now = 1  # tick where the next call in code starts
        self._pen: Point = (0.0, 0.0)  # where the cursor will be at that tick
        self._cursor: Point | None = None
        self._glide: tuple[Point, Point, int, int] | None = None
        self._buttons: set[str] = set()
        self._keys: set[str] = set()
        for event in sorted(events or [], key=lambda e: e.get("t", 0.0)):
            self._add_event(event)

    @classmethod
    def load(cls, path: str | Path) -> ScriptInput:
        """Read a JSON script, or a .py file that defines ``script = ScriptInput()...``."""
        path = Path(path)
        if path.suffix == ".py":
            script = runpy.run_path(str(path)).get("script")
            if not isinstance(script, cls):
                raise ValueError(f"{path} must define `script`, a ScriptInput")
            return script
        return cls(json.loads(path.read_text(encoding="utf-8")))

    # -- writing in code ---------------------------------------------------------------

    @property
    def seconds(self) -> float:
        """Length of what was written in code so far."""
        return (self._now - 1) / TICK_RATE

    def wait(self, seconds: float) -> ScriptInput:
        """Do nothing for a while."""
        self._now += _ticks(seconds)
        return self

    def move(self, to: Point, over: float = 0.3) -> ScriptInput:
        """Glide to a point in ``over`` seconds; 0 jumps. The first move always jumps."""
        self._put("move", to, _ticks(over))
        self._pen = to
        return self.wait(over)

    def poke(self, pos: Point | None = None, button: str = "left") -> ScriptInput:
        """A short click, at ``pos`` or where the cursor is. Move fast before it to hit hard."""
        if pos is not None:
            self.move(pos, over=0.0)
        return self.hold(_POKE_TICKS / TICK_RATE, button)

    def hold(self, seconds: float, button: str = "left") -> ScriptInput:
        """Press and stay in place."""
        self._put("press", button)
        self.wait(seconds)
        self._put("release", button)
        return self

    def drag(self, to: Point, over: float = 0.5, button: str = "left") -> ScriptInput:
        """Press here, glide to a point, and let go there."""
        self._put("press", button)
        self.wait(1.0 / TICK_RATE).move(to, over)
        self._put("release", button)
        return self

    def shake(self, seconds: float, amplitude: float = 0.25, freq: float = 5.0) -> ScriptInput:
        """Swing left and right around the current point."""
        x, y = self._pen
        for i in range(1, _ticks(seconds) + 1):
            offset = amplitude * math.sin(2.0 * math.pi * freq * i / TICK_RATE)
            self._events[self._now + i].append(("move", (x + offset, y), 0))
        self.wait(seconds)
        self._put("move", (x, y))
        return self

    def key(self, name: str) -> ScriptInput:
        """Tap a key."""
        self._put("key", name)
        return self.wait(1.0 / TICK_RATE)

    def hold_keys(self, *names: str, seconds: float) -> ScriptInput:
        """Keep one or more keys down for a while."""
        for name in names:
            self._put("key_down", name)
        self.wait(seconds)
        for name in names:
            self._put("key_up", name)
        return self

    def turn(self, right: float, down: float = 0.0, over: float = 0.0) -> ScriptInput:
        """Move a captured mouse by this many of its steps, evenly spread over the time."""
        self._put_look(self._now, (right, down), _ticks(over))
        return self.wait(max(over, 1.0 / TICK_RATE))

    def leave(self) -> ScriptInput:
        """Take the cursor out of the window."""
        self._put("leave", True)
        return self

    def _put(self, kind: str, value: object, duration: int = 0) -> None:
        self._events[self._now].append((kind, value, duration))

    def _put_look(self, first: int, by: Point, ticks: int) -> None:
        ticks = max(1, ticks)
        for tick in range(first, first + ticks):
            self._events[tick].append(("look", (by[0] / ticks, by[1] / ticks), 0))

    def _add_event(self, event: dict) -> None:
        kinds = _KINDS & event.keys()
        unknown = event.keys() - _KINDS - {"t", "over"}
        if len(kinds) != 1 or unknown or "t" not in event:
            raise ValueError(f"event needs 't' and exactly one of {sorted(_KINDS)}: {event}")
        kind = kinds.pop()
        tick = max(1, _ticks(event["t"]))
        if kind == "poke":
            self._events[tick].append(("move", event["poke"], 0))
            self._events[tick].append(("press", "left", 0))
            self._events[tick + _POKE_TICKS].append(("release", "left", 0))
        elif kind == "look":
            self._put_look(tick, event["look"], _ticks(event.get("over", 0.0)))
        else:
            self._events[tick].append((kind, event[kind], _ticks(event.get("over", 0.0))))

    # -- playing -----------------------------------------------------------------------

    def take(self, tick: int) -> InputState:
        """Input for ``tick``; ticks must be asked for in order."""
        pressed: list[Press] = []
        released: list[Press] = []
        keys: set[str] = set()
        look = (0.0, 0.0)
        self._advance_glide(tick)
        for kind, value, duration in self._events.get(tick, ()):
            if kind == "move":
                self._start_move((float(value[0]), float(value[1])), tick, duration)
            elif kind == "leave":
                self._cursor, self._glide = None, None
            elif kind == "key":
                keys.add(str(value))
            elif kind == "key_down":
                self._keys.add(str(value))
                keys.add(str(value))
            elif kind == "key_up":
                self._keys.discard(str(value))
            elif kind == "look":
                look = (look[0] + float(value[0]), look[1] + float(value[1]))
            else:
                x, y = self._cursor or (0.0, 0.0)
                if kind == "press":
                    self._buttons.add(str(value))
                    pressed.append((str(value), x, y))
                else:
                    self._buttons.discard(str(value))
                    released.append((str(value), x, y))
        return InputState(
            cursor=self._cursor,
            buttons=frozenset(self._buttons),
            pressed=tuple(pressed),
            released=tuple(released),
            look=look,
            keys_down=frozenset(keys | self._keys),
            keys_pressed=frozenset(keys),
        )

    def _start_move(self, to: Point, tick: int, duration: int) -> None:
        if duration > 0 and self._cursor is not None:
            self._glide = (self._cursor, to, tick, duration)
        else:
            self._cursor, self._glide = to, None

    def _advance_glide(self, tick: int) -> None:
        if self._glide is None:
            return
        start, end, first, duration = self._glide
        k = min(1.0, (tick - first) / duration)
        self._cursor = (start[0] + (end[0] - start[0]) * k, start[1] + (end[1] - start[1]) * k)
        if k >= 1.0:
            self._glide = None
