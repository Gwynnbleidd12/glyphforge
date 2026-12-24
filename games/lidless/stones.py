"""Stones: they lie somewhere, are carried, fly, and make a noise where they come down."""

import math
from dataclasses import dataclass

from . import tuning as T

HAND = 0.55  # they leave the hand this high above the floor
CEILING = 0.95
RADIUS = 0.08
RESTS = 0.25  # slower than this and it lies still


@dataclass
class Stone:
    """One stone. Plain numbers, so it can be saved. ``z`` is its height above the floor."""

    x: float
    y: float
    z: float = 0.0
    vx: float = 0.0
    vy: float = 0.0
    vz: float = 0.0
    flies: bool = False
    landed: bool = True  # it has touched the floor since it was thrown

    def throw(self, x, y, angle):
        """Let it go from a place towards ``angle``."""
        self.x, self.y, self.z = x, y, HAND
        self.vx, self.vy = T.THROW * math.cos(angle), T.THROW * math.sin(angle)
        self.vz, self.flies, self.landed = T.THROW_UP, True, False

    def step(self, dt, world):
        """Fly for one tick. Returns "land" when it comes down, "knock" on a wall, or None."""
        if not self.flies:
            return None
        what = None
        x, y = self.x + self.vx * dt, self.y + self.vy * dt
        edge_x, edge_y = math.copysign(RADIUS, self.vx), math.copysign(RADIUS, self.vy)
        if world.blocked(*world.tile(x + edge_x, self.y)):
            x, self.vx, what = self.x, -T.BOUNCE * self.vx, "knock"
        if world.blocked(*world.tile(x, y + edge_y)):
            y, self.vy, what = self.y, -T.BOUNCE * self.vy, "knock"
        self.x, self.y = x, y
        self.vz -= T.STONE_FALLS * dt
        self.z += self.vz * dt
        if self.z > CEILING:
            self.z, self.vz = CEILING, min(0.0, self.vz)
        if self.z <= 0.0:
            self.z, self.vz = 0.0, -T.BOUNCE * self.vz
            self.vx, self.vy = T.BOUNCE * self.vx, T.BOUNCE * self.vy
            if not self.landed:
                self.landed, what = True, "land"
            if math.hypot(self.vx, self.vy) < RESTS:
                self.vx = self.vy = self.vz = 0.0
                self.flies = False
        return what
