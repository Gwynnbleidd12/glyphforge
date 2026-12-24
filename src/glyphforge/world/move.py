"""Moving a round body through a map without entering its walls."""

from __future__ import annotations

import math

from glyphforge.world.map import Map, Point


def slide(world: Map, x: float, y: float, dx: float, dy: float, radius: float = 0.25) -> Point:
    """Where a body of ``radius`` (below 0.5) ends up when it tries to move by (dx, dy).

    It slides along walls and around corners. Long moves are made in several steps, so
    nothing is ever jumped over.
    """
    steps = max(1, math.ceil(math.hypot(dx, dy) / (0.5 * radius)))
    for _ in range(steps):
        x, y = _push_out(world, x + dx / steps, y + dy / steps, radius)
    return x, y


def _push_out(world: Map, x: float, y: float, radius: float) -> Point:
    for _ in range(3):  # being pushed out of one tile may push into another
        deepest, move = 1e-9, None
        row, col = world.tile(x, y)
        for r in range(row - 1, row + 2):
            for c in range(col - 1, col + 2):
                if not world.blocked(r, c):
                    continue
                # From the nearest point of the tile to the middle of the body.
                nx, ny = x - min(max(x, c), c + 1.0), y - min(max(y, r), r + 1.0)
                away = math.hypot(nx, ny)
                if radius - away > deepest and away > 0.0:
                    deepest, move = radius - away, (nx / away, ny / away)
        if move is None:
            break
        x, y = x + move[0] * deepest, y + move[1] * deepest
    return x, y
