"""Scene coordinates, and how a grid of cells sits inside a pixel surface."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True, eq=False)
class Grid:
    """Cell centers in scene units: origin at the center, y down in [-1, 1]."""

    rows: int
    cols: int
    aspect: float  # width / height of the grid in pixels; x spans [-aspect, aspect]
    x: np.ndarray  # (rows, cols) float32
    y: np.ndarray  # (rows, cols) float32

    @classmethod
    def create(cls, rows: int, cols: int, cell: tuple[int, int] = (8, 16)) -> Grid:
        """Build a grid of ``rows`` x ``cols`` cells of ``cell`` = (width, height) pixels."""
        aspect = (cols * cell[0]) / (rows * cell[1])
        xs = ((np.arange(cols) + 0.5) / cols * 2.0 - 1.0) * aspect
        ys = (np.arange(rows) + 0.5) / rows * 2.0 - 1.0
        x, y = np.meshgrid(xs.astype(np.float32), ys.astype(np.float32))
        x.flags.writeable = False
        y.flags.writeable = False
        return cls(rows, cols, aspect, x, y)

    @property
    def shape(self) -> tuple[int, int]:
        """(rows, cols)."""
        return self.rows, self.cols

    @property
    def dx(self) -> float:
        """Horizontal distance between cell centers in scene units."""
        return 2.0 * self.aspect / self.cols

    @property
    def dy(self) -> float:
        """Vertical distance between cell centers in scene units."""
        return 2.0 / self.rows


@dataclass(frozen=True)
class Viewport:
    """A whole number of cells centered in a pixel surface; the rest is margin."""

    width: int
    height: int
    cell: tuple[int, int]  # (width, height) in physical pixels

    @property
    def cols(self) -> int:
        return max(1, self.width // self.cell[0])

    @property
    def rows(self) -> int:
        return max(1, self.height // self.cell[1])

    @property
    def origin(self) -> tuple[int, int]:
        """Top-left pixel of the grid."""
        return (
            (self.width - self.cols * self.cell[0]) // 2,
            (self.height - self.rows * self.cell[1]) // 2,
        )

    def grid(self) -> Grid:
        """The grid of cells shown in this viewport."""
        return Grid.create(self.rows, self.cols, self.cell)

    def to_scene(self, px: float, py: float) -> tuple[float, float]:
        """Convert a pixel position (y down, from the top-left) to scene units."""
        ox, oy = self.origin
        half_h = self.rows * self.cell[1] / 2.0
        half_w = self.cols * self.cell[0] / 2.0
        return (px - ox - half_w) / half_h, (py - oy - half_h) / half_h
