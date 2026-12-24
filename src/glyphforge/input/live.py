"""Collects window events and hands them to the simulation, one tick at a time."""

from __future__ import annotations

from glyphforge.input.state import InputState, Press


class LiveInput:
    """A queue between the window and the fixed-rate simulation.

    Events may arrive at any time. Presses, releases, key presses and wheel movement are
    delivered to the next tick exactly once, even when both ends of a click fall between
    two ticks. So is the motion of a captured mouse. Positions are in scene units.
    """

    def __init__(self) -> None:
        self._cursor: tuple[float, float] | None = None
        self._buttons: set[str] = set()
        self._keys: set[str] = set()
        self._pressed: list[Press] = []
        self._released: list[Press] = []
        self._keys_pressed: set[str] = set()
        self._wheel = 0.0
        self._look = (0.0, 0.0)

    @property
    def holding(self) -> bool:
        """True while a mouse button is down."""
        return bool(self._buttons)

    def move(self, x: float, y: float) -> None:
        """The cursor is now at (x, y)."""
        self._cursor = (x, y)

    def leave(self) -> None:
        """The cursor left the window. Ignored during a drag, which may go outside."""
        if not self._buttons:
            self._cursor = None

    def press(self, button: str, x: float, y: float) -> None:
        """A mouse button went down."""
        self._cursor = (x, y)
        self._buttons.add(button)
        self._pressed.append((button, x, y))

    def release(self, button: str, x: float, y: float) -> None:
        """A mouse button went up."""
        self._cursor = (x, y)
        if button in self._buttons:
            self._buttons.remove(button)
            self._released.append((button, x, y))

    def scroll(self, amount: float) -> None:
        """The wheel moved."""
        self._wheel += amount

    def turn(self, dx: float, dy: float) -> None:
        """The captured mouse moved by this many of its own steps, right and down."""
        self._look = (self._look[0] + dx, self._look[1] + dy)

    def key_down(self, key: str) -> None:
        """A key went down."""
        self._keys.add(key)
        self._keys_pressed.add(key)

    def key_up(self, key: str) -> None:
        """A key went up."""
        self._keys.discard(key)

    def release_all(self) -> None:
        """Let go of everything, e.g. when the window loses focus and misses the releases."""
        x, y = self._cursor or (0.0, 0.0)
        for button in sorted(self._buttons):
            self.release(button, x, y)
        self._keys.clear()

    def discard_pending(self) -> None:
        """Forget undelivered events but keep what is held. Used when a pause ends."""
        self._pressed.clear()
        self._released.clear()
        self._keys_pressed.clear()
        self._wheel = 0.0
        self._look = (0.0, 0.0)

    def take(self, tick: int) -> InputState:
        """Everything since the previous tick."""
        state = InputState(
            cursor=self._cursor,
            buttons=frozenset(self._buttons),
            pressed=tuple(self._pressed),
            released=tuple(self._released),
            wheel=self._wheel,
            look=self._look,
            keys_down=frozenset(self._keys),
            keys_pressed=frozenset(self._keys_pressed),
        )
        self.discard_pending()
        return state
