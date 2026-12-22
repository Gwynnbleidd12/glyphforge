"""Fields that stay on the grid between ticks."""

from __future__ import annotations

import numpy as np

from glyphforge.core.grid import Grid

_FLOOR = 1e-4  # below this a cell is considered clean


def _resample(value: np.ndarray, aspect: float, grid: Grid) -> np.ndarray:
    """Bilinear lookup of ``value`` at the cells of ``grid``; marks keep their scene position."""
    rows, cols = value.shape
    u = (grid.x[0] / aspect + 1.0) * 0.5 * cols - 0.5
    v = (grid.y[:, 0] + 1.0) * 0.5 * rows - 0.5
    inside = (np.abs(grid.x[0]) <= aspect).astype(np.float32)
    u, v = np.clip(u, 0, cols - 1), np.clip(v, 0, rows - 1)
    c0, r0 = u.astype(np.intp), v.astype(np.intp)
    c1, r1 = np.minimum(c0 + 1, cols - 1), np.minimum(r0 + 1, rows - 1)
    fu, fv = (u - c0).astype(np.float32), (v - r0).astype(np.float32)[:, None]
    top = value[r0][:, c0] * (1 - fu) + value[r0][:, c1] * fu
    bottom = value[r1][:, c0] * (1 - fu) + value[r1][:, c1] * fu
    return (top * (1 - fv) + bottom * fv) * inside


class CellBuffer:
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
        dx, dy = self.grid.x - pos[0], self.grid.y - pos[1]
        self.value += amount * np.exp(-(dx * dx + dy * dy) / (radius * radius))
        np.clip(self.value, 0.0, self.limit, out=self.value)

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
        self.value = _resample(self.value, self.grid.aspect, grid)
        self.grid = grid

    def save(self) -> dict:
        """Content for ``Scene.save_state``."""
        return {"value": self.value.copy(), "aspect": self.grid.aspect}

    def load(self, state: dict) -> None:
        """Restore content from :meth:`save`, resampling if the grid changed."""
        self.value = _resample(np.asarray(state["value"], np.float32), state["aspect"], self.grid)
