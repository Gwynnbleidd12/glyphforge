"""Grass that was pushed over and takes a while to stand up again."""

from __future__ import annotations

import math

import numpy as np

from glyphforge.landscape.land import Bend


class Trail:
    """A fixed rectangle of the world that remembers how grass was bent.

    ``push`` is (rows, cols, 2) float32, the bend along x and z. Rows run along z.
    """

    def __init__(
        self,
        corner: tuple[float, float],
        size: tuple[float, float],
        step: float = 0.2,
        half_life: float = 1.0,
    ) -> None:
        self.corner = corner
        self.step = step
        self.half_life = half_life
        cols, rows = (round(s / step) + 1 for s in size)
        self.push = np.zeros((rows, cols, 2), np.float32)

    def press(
        self,
        x: float,
        z: float,
        radius: float,
        toward: tuple[float, float] = (0.0, 0.0),
        amount: float = 1.0,
    ) -> None:
        """A body stands here: grass leans away from it, and along ``toward`` if it moves."""
        rows, cols = self.push.shape[:2]
        u, v, r = (x - self.corner[0]) / self.step, (z - self.corner[1]) / self.step, radius
        reach = r / self.step
        i0, i1 = max(0, math.floor(u - reach)), min(cols, math.ceil(u + reach) + 1)
        j0, j1 = max(0, math.floor(v - reach)), min(rows, math.ceil(v + reach) + 1)
        if i0 >= i1 or j0 >= j1:
            return
        dx = (np.arange(i0, i1, dtype=np.float32) - u) * self.step
        dz = (np.arange(j0, j1, dtype=np.float32)[:, None] - v) * self.step
        far = np.hypot(dx, dz)
        weight = np.clip(1.5 * (1.0 - far / r), 0.0, 1.0) * amount
        safe = np.maximum(far, 1e-3)
        want = np.stack(
            [weight * (dx / safe + toward[0]), weight * (dz / safe + toward[1])], axis=-1
        )
        length = np.maximum(np.hypot(want[..., 0], want[..., 1]), 1e-6)
        want *= (np.minimum(length, 1.0) / length)[..., None]
        area = self.push[j0:j1, i0:i1]
        stronger = np.hypot(want[..., 0], want[..., 1]) > np.hypot(area[..., 0], area[..., 1])
        area[stronger] += (want[stronger] - area[stronger]) * 0.35

    def fade(self, dt: float) -> None:
        """Let the grass rise again."""
        self.push *= 0.5 ** (dt / self.half_life)

    def bend(self) -> Bend:
        """For a Landscape. Shares the numbers; do not change them."""
        rows, cols = self.push.shape[:2]
        half = self.step / 2  # texels are areas, samples are points
        corner = (self.corner[0] - half, self.corner[1] - half)
        return Bend(self.push, corner, (cols * self.step, rows * self.step))
