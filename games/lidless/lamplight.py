"""The light of lamps that never move, worked out once and then only looked up.

For every lamp there is a small picture of the map from above that says how much of its light
falls where. It changes only when a wall does, which is when a door opens or shuts.
"""

import numpy as np

from glyphforge.world import lit

from . import tuning as T

FINE = 16  # dots per tile
KEPT = 32  # how many states of the doors are remembered
OFF = 0.7 / FINE  # a point on a wall is looked up this far in front of it


class LampLight:
    """Where the lamps of one level shine."""

    def __init__(self, lamps):
        self.lamps = lamps
        self.known = {}

    def spread(self, world):
        """(lamps, rows * FINE, cols * FINE) float32, 0..1, for one state of the doors."""
        key = world.solid.tobytes()
        if key not in self.known:
            if len(self.known) >= KEPT:
                self.known.clear()
            rows, cols = world.shape
            y, x = np.mgrid[0 : rows * FINE, 0 : cols * FINE].astype(np.float32)
            x, y = (x + 0.5) / FINE, (y + 0.5) / FINE
            out = np.zeros((len(self.lamps), *x.shape), np.float32)
            for light, (px, py) in zip(out, self.lamps, strict=True):
                away = ((x - px) ** 2 + (y - py) ** 2) / T.LAMP_RADIUS**2
                near = away < 1.0
                shows = lit(world, (px, py), x[near], y[near], steps=24)
                light[near] = (1.0 - away[near]) ** 2 * shows
            self.known[key] = out
        return self.known[key]

    def on(self, view, world, power):
        """The light on every cell of a view. ``power`` has one number per lamp.

        Returns the (row, column) indices of the lit cells and (n,) float32 light, or None.
        """
        if not any(power):
            return None
        light = np.tensordot(np.array(power, np.float32), self.spread(world), 1)
        at = np.nonzero(view.wall | view.floor)
        x, y = view.x[at], view.y[at]
        wall = view.wall[at]
        ray_x, ray_y = np.sign(view.ray_x)[at[1]], np.sign(view.ray_y)[at[1]]
        side = np.broadcast_to(view.side, view.wall.shape)[at]
        x = x - OFF * ray_x * (wall & ~side)
        y = y - OFF * ray_y * (wall & side)
        rows, cols = light.shape
        found = light[
            np.clip((y * FINE).astype(np.int32), 0, rows - 1),
            np.clip((x * FINE).astype(np.int32), 0, cols - 1),
        ]
        some = found > 0.004
        return (at[0][some], at[1][some]), found[some]
