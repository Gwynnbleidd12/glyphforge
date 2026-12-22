"""Slow inner quantities."""

from __future__ import annotations


class Drive:
    """A mood-like value in 0..1, such as pain, trust or fatigue.

    It grows by ``rise`` per second while fed and returns to ``rest`` by ``decay`` per
    second otherwise. :meth:`add` changes it at once.
    """

    def __init__(
        self, rise: float = 0.5, decay: float = 0.1, rest: float = 0.0, value: float | None = None
    ) -> None:
        if rise < 0.0 or decay < 0.0:
            raise ValueError("rise and decay must not be negative")
        self.rise = rise
        self.decay = decay
        self.rest = rest
        self.value = rest if value is None else value

    def add(self, amount: float) -> None:
        """Push the value up or down, within 0..1."""
        self.value = min(1.0, max(0.0, self.value + amount))

    def step(self, dt: float, feed: float = 0.0) -> None:
        """Advance by ``dt`` seconds. ``feed`` 0..1 is how strongly the cause is present."""
        if feed > 0.0:
            self.add(self.rise * feed * dt)
        elif self.value > self.rest:
            self.value = max(self.rest, self.value - self.decay * dt)
        else:
            self.value = min(self.rest, self.value + self.decay * dt)
