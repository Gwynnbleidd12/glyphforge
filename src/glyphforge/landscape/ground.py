"""The ground, computed once on the CPU. Collisions and the GPU read the same numbers."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


def _hash(x: np.ndarray, z: np.ndarray) -> np.ndarray:
    """The hash of the shaders for whole numbers; (len(z), len(x)) float32 0..1."""
    a = np.modf(x.astype(np.float32) * np.float32(123.34))[0]
    b = np.modf(z.astype(np.float32) * np.float32(456.21))[0]
    a, b = np.where(a < 0, a + 1, a)[None, :], np.where(b < 0, b + 1, b)[:, None]
    d = a * (a + np.float32(45.32)) + b * (b + np.float32(45.32))
    return np.modf((a + d) * (b + d))[0].astype(np.float32)


def noise(x: np.ndarray, z: np.ndarray) -> np.ndarray:
    """Smooth noise 0..1 for every pair of the two axes; (len(z), len(x)) float32."""
    x, z = np.asarray(x, np.float32), np.asarray(z, np.float32)
    fx, fz = np.floor(x), np.floor(z)
    ux, uz = x - fx, z - fz
    ux, uz = ux * ux * (3 - 2 * ux), (uz * uz * (3 - 2 * uz))[:, None]
    ix, iz = (fx - fx.min()).astype(int), (fz - fz.min()).astype(int)
    table = _hash(fx.min() + np.arange(ix.max() + 2), fz.min() + np.arange(iz.max() + 2))
    low, high = table[iz], table[iz + 1]
    a = low[:, ix] * (1 - ux) + low[:, ix + 1] * ux
    b = high[:, ix] * (1 - ux) + high[:, ix + 1] * ux
    return a * (1 - uz) + b * uz


def fbm(x: np.ndarray, z: np.ndarray) -> np.ndarray:
    """Four octaves of :func:`noise`, the same as ``fbm`` in the shaders."""
    return (
        0.5 * noise(x, z)
        + 0.27 * noise(x * 2.1 + 7, z * 2.1 + 7)
        + 0.15 * noise(x * 4.3 + 3, z * 4.3 + 3)
        + 0.08 * noise(x * 8.7, z * 8.7)
    )


@dataclass(frozen=True, eq=False)
class Ground:
    """A rectangle of land seen from above.

    ``data`` is (rows, cols, 4) float32: height, distance to the shore (below 0 is water),
    how high grass grows (0 = none) and a free value for the look. Rows run along z.
    """

    data: np.ndarray
    corner: tuple[float, float]  # x, z of the first sample
    size: tuple[float, float]  # along x and z
    water: float = 0.0  # height of the water

    def sample(self, x: float, z: float) -> np.ndarray:
        """(4,) values between the samples; outside, the edge goes on."""
        rows, cols = self.data.shape[:2]
        u = (x - self.corner[0]) / self.size[0] * (cols - 1)
        v = (z - self.corner[1]) / self.size[1] * (rows - 1)
        u, v = min(max(u, 0.0), cols - 1.001), min(max(v, 0.0), rows - 1.001)
        i, j = int(u), int(v)
        a, b = u - i, v - j
        d = self.data
        return (d[j, i] * (1 - a) + d[j, i + 1] * a) * (1 - b) + (
            d[j + 1, i] * (1 - a) + d[j + 1, i + 1] * a
        ) * b

    def height(self, x: float, z: float) -> float:
        """Height of the ground, also under water."""
        return float(self.sample(x, z)[0])

    def shore(self, x: float, z: float) -> float:
        """Below 0 in the water, more so the deeper it is."""
        return float(self.sample(x, z)[1])

    def shore_slope(self, x: float, z: float, step: float = 0.15) -> tuple[float, float]:
        """The direction to the land, as the change of :meth:`shore` per meter."""
        return (
            (self.shore(x + step, z) - self.shore(x - step, z)) / (2 * step),
            (self.shore(x, z + step) - self.shore(x, z - step)) / (2 * step),
        )
