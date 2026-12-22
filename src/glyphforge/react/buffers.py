"""Fields that stay on the grid between ticks."""

from __future__ import annotations

import math

import numpy as np

from glyphforge.core.grid import Grid

_FLOOR = 1e-4  # below this a cell is considered clean


class GridField:
    """Base of everything the engine must resample when the grid changes."""

    grid: Grid

    def resize(self, grid: Grid) -> None:
        """Move the content onto a new grid."""
        raise NotImplementedError


def resample(value: np.ndarray, aspect: float, grid: Grid) -> np.ndarray:
    """Bilinear lookup of ``value`` at the cells of ``grid``; marks keep their scene position."""
    rows, cols = value.shape
    u = (grid.x[0] / aspect + 1.0) * 0.5 * cols - 0.5
    v = (grid.y[:, 0] + 1.0) * 0.5 * rows - 0.5
    inside = (np.abs(grid.x[0]) <= aspect).astype(np.float32)
    return bilinear(value, u[None, :], v[:, None]) * inside


def bilinear(value: np.ndarray, u: np.ndarray, v: np.ndarray) -> np.ndarray:
    """``value`` at fractional (column ``u``, row ``v``), clamped to the edges, float32."""
    rows, cols = value.shape
    u, v = np.clip(u, 0, cols - 1), np.clip(v, 0, rows - 1)
    c0, r0 = u.astype(np.int32), v.astype(np.int32)
    c1, r1 = np.minimum(c0 + 1, cols - 1), np.minimum(r0 + 1, rows - 1)
    fu, fv = (u - c0).astype(np.float32), (v - r0).astype(np.float32)
    top = value[r0, c0] * (1 - fu) + value[r0, c1] * fu
    bottom = value[r1, c0] * (1 - fu) + value[r1, c1] * fu
    return top * (1 - fv) + bottom * fv


def laplacian(value: np.ndarray, kx: float, ky: float) -> np.ndarray:
    """``kx`` * d2/dcol2 + ``ky`` * d2/drow2 with closed edges: nothing flows out."""
    out = np.zeros_like(value)
    flow = (value[:, 1:] - value[:, :-1]) * kx
    out[:, :-1] += flow
    out[:, 1:] -= flow
    flow = (value[1:] - value[:-1]) * ky
    out[:-1] += flow
    out[1:] -= flow
    return out


class CellBuffer(GridField):
    """A persistent per-cell field for scars, heat or trails.

    ``value`` is (rows, cols) float32 in 0..``limit``. It halves every ``half_life``
    seconds, or never fades when ``half_life`` is None. The engine resamples it when the
    window is resized, as long as it is an attribute of the scene.
    """

    def __init__(self, grid: Grid, half_life: float | None = None, limit: float = 1.0) -> None:
        if half_life is not None and half_life <= 0.0:
            raise ValueError("half_life must be positive or None")
        self.grid = grid
        self.half_life = half_life
        self.limit = limit
        self.value = np.zeros(grid.shape, dtype=np.float32)

    def splat(self, pos: tuple[float, float], radius: float, amount: float = 1.0) -> None:
        """Add a soft round mark at ``pos``."""
        self.line(pos, pos, radius, amount)

    def line(
        self,
        start: tuple[float, float],
        end: tuple[float, float],
        radius: float,
        amount: float = 1.0,
    ) -> None:
        """Add a soft stroke, so fast movement leaves no gaps."""
        ax, ay = float(start[0]), float(start[1])
        bx, by = float(end[0]) - ax, float(end[1]) - ay
        px, py = self.grid.x - ax, self.grid.y - ay
        size = bx * bx + by * by
        if size > 0.0:
            along = np.clip((px * bx + py * by) / size, 0.0, 1.0)
            px, py = px - along * bx, py - along * by
        self.value += float(amount) * np.exp(-(px * px + py * py) / float(radius * radius))
        np.clip(self.value, 0.0, self.limit, out=self.value)

    def diffuse(self, rate: float, dt: float) -> None:
        """Spread out; ``rate`` is in square units per second (0.01 is gentle)."""
        kx, ky = rate * dt / self.grid.dx**2, rate * dt / self.grid.dy**2
        steps = max(1, math.ceil((kx + ky) / 0.4))  # explicit diffusion is stable below 0.5
        for _ in range(steps):
            self.value += laplacian(self.value, kx / steps, ky / steps)

    def advect(self, vx: np.ndarray | float, vy: np.ndarray | float, dt: float) -> None:
        """Carry the content along a velocity in units per second, one number or per cell."""
        rows, cols = self.grid.shape
        u = np.arange(cols, dtype=np.float32)[None, :] - vx * (dt / self.grid.dx)
        v = np.arange(rows, dtype=np.float32)[:, None] - vy * (dt / self.grid.dy)
        self.value = bilinear(self.value, u, v)

    def sample(self, pos: tuple[float, float]) -> float:
        """Value of the cell nearest to ``pos``; 0 outside the grid."""
        col = int((pos[0] / self.grid.aspect + 1.0) * 0.5 * self.grid.cols // 1)
        row = int((pos[1] + 1.0) * 0.5 * self.grid.rows // 1)
        if 0 <= row < self.grid.rows and 0 <= col < self.grid.cols:
            return float(self.value[row, col])
        return 0.0

    def step(self, dt: float) -> None:
        """Fade by ``dt`` seconds."""
        if self.half_life is not None:
            self.value *= 0.5 ** (dt / self.half_life)
            self.value[self.value < _FLOOR] = 0.0

    def resize(self, grid: Grid) -> None:
        """Move the content onto a new grid."""
        self.value = resample(self.value, self.grid.aspect, grid)
        self.grid = grid

    def save(self) -> dict:
        """Content for ``Scene.save_state``."""
        return {"value": self.value.copy(), "aspect": self.grid.aspect}

    def load(self, state: dict) -> None:
        """Restore content from :meth:`save`, resampling if the grid changed."""
        self.value = resample(np.asarray(state["value"], np.float32), state["aspect"], self.grid)
