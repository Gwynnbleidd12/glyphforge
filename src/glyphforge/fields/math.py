"""Basic shaping functions. Arrays keep their shape and float32 dtype."""

from __future__ import annotations

import numpy as np


def length(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Euclidean length of the vectors (x, y)."""
    return np.sqrt(x * x + y * y)


def smoothstep(edge0: float, edge1: float, x: np.ndarray) -> np.ndarray:
    """0 below ``edge0``, 1 above ``edge1``, smooth between. The edges may be reversed."""
    s = np.clip((x - edge0) / (edge1 - edge0), 0.0, 1.0)
    return s * s * (3.0 - 2.0 * s)


def mix(a: np.ndarray, b: np.ndarray, t: np.ndarray) -> np.ndarray:
    """Linear blend: ``a`` where t = 0, ``b`` where t = 1."""
    return a + (b - a) * t


def bump(x: np.ndarray, center: float, width: float) -> np.ndarray:
    """A smooth bell of height 1 at ``center``."""
    d = (x - center) / width
    return np.exp(-d * d)
