"""Where a landscape is seen from. x is right, y is up, z comes toward the start camera."""

from __future__ import annotations

import math
from dataclasses import dataclass

Vec3 = tuple[float, float, float]


def _dot(a: Vec3, b: Vec3) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


@dataclass(frozen=True)
class Camera:
    """An eye with a direction. ``yaw`` 0 looks along -z and grows to the right; a positive
    ``pitch`` looks up. ``fov`` is the tangent of half the vertical angle."""

    eye: Vec3
    yaw: float
    pitch: float
    fov: float = 0.45

    @property
    def forward(self) -> Vec3:
        c = math.cos(self.pitch)
        return math.sin(self.yaw) * c, math.sin(self.pitch), -math.cos(self.yaw) * c

    @property
    def right(self) -> Vec3:
        return math.cos(self.yaw), 0.0, math.sin(self.yaw)

    @property
    def up(self) -> Vec3:
        s = math.sin(self.pitch)
        return -math.sin(self.yaw) * s, math.cos(self.pitch), math.cos(self.yaw) * s

    def project(self, point: Vec3) -> tuple[float, float, float]:
        """(x, y, depth) in scene units: origin at the center, y down, half the height is 1.

        x and y mean nothing when the depth is not positive.
        """
        d = (point[0] - self.eye[0], point[1] - self.eye[1], point[2] - self.eye[2])
        depth = _dot(d, self.forward)
        k = 1.0 / (self.fov * depth) if depth > 1e-6 else 0.0
        return _dot(d, self.right) * k, -_dot(d, self.up) * k, depth

    def drift(self, before: Camera, depth: float) -> tuple[float, float]:
        """How far a surface ``depth`` in front of ``before`` has moved on the screen since.

        Added up over time this lets the grid of letters travel with the landscape, so that
        turning the camera does not make every letter jump from cell to cell.
        """
        f = before.forward
        point = tuple(e + depth * a for e, a in zip(before.eye, f, strict=True))
        x, y, z = self.project(point)
        return (x, y) if z > 0.1 * depth else (0.0, 0.0)
