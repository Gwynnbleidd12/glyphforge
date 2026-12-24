"""Stone doors. They rise for whoever comes close and sink again when nobody is there.

A door that is down stops light, sight and bodies. Paths and noise ignore doors, because
everybody can open them.
"""

import math
from dataclasses import replace

import numpy as np

from . import tuning as T

SIGHT = 0.4  # raised this far, one can see through
PASS = 0.85  # and walk through


class Doors:
    """How far every door is raised, 0..1, and what is solid because of it."""

    def __init__(self, level):
        self.level = level
        self.raised = [0.0] * len(level.doors)
        self.last = list(self.raised)
        self.wait = [0.0] * len(level.doors)  # seconds until it sinks
        self.block = None  # (x, y) of the Still One, solid like a wall
        self.maps = {}

    def step(self, dt, bodies):
        """Move all doors. Returns ``(place, opens)`` for every door that starts to move."""
        moved = []
        self.last = list(self.raised)
        for i, place in enumerate(self.level.doors):
            if any(math.dist(place, body) < T.DOOR_REACH for body in bodies):
                self.wait[i] = T.DOOR_WAIT
                if self.raised[i] == 0.0:
                    moved.append((place, True))
            else:
                self.wait[i] = max(0.0, self.wait[i] - dt)
                if self.wait[i] == 0.0 and self.raised[i] == 1.0:
                    moved.append((place, False))
            way = 1.0 if self.wait[i] > 0.0 else -1.0
            self.raised[i] = min(1.0, max(0.0, self.raised[i] + way * dt / T.DOOR_TIME))
        return moved

    def at(self, alpha):
        """How far they are raised between two ticks."""
        return [a + (b - a) * alpha for a, b in zip(self.last, self.raised, strict=True)]

    @property
    def sight(self):
        """The map for eyes and lamps."""
        return self.closed(tuple(r < SIGHT for r in self.raised))

    @property
    def ways(self):
        """The map for finding a way: every door open, the Still One in it."""
        return self.level.map if self.block is None else self.closed((False,) * len(self.raised))

    @property
    def bodies(self):
        """The map for walking."""
        return self.closed(tuple(r < PASS for r in self.raised))

    def closed(self, down):
        """The map with the doors in ``down`` and the Still One as walls. Kept: they are few."""
        key = (down, self.block)
        if key not in self.maps:
            solid = self.level.map.solid.copy()
            for place, shut in zip(self.level.doors, down, strict=True):
                solid[self.level.map.tile(*place)] |= shut
            if self.block is not None:
                solid[self.level.map.tile(*self.block)] = True
            self.maps[key] = replace(self.level.map, solid=np.asarray(solid), cache={})
        return self.maps[key]
