"""What all effects have in common."""

from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar


@dataclass
class Effect:
    """An effect with a strength."""

    safe: ClassVar[float] = 1.0  # largest amount under --reduced-flashing

    amount: float = 0.0

    def strength(self, reduced: bool = False) -> float:
        """The amount to use: 0..1, capped when flashing is reduced."""
        return min(self.safe if reduced else 1.0, max(0.0, float(self.amount)))
