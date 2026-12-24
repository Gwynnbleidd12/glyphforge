"""Raw input for one tick, and where it comes from."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Protocol

Press = tuple[str, float, float]  # (button, x, y) in scene units


@dataclass(frozen=True)
class InputState:
    """Raw input for ONE tick."""

    cursor: tuple[float, float] | None = None  # scene units, None = outside
    buttons: frozenset[str] = frozenset()  # held: "left", "right", "middle"
    pressed: tuple[Press, ...] = ()  # in this tick, in order
    released: tuple[Press, ...] = ()
    wheel: float = 0.0
    look: tuple[float, float] = (0.0, 0.0)  # mouse steps right and down while it is captured
    keys_down: frozenset[str] = frozenset()
    keys_pressed: frozenset[str] = frozenset()
    signals: Mapping[str, float] = field(default_factory=dict)


class InputSource(Protocol):
    """Anything that can say what the input was in a given tick."""

    def take(self, tick: int) -> InputState:
        """Input for ``tick`` (1, 2, 3...). Called exactly once per tick, in order."""
        ...


class NullInput:
    """Nobody is there."""

    def take(self, tick: int) -> InputState:
        return InputState()
