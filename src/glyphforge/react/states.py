"""Named states with rules for moving between them."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

Action = Callable[[], None]
Guard = Callable[[], bool]


@dataclass(frozen=True)
class _State:
    enter: Action | None
    update: Action | None
    exit: Action | None
    min_time: float


class StateMachine:
    """One active state at a time.

    ::

        mood = StateMachine("calm")
        mood.add("calm")
        mood.add("angry", enter=self.roar, min_time=2.0)
        mood.when("calm", "angry", lambda: self.pain.value > 0.8)
        mood.when("angry", "calm", lambda: self.pain.value < 0.2)
        ...
        mood.step(ctx.dt)

    ``"*"`` as the source means any other state. Rules are tried in the order they were
    added, at most one transition happens per tick, and none before ``min_time`` is over.
    """

    def __init__(self, initial: str) -> None:
        self.state = initial
        self.previous: str | None = None
        self.time = 0.0  # seconds in the current state
        self._states: dict[str, _State] = {}
        self._rules: list[tuple[str, str, Guard]] = []
        self._entered = False

    def add(
        self,
        name: str,
        enter: Action | None = None,
        update: Action | None = None,
        exit: Action | None = None,
        min_time: float = 0.0,
    ) -> None:
        """Define a state."""
        self._states[name] = _State(enter, update, exit, min_time)

    def when(self, source: str, target: str, guard: Guard) -> None:
        """Go from ``source`` to ``target`` as soon as ``guard()`` is true."""
        for name in (source, target):
            if name != "*" and name not in self._states:
                raise ValueError(f"unknown state {name!r}")
        self._rules.append((source, target, guard))

    def go(self, name: str) -> None:
        """Change state now, ignoring rules and ``min_time``."""
        if name not in self._states:
            raise ValueError(f"unknown state {name!r}")
        self._run(self._states[self.state].exit)
        self.previous, self.state, self.time = self.state, name, 0.0
        self._entered = True
        self._run(self._states[name].enter)

    def step(self, dt: float) -> None:
        """Update the current state, then try the rules."""
        if self.state not in self._states:
            raise ValueError(f"unknown state {self.state!r}")
        if not self._entered:
            self._entered = True
            self._run(self._states[self.state].enter)
        self.time += dt
        self._run(self._states[self.state].update)
        if self.time + 1e-9 < self._states[self.state].min_time:
            return
        for source, target, guard in self._rules:
            if target != self.state and source in ("*", self.state) and guard():
                self.go(target)
                return

    @staticmethod
    def _run(action: Action | None) -> None:
        if action is not None:
            action()
