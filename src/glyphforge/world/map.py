"""Maps written as text."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

Point = tuple[float, float]


class MapError(ValueError):
    """The map cannot be used. The message is ready to show to its author."""


@dataclass(frozen=True, eq=False)
class Map:
    """Which tiles are solid, and where the marked places are."""

    solid: np.ndarray  # (rows, cols) bool
    chars: np.ndarray  # (rows, cols) of single characters, as written
    marks: dict[str, list[Point]]  # character -> centers of its tiles, in reading order
    cache: dict = field(default_factory=dict, repr=False)  # step counts, see paths.py

    @classmethod
    def parse(cls, text: str, solid: str = "#", floor: str = ".", marks: str = "") -> Map:
        """Read a map: one character per tile. ``marks`` are floor tiles with a meaning;
        a character that is also in ``solid`` is a wall with a meaning."""
        lines = [line.rstrip() for line in text.strip("\n").splitlines()]
        if not lines or not lines[0]:
            raise MapError("the map is empty")
        width = len(lines[0])
        for number, line in enumerate(lines, start=1):
            if len(line) != width:
                raise MapError(f"line {number} has {len(line)} tiles, line 1 has {width}")
            for column, char in enumerate(line, start=1):
                if char not in solid + floor + marks:
                    raise MapError(f"unknown tile {char!r} in line {number}, column {column}")
        chars = np.array([list(line) for line in lines])
        walls = np.isin(chars, list(solid))
        edge = np.ones_like(walls)
        edge[1:-1, 1:-1] = False
        if not walls[edge].all():
            row, col = np.argwhere(edge & ~walls)[0]
            raise MapError(f"the outer wall is open in line {row + 1}, column {col + 1}")
        places: dict[str, list[Point]] = {}
        for row, col in np.argwhere(~np.isin(chars, [solid[0], *floor])):
            places.setdefault(str(chars[row, col]), []).append((float(col) + 0.5, float(row) + 0.5))
        return cls(walls, chars, places)

    @classmethod
    def load(cls, path: str | Path, solid: str = "#", floor: str = ".", marks: str = "") -> Map:
        """Read a text file. Do this while the scene file is loading, never during play."""
        return cls.parse(Path(path).read_text(encoding="utf-8"), solid, floor, marks)

    @property
    def shape(self) -> tuple[int, int]:
        """(rows, cols) in tiles."""
        return self.solid.shape

    def tile(self, x: float, y: float) -> tuple[int, int]:
        """(row, col) of the tile that holds a point."""
        return int(y // 1.0), int(x // 1.0)

    def blocked(self, row: int, col: int) -> bool:
        """True for a wall and for everything outside the map."""
        rows, cols = self.solid.shape
        return not (0 <= row < rows and 0 <= col < cols) or bool(self.solid[row, col])
