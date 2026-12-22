"""Basic shaping functions. Arrays keep their shape and float32 dtype.

Plain numbers give plain numbers: a NumPy float64 scalar would silently turn every float32
array it touches into float64.
"""

from __future__ import annotations

import numpy as np


def _like(x: np.ndarray | float, result: np.ndarray) -> np.ndarray | float:
    return float(result) if isinstance(x, (int, float)) else result


def length(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Euclidean length of the vectors (x, y)."""
    return _like(x, np.sqrt(x * x + y * y))


def smoothstep(edge0: float, edge1: float, x: np.ndarray) -> np.ndarray:
    """0 below ``edge0``, 1 above ``edge1``, smooth between. The edges may be reversed."""
    s = np.clip((x - edge0) / (edge1 - edge0), 0.0, 1.0)
    return _like(x, s * s * (3.0 - 2.0 * s))


def mix(a: np.ndarray, b: np.ndarray, t: np.ndarray) -> np.ndarray:
    """Linear blend: ``a`` where t = 0, ``b`` where t = 1."""
    return a + (b - a) * t


def bump(x: np.ndarray, center: float, width: float) -> np.ndarray:
    """A smooth bell of height 1 at ``center``."""
    d = (x - center) / width
    return _like(x, np.exp(-d * d))


def polar(
    x: np.ndarray, y: np.ndarray, center: tuple[float, float] = (0.0, 0.0)
) -> tuple[np.ndarray, np.ndarray]:
    """(radius, angle) around ``center``; the angle is in -pi..pi, 0 to the right."""
    dx, dy = x - float(center[0]), y - float(center[1])
    return length(dx, dy), np.arctan2(dy, dx)


def angle_between(a: np.ndarray, b: np.ndarray | float) -> np.ndarray:
    """Shortest signed turn from ``b`` to ``a``, in -pi..pi."""
    return (a - b + np.pi) % (2.0 * np.pi) - np.pi
