"""The knight: walking, wading, his cape, and the rings he leaves on the water."""

import math

import numpy as np

from glyphforge.react import Spring2

from . import tuning as T
from .shore import WATER, collide

TALL = 1.3  # the size of the body compared with the numbers in knight.glsl
HIP, BONE = 0.78, 0.372  # height of the hip and length of half a leg
BLADE_MIDDLE = (1.03, 1.53, 0.354)
CYCLE = 4.0 * T.STEP * TALL  # meters for two steps, so that a foot on the ground stays there
RINGS = 16


def _ease(rate, dt):
    return 1.0 - math.exp(-dt / rate)


def turn_to(angle, goal):
    """The shortest way from one angle to another, in -pi..pi."""
    return (goal - angle + math.pi) % (2.0 * math.pi) - math.pi


def leg(side, u, pace, drop):
    """Ankle and knee, as he sees them, at the moment ``u`` (0..1) of a cycle of two steps.

    In the first half the foot is on the ground and goes back as fast as he moves forward; in
    the second half it swings to the front.
    """
    u %= 1.0
    if u < 0.5:
        along, high = T.STEP * (1.0 - 4.0 * u), 0.0
    else:
        s = (u - 0.5) * 2.0
        along = -T.STEP * math.cos(math.pi * s)
        high = T.LIFT * math.sin(math.pi * s)
    z, y = along * pace, 0.05 + high * pace
    x = side * (0.20 - 0.08 * pace)
    hip = HIP - drop
    length = math.hypot(z, hip - y)
    if length > 1.98 * BONE:  # the heel comes up instead of the leg getting longer
        y = hip - math.sqrt(max((1.98 * BONE) ** 2 - z * z, 0.0))
        length = 1.98 * BONE
    bend = math.sqrt(max(BONE**2 - length**2 / 4.0, 0.0))
    knee_z = z / 2.0 + bend * (hip - y) / length
    knee_y = (hip + y) / 2.0 + bend * z / length
    return (x, y, z), (side * (0.17 - 0.05 * pace), knee_y, knee_z)


class Knight:
    """His state. ``pose`` is what is drawn, between two ticks."""

    def __init__(self, x=-0.9, z=3.5, turn=2.45):
        self.x, self.z, self.turn = x, z, turn
        self.y = 0.0
        self.vx = self.vz = 0.0
        self.walked = 0.0  # meters, moves the legs
        self.pace = 0.0  # 0 standing .. 1 walking
        self.cape = Spring2(T.CAPE_FREQ, T.CAPE_DAMPING)
        self.rings = np.zeros((RINGS, 4), np.float32)  # x, z, time of birth, strength
        self._next = 0  # ring to replace
        self._rest = 0.0
        self.splashed = False  # a foot came down in water in this tick
        self._before = self._now = None

    def place(self, ground):
        """Put him on the ground without any movement."""
        self.y = self._stand(ground)
        self.cape.snap(self._cape_goal(0.0))
        self._before = self._now = self._numbers()

    def step(self, dt, t, wish, ground):
        """One tick. ``wish`` is the wanted direction in the world, at most 1 long."""
        shore = ground.shore(self.x, self.z)
        wet = min(max(-shore / 0.4, 0.0), 1.0)
        speed = T.WALK * (1.0 - (1.0 - T.WADE) * wet)
        moving = math.hypot(*wish) > 0.05
        k = _ease((T.START_TIME if moving else T.STOP_TIME) / 2.0, dt)
        self.vx += (wish[0] * speed - self.vx) * k
        self.vz += (wish[1] * speed - self.vz) * k
        if moving:
            goal = math.atan2(-wish[0], wish[1])
            self.turn += turn_to(self.turn, goal) * _ease(T.TURN_TIME, dt)
        x, z = collide(ground, self.x + self.vx * dt, self.z + self.vz * dt, T.BODY, T.DEEP)
        self.vx, self.vz = (x - self.x) / dt, (z - self.z) / dt  # a wall takes the speed away
        moved = math.hypot(x - self.x, z - self.z)
        self.x, self.z = x, z
        self.y += (self._stand(ground) - self.y) * _ease(0.10, dt)

        half = CYCLE / 2.0
        foot = int(self.walked // half)
        self.walked += moved
        self.pace += (min(moved / (0.55 * T.WALK * dt), 1.0) - self.pace) * _ease(0.12, dt)
        self.splashed = False
        if ground.shore(x, z) < -0.03:
            if int(self.walked // half) != foot:
                side = 0.16 if foot % 2 else -0.16
                c, s = math.cos(self.turn), math.sin(self.turn)
                self._ring(x + c * side * TALL, z + s * side * TALL, t, T.RING_STEP)
                self.splashed = True
                self._rest = 0.0
            elif self.pace < 0.2:
                self._rest += dt
                if self._rest >= T.RING_REST:
                    self._rest -= T.RING_REST
                    self._ring(x, z, t, T.RING_STILL)
        self.cape.target = self._cape_goal(t)
        self.cape.step(dt)
        self._before, self._now = self._now, self._numbers()

    def pose(self, alpha):
        """Everything knight.glsl needs, ``alpha`` of the way from the last tick to this one."""
        x, y, z, turn, walked, pace, cx, cz = self._before + (self._now - self._before) * alpha
        u = walked / CYCLE
        drop = T.DROP * pace * (1.0 + 0.4 * math.cos(4.0 * math.pi * u))
        legs = [leg(-1, u, pace, drop), leg(1, u + 0.5, pace, drop)]
        c, s = math.cos(turn), math.sin(turn)
        bx, by, bz = (v * TALL for v in BLADE_MIDDLE)
        size = math.hypot(cx, cz)
        k = min(1.0, 0.62 / size) if size > 0.0 else 1.0  # the cloth is only so long
        cx, cz = cx * k, cz * k
        return {
            "knight": (x, y, z),
            "turn": turn,
            "feet": [foot for foot, _ in legs],
            "knees": [knee for _, knee in legs],
            "hips": drop,
            "lean": T.LEAN * pace,
            "swing": pace * math.cos(2.0 * math.pi * u),
            "pace": pace,
            "cape": (c * cx + s * cz, -s * cx + c * cz),
            "lamp": (x + c * bx - s * bz, y + by, z + s * bx + c * bz),
        }

    def ripples(self, t):
        """(16, 4) float32 for the shader: x, z, age, strength."""
        out = self.rings.copy()
        out[:, 2] = np.maximum(t - self.rings[:, 2], 0.0)
        return out

    def _numbers(self):
        return np.array(
            [self.x, self.y, self.z, self.turn, self.walked, self.pace, *self.cape.value]
        )

    def _stand(self, ground):
        return max(ground.height(self.x, self.z), WATER - T.SINK)

    def _cape_goal(self, t):
        gust = math.sin(t * 0.9) + 0.6 * math.sin(t * 2.3 + 1.0)
        wind = T.CAPE_WIND + T.CAPE_GUST * max(gust, 0.0)
        return wind - self.vx * T.CAPE_DRAG, 0.35 * wind - self.vz * T.CAPE_DRAG

    def _ring(self, x, z, t, strength):
        self.rings[self._next] = x, z, t, strength
        self._next = (self._next + 1) % RINGS
