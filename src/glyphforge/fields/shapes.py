"""Signed distances: negative inside, positive outside, in scene units."""

from __future__ import annotations

import numpy as np

Point = tuple[float, float]


def circle(x: np.ndarray, y: np.ndarray, center: Point, radius: float) -> np.ndarray:
    """Distance to a circle."""
    dx, dy = x - float(center[0]), y - float(center[1])
    return np.sqrt(dx * dx + dy * dy) - radius


def ellipse(x: np.ndarray, y: np.ndarray, center: Point, radii: Point) -> np.ndarray:
    """Distance to an axis-aligned ellipse. Exact on the outline, approximate elsewhere."""
    a, b = float(radii[0]), float(radii[1])
    dx, dy = x - float(center[0]), y - float(center[1])
    k0 = np.sqrt((dx / a) ** 2 + (dy / b) ** 2)
    k1 = np.sqrt((dx / (a * a)) ** 2 + (dy / (b * b)) ** 2)
    return np.where(k1 > 1e-6, k0 * (k0 - 1.0) / np.maximum(k1, 1e-6), -min(a, b))


def box(
    x: np.ndarray, y: np.ndarray, center: Point, half_size: Point, rounding: float = 0.0
) -> np.ndarray:
    """Distance to an axis-aligned box, optionally with round corners."""
    dx = np.abs(x - float(center[0])) - (half_size[0] - rounding)
    dy = np.abs(y - float(center[1])) - (half_size[1] - rounding)
    ox, oy = np.maximum(dx, 0.0), np.maximum(dy, 0.0)
    return np.sqrt(ox * ox + oy * oy) + np.minimum(np.maximum(dx, dy), 0.0) - rounding


def segment(
    x: np.ndarray, y: np.ndarray, start: Point, end: Point, radius: float = 0.0
) -> np.ndarray:
    """Distance to a line segment with thickness ``radius``."""
    ax, ay = float(start[0]), float(start[1])
    bx, by = float(end[0]) - ax, float(end[1]) - ay
    px, py = x - ax, y - ay
    k = np.clip((px * bx + py * by) / max(bx * bx + by * by, 1e-12), 0.0, 1.0)
    px, py = px - k * bx, py - k * by
    return np.sqrt(px * px + py * py) - radius


def smooth_union(a: np.ndarray, b: np.ndarray, blend: float) -> np.ndarray:
    """Join two shapes; ``blend`` is the size of the fillet between them."""
    h = np.maximum(blend - np.abs(a - b), 0.0) / blend
    return np.minimum(a, b) - h * h * blend * 0.25
