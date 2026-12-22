"""Seeded noise."""

from __future__ import annotations

from functools import lru_cache

import numpy as np

_SIZE = 256  # lattice period, a power of two
_MASK = _SIZE - 1
# Turning each octave hides the axis-aligned lattice.
_COS, _SIN = 0.8, 0.6


@lru_cache(maxsize=64)
def _lattice(seed: int) -> np.ndarray:
    """(SIZE * SIZE,) float32 random values in 0..1."""
    table = np.random.default_rng(seed).random(_SIZE * _SIZE, dtype=np.float32)
    table.flags.writeable = False
    return table


def _value_noise(x: np.ndarray, y: np.ndarray, table: np.ndarray) -> np.ndarray:
    x0, y0 = np.floor(x), np.floor(y)
    fx, fy = x - x0, y - y0
    ix, iy = x0.astype(np.int32), y0.astype(np.int32)
    left, right = ix & _MASK, (ix + 1) & _MASK
    top, bottom = (iy & _MASK) * _SIZE, ((iy + 1) & _MASK) * _SIZE
    fx = fx * fx * (3.0 - 2.0 * fx)
    fy = fy * fy * (3.0 - 2.0 * fy)
    a, b = table[top + left], table[top + right]
    c, d = table[bottom + left], table[bottom + right]
    upper = a + (b - a) * fx
    lower = c + (d - c) * fx
    return upper + (lower - upper) * fy


def fbm(x: np.ndarray, y: np.ndarray, *, seed: int = 0, octaves: int = 4) -> np.ndarray:
    """Fractal value noise in 0..1, same shape as ``x``, float32. One unit = one feature."""
    x = np.asarray(x, dtype=np.float32)
    y = np.asarray(y, dtype=np.float32)
    table = _lattice(seed)
    total = np.zeros(np.broadcast_shapes(x.shape, y.shape), dtype=np.float32)
    amplitude, norm = 1.0, 0.0
    for _ in range(octaves):
        total += amplitude * _value_noise(x, y, table)
        norm += amplitude
        amplitude *= 0.5
        x, y = 2.0 * (_COS * x - _SIN * y) + 17.3, 2.0 * (_SIN * x + _COS * y) + 41.7
    total /= norm
    return total
