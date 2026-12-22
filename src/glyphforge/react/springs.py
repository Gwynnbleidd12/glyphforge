"""Damped springs, solved exactly, so they stay stable for any frequency and time step."""

from __future__ import annotations

import math
from functools import lru_cache


@lru_cache(maxsize=256)
def _transition(freq: float, damping: float, dt: float) -> tuple[float, float, float, float]:
    """Matrix taking (offset, velocity) over ``dt`` for x'' = -w^2 x - 2 z w x'."""
    w = 2.0 * math.pi * freq
    z = damping
    if abs(z - 1.0) < 1e-4:  # critical
        e = math.exp(-w * dt)
        return e * (1.0 + w * dt), e * dt, -e * w * w * dt, e * (1.0 - w * dt)
    if z < 1.0:  # rings
        wd = w * math.sqrt(1.0 - z * z)
        e = math.exp(-z * w * dt)
        c, s = e * math.cos(wd * dt), e * math.sin(wd * dt) / wd
    else:  # creeps; written with decaying exponentials only, so it cannot overflow
        wd = w * math.sqrt(z * z - 1.0)
        slow, fast = math.exp((wd - z * w) * dt), math.exp((-wd - z * w) * dt)
        c, s = 0.5 * (slow + fast), 0.5 * (slow - fast) / wd
    return c + z * w * s, s, -w * w * s, c - z * w * s


class Spring:
    """A number that chases ``target`` with weight.

    ``freq`` is in Hz (higher = faster). ``damping`` is the damping ratio:
    below 1 it overshoots and rings, 1 settles as fast as possible without overshoot.
    """

    def __init__(self, freq: float, damping: float, value: float = 0.0) -> None:
        if freq <= 0.0 or damping < 0.0:
            raise ValueError("freq must be positive and damping must not be negative")
        self.freq = freq
        self.damping = damping
        self.snap(value)

    def snap(self, value: float) -> None:
        """Jump to ``value`` and stay there."""
        self.target = float(value)
        self.value = float(value)
        self.velocity = 0.0
        self._previous = float(value)

    def kick(self, velocity: float) -> None:
        """Add a sudden velocity, in units per second."""
        self.velocity += velocity

    def step(self, dt: float) -> None:
        """Advance by ``dt`` seconds."""
        a, b, c, d = _transition(self.freq, self.damping, dt)
        offset = self.value - self.target
        self._previous = self.value
        self.value = self.target + a * offset + b * self.velocity
        self.velocity = c * offset + d * self.velocity

    def at(self, alpha: float) -> float:
        """Value between the previous tick (0) and the current one (1), for rendering."""
        return self._previous + (self.value - self._previous) * alpha


class Spring2:
    """A 2D point that chases ``target`` with weight. See :class:`Spring`."""

    def __init__(
        self, freq: float, damping: float, value: tuple[float, float] = (0.0, 0.0)
    ) -> None:
        self._x = Spring(freq, damping, value[0])
        self._y = Spring(freq, damping, value[1])

    @property
    def target(self) -> tuple[float, float]:
        """The point being chased."""
        return self._x.target, self._y.target

    @target.setter
    def target(self, point: tuple[float, float]) -> None:
        self._x.target, self._y.target = float(point[0]), float(point[1])

    @property
    def value(self) -> tuple[float, float]:
        """Current position."""
        return self._x.value, self._y.value

    @property
    def velocity(self) -> tuple[float, float]:
        """Current velocity in units per second."""
        return self._x.velocity, self._y.velocity

    def snap(self, point: tuple[float, float]) -> None:
        """Jump to ``point`` and stay there."""
        self._x.snap(point[0])
        self._y.snap(point[1])

    def kick(self, velocity: tuple[float, float]) -> None:
        """Add a sudden velocity."""
        self._x.kick(velocity[0])
        self._y.kick(velocity[1])

    def step(self, dt: float) -> None:
        """Advance by ``dt`` seconds."""
        self._x.step(dt)
        self._y.step(dt)

    def at(self, alpha: float) -> tuple[float, float]:
        """Position between the previous tick (0) and the current one (1), for rendering."""
        return self._x.at(alpha), self._y.at(alpha)
