"""Many small things, stored as arrays."""

from __future__ import annotations

import math

import numpy as np

from glyphforge.core.grid import Grid


class Particles:
    """A fixed-size pool of points in scene units.

    ``pos`` and ``vel`` are (capacity, 2) float32; ``age`` and ``life`` are (capacity,)
    float32 seconds. A particle is alive while ``age < life``. Add forces with
    ``particles.vel += acceleration * dt`` before :meth:`step`.
    """

    def __init__(self, capacity: int) -> None:
        self.pos = np.zeros((capacity, 2), dtype=np.float32)
        self.vel = np.zeros((capacity, 2), dtype=np.float32)
        self.age = np.zeros(capacity, dtype=np.float32)
        self.life = np.zeros(capacity, dtype=np.float32)
        self._previous = self.pos.copy()

    def __len__(self) -> int:
        return len(self.pos)

    @property
    def alive(self) -> np.ndarray:
        """(capacity,) bool."""
        return self.age < self.life

    def spawn(
        self, pos: np.ndarray, vel: np.ndarray | float = 0.0, life: np.ndarray | float = math.inf
    ) -> np.ndarray:
        """Start one particle per row of ``pos`` (n, 2) in free slots and return the slots.

        When the pool is full the rest is dropped.
        """
        pos = np.atleast_2d(np.asarray(pos, dtype=np.float32))
        slots = np.flatnonzero(~self.alive)[: len(pos)]
        n = len(slots)
        self.pos[slots] = self._previous[slots] = pos[:n]
        self.vel[slots] = np.broadcast_to(np.asarray(vel, np.float32), pos.shape)[:n]
        self.life[slots] = np.broadcast_to(np.asarray(life, np.float32), len(pos))[:n]
        self.age[slots] = 0.0
        return slots

    def step(self, dt: float, drag: float = 0.0) -> None:
        """Move and age. ``drag`` is the share of velocity lost per second (exponential)."""
        self._previous = self.pos.copy()
        if drag:
            self.vel *= math.exp(-drag * dt)
        self.pos += self.vel * dt
        self.age += dt

    def cells(self, grid: Grid, alpha: float = 1.0) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """(rows, cols, slots) int arrays of the living particles that are on the grid."""
        slots = np.flatnonzero(self.alive)
        pos = self._previous[slots] + (self.pos[slots] - self._previous[slots]) * alpha
        col = np.floor((pos[:, 0] / grid.aspect + 1.0) * 0.5 * grid.cols).astype(np.int32)
        row = np.floor((pos[:, 1] + 1.0) * 0.5 * grid.rows).astype(np.int32)
        on = (row >= 0) & (row < grid.rows) & (col >= 0) & (col < grid.cols)
        return row[on], col[on], slots[on]

    def density(self, grid: Grid, alpha: float = 1.0) -> np.ndarray:
        """(rows, cols) float32 number of particles per cell."""
        row, col, _ = self.cells(grid, alpha)
        count = np.bincount(row * grid.cols + col, minlength=grid.rows * grid.cols)
        return count.reshape(grid.shape).astype(np.float32)

    def stamp(
        self, override: np.ndarray, glyphs: np.ndarray, grid: Grid, alpha: float = 1.0
    ) -> None:
        """Write each particle's own glyph into a (rows, cols) int32 ``glyph_override``.

        ``glyphs`` is (capacity,) atlas indices, see ``glyphforge.encode``.
        """
        row, col, slots = self.cells(grid, alpha)
        override[row, col] = glyphs[slots]
