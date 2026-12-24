"""Who can see what: straight lines that walls block."""

from __future__ import annotations

import math

import numpy as np

from glyphforge.world.map import Map, Point


def sees(world: Map, a: Point, b: Point) -> bool:
    """True if nothing solid lies between two points. Exact: visits every tile on the way."""
    (ax, ay), (bx, by) = a, b
    dx, dy = bx - ax, by - ay
    row, col = world.tile(ax, ay)
    end = world.tile(bx, by)
    step_x, step_y = (1 if dx > 0 else -1), (1 if dy > 0 else -1)
    # Share of the way until the next vertical and the next horizontal border.
    next_x = ((col + (dx > 0)) - ax) / dx if dx else math.inf
    next_y = ((row + (dy > 0)) - ay) / dy if dy else math.inf
    while not world.blocked(row, col):
        if (row, col) == end or min(next_x, next_y) > 1.0:
            return True
        if next_x < next_y:
            col += step_x
            next_x += abs(1.0 / dx)
        else:
            row += step_y
            next_y += abs(1.0 / dy)
    return False


def clear(world: Map, a: Point, b: Point, radius: float) -> bool:
    """True if a body of ``radius`` can go straight from ``a`` to ``b``."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    size = math.hypot(dx, dy)
    if size < 1e-9:
        return True
    nx, ny = -dy / size * radius, dx / size * radius
    return all(
        sees(world, (a[0] + s * nx, a[1] + s * ny), (b[0] + s * nx, b[1] + s * ny))
        for s in (-1.0, 1.0)
    )


def lit(world: Map, light: Point, x: np.ndarray, y: np.ndarray, steps: int = 14) -> np.ndarray:
    """Which of many points a light reaches, same shape as ``x``, bool.

    It samples ``steps`` places on every line, so it is meant for lights that do not reach
    farther than a few tiles.
    """
    share = ((np.arange(steps, dtype=np.float32) + 0.5) / steps)[:, None]
    flat_x, flat_y = x.ravel(), y.ravel()
    cols = (light[0] + (flat_x - light[0]) * share).astype(np.int32)
    rows = (light[1] + (flat_y - light[1]) * share).astype(np.int32)
    height, width = world.shape
    np.clip(rows, 0, height - 1, out=rows)
    np.clip(cols, 0, width - 1, out=cols)
    return ~world.solid[rows, cols].any(axis=0).reshape(x.shape)
