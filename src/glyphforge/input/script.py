"""Input described in a JSON file, for stills and tests.

The file holds a list of events in any order, times in seconds, positions in
scene units (origin at the center, y down in -1..1)::

    [
      {"t": 0.0, "move": [-0.8, 0.0]},
      {"t": 0.5, "move": [0.3, 0.1], "over": 0.2},
      {"t": 0.7, "press": "left"},
      {"t": 0.9, "release": "left"},
      {"t": 1.5, "poke": [0.2, -0.3]},
      {"t": 2.0, "key": "space"},
      {"t": 2.5, "leave": true}
    ]

``poke`` moves there, presses the left button and releases it shortly after.
"""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

from glyphforge.core.config import TICK_RATE
from glyphforge.input.state import InputState, Press

_POKE_TICKS = 4
_KINDS = {"move", "press", "release", "poke", "key", "leave"}


class ScriptInput:
    """Plays a list of events. Every event lands on a fixed tick, so runs are identical."""

    def __init__(self, events: list[dict]) -> None:
        self._events: dict[int, list[tuple[str, object, int]]] = defaultdict(list)
        for event in sorted(events, key=lambda e: e.get("t", 0.0)):
            kinds = _KINDS & event.keys()
            unknown = event.keys() - _KINDS - {"t", "over"}
            if len(kinds) != 1 or unknown or "t" not in event:
                raise ValueError(f"event needs 't' and exactly one of {sorted(_KINDS)}: {event}")
            kind = kinds.pop()
            tick = max(1, round(event["t"] * TICK_RATE))
            if kind == "poke":
                self._events[tick].append(("move", event["poke"], 0))
                self._events[tick].append(("press", "left", 0))
                self._events[tick + _POKE_TICKS].append(("release", "left", 0))
            else:
                duration = round(event.get("over", 0.0) * TICK_RATE)
                self._events[tick].append((kind, event[kind], duration))
        self._cursor: tuple[float, float] | None = None
        self._glide: tuple[tuple[float, float], tuple[float, float], int, int] | None = None
        self._buttons: set[str] = set()

    @classmethod
    def load(cls, path: str | Path) -> ScriptInput:
        """Read a JSON script."""
        return cls(json.loads(Path(path).read_text(encoding="utf-8")))

    def take(self, tick: int) -> InputState:
        """Input for ``tick``; ticks must be asked for in order."""
        pressed: list[Press] = []
        released: list[Press] = []
        keys: set[str] = set()
        self._advance_glide(tick)
        for kind, value, duration in self._events.get(tick, ()):
            if kind == "move":
                self._start_move((float(value[0]), float(value[1])), tick, duration)
            elif kind == "leave":
                self._cursor, self._glide = None, None
            elif kind == "key":
                keys.add(str(value))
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
            keys_down=frozenset(keys),
            keys_pressed=frozenset(keys),
        )

    def _start_move(self, to: tuple[float, float], tick: int, duration: int) -> None:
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
