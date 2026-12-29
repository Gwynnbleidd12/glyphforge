"""The camera: slow and heavy, behind the knight, turned by the mouse."""

import math

import numpy as np

from glyphforge.landscape import Camera
from glyphforge.react import Spring

from . import tuning as T
from .knight import turn_to
from .shore import free_distance


class Follow:
    """Looks past the knight's right shoulder. ``yaw`` and ``height`` are angles."""

    def __init__(self, x, y, z, yaw=T.START_YAW, height=T.START_HEIGHT):
        self.yaw, self.height = yaw, height  # where the mouse wants it
        self._spot = [Spring(T.FOLLOW_FREQ, 1.0, v) for v in (x, y, z)]
        self._angles = [Spring(T.TURN_FREQ, 1.0, v) for v in (yaw, height)]
        self._distance = Spring(2.0, 1.0, T.DISTANCE)
        self._still = 0.0  # seconds without the mouse
        self.drift = np.zeros(2)  # see Camera.drift
        self._before = self._now = self._numbers()

    def step(self, dt, look, knight):
        """One tick, after the knight moved."""
        self.yaw += look[0] * T.MOUSE
        self.height += look[1] * T.MOUSE
        self.height = min(max(self.height, T.LOWEST), T.HIGHEST)
        self._still = 0.0 if any(look) else self._still + dt
        speed = math.hypot(knight.vx, knight.vz)
        if self._still > T.BEHIND_AFTER and speed > 0.5:
            off = turn_to(self.yaw, math.atan2(knight.vx, -knight.vz))
            if abs(off) < 2.2:  # walking toward the camera keeps it where it is
                self.yaw += off * (1.0 - math.exp(-T.BEHIND_RATE * dt))
        for spring, goal in zip(self._spot, (knight.x, knight.y, knight.z), strict=True):
            spring.target = goal
            spring.step(dt)
        for spring, goal in zip(self._angles, (self.yaw, self.height), strict=True):
            spring.target = goal
            spring.step(dt)
        yaw, height = (a.value for a in self._angles)
        x, _, z = (s.value for s in self._spot)
        flat = math.cos(height)
        free = free_distance(x, z, -math.sin(yaw), math.cos(yaw), T.DISTANCE * flat) / flat
        self._distance.target = free
        if free < self._distance.value:  # get out of a tree quickly, return slowly
            self._distance.step(dt)
            self._distance.step(dt)
        self._distance.step(dt)
        old = self._camera(self._now)
        self._before = self._now
        self._now = self._numbers()
        self.drift += self._camera(self._now).drift(old, T.LETTER_DEPTH)
        self._now[6:] = self.drift

    def at(self, alpha):
        """(Camera, drift) between the last tick and this one."""
        now = self._before + (self._now - self._before) * alpha
        return self._camera(now), (float(now[6]), float(now[7]))

    def heading(self):
        """Unit vectors on the ground: away from the camera, and to its right."""
        yaw = self._angles[0].value
        return (math.sin(yaw), -math.cos(yaw)), (math.cos(yaw), math.sin(yaw))

    def _numbers(self):
        spot = (s.value for s in self._spot)
        angles = (a.value for a in self._angles)
        return np.array([*spot, *angles, self._distance.value, *self.drift])

    @staticmethod
    def _camera(numbers):
        x, y, z, yaw, height, distance = numbers[:6].tolist()
        side = T.SIDE * min(1.0, distance / T.DISTANCE)
        flat, up = distance * math.cos(height), distance * math.sin(height)
        c, s = math.cos(yaw), math.sin(yaw)
        eye = (x + c * side - s * flat, y + T.LOOK_AT + up, z + s * side + c * flat)
        return Camera(eye, yaw, T.TILT - height, T.VIEW)
