"""Values and signals that depend on how long ago something happened."""

from __future__ import annotations

import math

_EPS = 1e-9  # sums of 1/60 are not exact


class Envelope:
    """A flash: rises to the trigger strength in ``attack`` seconds, then dies away.

    ``decay`` is the time until 1 % is left.
    """

    def __init__(self, attack: float = 0.02, decay: float = 0.4) -> None:
        if attack < 0.0 or decay <= 0.0:
            raise ValueError("attack must not be negative and decay must be positive")
        self.attack = attack
        self.decay = decay
        self.value = 0.0
        self._previous = 0.0
        self._peak = 0.0  # being climbed to; 0 while decaying

    def trigger(self, strength: float = 1.0) -> None:
        """Start again. A weaker trigger never cuts a stronger one short."""
        self._peak = max(strength, self.value, self._peak)

    def step(self, dt: float) -> None:
        """Advance by ``dt`` seconds."""
        self._previous = self.value
        if self._peak > 0.0:
            rise = self._peak if self.attack <= dt else self._peak * dt / self.attack
            self.value = min(self._peak, self.value + rise)
            if self.value >= self._peak - _EPS:
                self._peak = 0.0
        else:
            self.value *= math.exp(-math.log(100.0) * dt / self.decay)
            if self.value < 1e-4:
                self.value = 0.0

    def at(self, alpha: float) -> float:
        """Value between the previous tick (0) and the current one (1), for rendering."""
        return self._previous + (self.value - self._previous) * alpha


class Cooldown:
    """Lets something happen at most once every ``seconds``."""

    def __init__(self, seconds: float) -> None:
        self.seconds = seconds
        self.remaining = 0.0

    @property
    def ready(self) -> bool:
        """True when :meth:`trigger` would succeed."""
        return self.remaining <= _EPS

    def trigger(self) -> bool:
        """True and start waiting if ready; otherwise False."""
        if not self.ready:
            return False
        self.remaining = self.seconds
        return True

    def step(self, dt: float) -> None:
        """Advance by ``dt`` seconds."""
        self.remaining = max(0.0, self.remaining - dt)


class After:
    """Fires once, ``seconds`` after :meth:`start`."""

    def __init__(self, seconds: float) -> None:
        self.seconds = seconds
        self.remaining: float | None = None

    @property
    def active(self) -> bool:
        """True while waiting to fire."""
        return self.remaining is not None

    def start(self, seconds: float | None = None) -> None:
        """Start or restart the wait."""
        self.remaining = self.seconds if seconds is None else seconds

    def cancel(self) -> None:
        """Do not fire."""
        self.remaining = None

    def step(self, dt: float) -> bool:
        """Advance by ``dt`` seconds; True in the one tick when the time is up."""
        if self.remaining is None:
            return False
        self.remaining -= dt
        if self.remaining > _EPS:
            return False
        self.remaining = None
        return True
