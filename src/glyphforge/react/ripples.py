"""Waves on a surface."""

from __future__ import annotations

import math

import numpy as np

from glyphforge.core.grid import Grid
from glyphforge.react.buffers import GridField, laplacian, resample

_SAFETY = 0.5  # squared Courant number per substep; the scheme is stable below 1


class Ripples(GridField):
    """The 2D wave equation on the grid. Waves reflect from the edges.

    ``value`` is the height, (rows, cols) float32, limited to -``limit``..``limit``.
    ``speed`` is in units per second, ``damping`` is the loss per second.
    """

    def __init__(
        self, grid: Grid, speed: float = 1.0, damping: float = 0.8, limit: float = 2.0
    ) -> None:
        self.grid = grid
        self.speed = speed
        self.damping = damping
        self.limit = limit
        self.value = np.zeros(grid.shape, dtype=np.float32)
        self._previous = self.value
        self._velocity = np.zeros(grid.shape, dtype=np.float32)

    def splash(self, pos: tuple[float, float], radius: float, strength: float) -> None:
        """Hit the surface; positive pushes it down. ``strength`` is in height per second."""
        dx, dy = self.grid.x - float(pos[0]), self.grid.y - float(pos[1])
        d2 = (dx * dx + dy * dy) / float(radius * radius)
        push = (1.0 - d2) * np.exp(-d2)
        # Exactly zero total volume, also at the edges: nothing pulls the level back to 0.
        self._velocity -= float(strength) * (push - push.mean())

    def step(self, dt: float) -> None:
        """Advance by ``dt`` seconds, in as many substeps as stability needs."""
        kx = (self.speed / self.grid.dx) ** 2
        ky = (self.speed / self.grid.dy) ** 2
        steps = max(1, math.ceil(dt * math.sqrt((kx + ky) / _SAFETY)))
        h = dt / steps
        keep = math.exp(-self.damping * h)
        value = self.value
        for _ in range(steps):
            self._velocity += laplacian(value, kx * h, ky * h)
            self._velocity *= keep
            value = value + h * self._velocity
        self._previous = self.value
        self.value = np.clip(value, -self.limit, self.limit)

    def at(self, alpha: float) -> np.ndarray:
        """Height between the previous tick (0) and the current one (1), for rendering."""
        return self._previous + (self.value - self._previous) * alpha

    def resize(self, grid: Grid) -> None:
        """Move the waves onto a new grid."""
        aspect = self.grid.aspect
        self.value = resample(self.value, aspect, grid)
        self.value -= self.value.mean()
        self._velocity = resample(self._velocity, aspect, grid)
        self._velocity -= self._velocity.mean()
        self._previous = self.value
        self.grid = grid
