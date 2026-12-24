"""You: walking, looking around, and the lantern."""

import math
from dataclasses import dataclass

from glyphforge.world import slide

from . import tuning as T


@dataclass
class Player:
    """Everything about the player. Plain numbers, so it can be saved."""

    x: float
    y: float
    angle: float
    lit: bool = True
    vx: float = 0.0
    vy: float = 0.0
    walked: float = 0.0  # tiles, moves the head
    pace: float = 0.0  # 0 standing .. 1 walking or running
    noise: float = 0.0  # seconds until the next loud step
    stepped: bool = False  # a foot came down in this tick
    running: bool = False

    def step(self, dt, keys, look, world):
        """Move by one tick. Returns True when a running step makes a noise."""
        self.angle += look[0] * T.SENSITIVITY
        ahead = ("w" in keys) - ("s" in keys)
        right = ("d" in keys) - ("a" in keys)
        size = math.hypot(ahead, right)
        running = size > 0.0 and ("left_shift" in keys or "right_shift" in keys)
        speed = (T.RUN if running else T.WALK) / size if size else 0.0
        c, s = math.cos(self.angle), math.sin(self.angle)
        k = 1.0 - math.exp(-3.0 * dt / T.START_TIME)
        self.vx += ((ahead * c - right * s) * speed - self.vx) * k
        self.vy += ((ahead * s + right * c) * speed - self.vy) * k
        x, y = slide(world, self.x, self.y, self.vx * dt, self.vy * dt, T.BODY)
        before = self.walked // (T.STRIDE / 2.0)
        moved = math.hypot(x - self.x, y - self.y)
        self.x, self.y = x, y
        self.walked += moved
        self.stepped = self.walked // (T.STRIDE / 2.0) != before
        self.running = running
        self.pace += (min(1.0, moved / (T.WALK * dt)) - self.pace) * min(1.0, 8.0 * dt)
        if not running or moved < 0.5 * T.WALK * dt:  # pushing against a wall is silent
            self.noise = 0.0
            return False
        self.noise -= dt
        if self.noise > 0.0:
            return False
        self.noise += T.NOISE_EVERY
        return True
