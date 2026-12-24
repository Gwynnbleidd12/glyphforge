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
class Rect:
    """An area in pixels, from the top left."""

    x: int
    y: int
    w: int
    h: int

    def scaled(self, n: int) -> Rect:
        """Everything ``n`` times as big."""
        return Rect(self.x * n, self.y * n, self.w * n, self.h * n)


def fit(inner: tuple[int, int], outer: tuple[int, int]) -> Rect:
    """The biggest area with the shape of ``inner``, centered in ``outer``."""
    k = min(outer[0] / inner[0], outer[1] / inner[1])
    w = max(1, min(outer[0], round(inner[0] * k)))
    h = max(1, min(outer[1], round(inner[1] * k)))
    return Rect((outer[0] - w) // 2, (outer[1] - h) // 2, w, h)


@dataclass(frozen=True)
class Viewport:
    """A whole number of cells in a pixel surface; the rest is margin.

    By default as many cells as fit, centered. ``shape`` and ``corner`` choose a part of the
    surface instead, e.g. for a scene that shares the picture with other things.
    """

    width: int
    height: int
    cell: tuple[int, int]  # (width, height) in physical pixels
    shape: tuple[int, int] | None = None  # (rows, cols)
    corner: tuple[int, int] | None = None  # top-left pixel of the cells

    def scaled(self, n: int) -> Viewport:
        """The same cells, ``n`` times as big."""
        cell = (self.cell[0] * n, self.cell[1] * n)
        corner = (self.origin[0] * n, self.origin[1] * n)
        return Viewport(self.width * n, self.height * n, cell, (self.rows, self.cols), corner)

    @property
    def cols(self) -> int:
        if self.shape is not None:
            return self.shape[1]
        return max(1, self.width // self.cell[0])

    @property
    def rows(self) -> int:
        if self.shape is not None:
            return self.shape[0]
        return max(1, self.height // self.cell[1])

    @property
    def origin(self) -> tuple[int, int]:
        """Top-left pixel of the grid."""
        if self.corner is not None:
            return self.corner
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

    def to_pixels(self, x: float, y: float) -> tuple[float, float]:
        """The opposite of :meth:`to_scene`."""
        ox, oy = self.origin
        half_h = self.rows * self.cell[1] / 2.0
        half_w = self.cols * self.cell[0] / 2.0
        return x * half_h + half_w + ox, y * half_h + half_h + oy

    def contains(self, px: float, py: float) -> bool:
        """True if a pixel lies on a cell, not in the margin or in another part."""
        ox, oy = self.origin
        inside = 0 <= px - ox < self.cols * self.cell[0]
        return inside and 0 <= py - oy < self.rows * self.cell[1]
