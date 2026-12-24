"""Input that comes from a recording."""

from __future__ import annotations

from glyphforge.input.state import InputState
from glyphforge.record.recording import Recording, decode


class ReplayInput:
    """Says exactly what the hand did when the recording was made."""

    def __init__(self, recording: Recording) -> None:
        self._entries = recording.entries
        self._ticks = recording.ticks
        self._last = InputState()

    def take(self, tick: int) -> InputState:
        """Input for ``tick``; ticks must be asked for in order. Nothing after the end."""
        if tick > self._ticks:
            return InputState()
        self._last = decode(self._entries.get(tick, {}), self._last)
        return self._last
