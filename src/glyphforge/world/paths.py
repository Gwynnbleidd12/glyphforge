"""Shortest ways through a map, by breadth-first search over its tiles."""

from __future__ import annotations

from collections import deque

import numpy as np

from glyphforge.world.map import Map, Point


def steps_to(world: Map, goal: Point) -> np.ndarray:
    """(rows, cols) int32: tiles to walk from everywhere to ``goal``, -1 where impossible.

    Remembered per goal tile, so asking again costs nothing. Do not change the result.
    """
    start = world.tile(*goal)
    known = world.cache.get(start)
    if known is not None:
        return known
    steps = np.full(world.shape, -1, np.int32)
    if not world.blocked(*start):
        steps[start] = 0
        queue = deque([start])
        while queue:
            row, col = queue.popleft()
            for tile in ((row, col + 1), (row + 1, col), (row, col - 1), (row - 1, col)):
                if steps[tile] < 0 and not world.solid[tile]:
                    steps[tile] = steps[row, col] + 1
                    queue.append(tile)
    world.cache[start] = steps
    return steps


def path(world: Map, start: Point, goal: Point) -> list[Point]:
    """Centers of the tiles from ``start`` to ``goal``, both included; empty if there is none."""
    steps = steps_to(world, goal)
    row, col = world.tile(*start)
    if world.blocked(row, col) or steps[row, col] < 0:
        return []
    way = [(col + 0.5, row + 0.5)]
    while steps[row, col] > 0:
        for r, c in ((row, col + 1), (row + 1, col), (row, col - 1), (row - 1, col)):
            if steps[r, c] == steps[row, col] - 1:
                row, col = r, c
                break
        way.append((col + 0.5, row + 0.5))
    return way
