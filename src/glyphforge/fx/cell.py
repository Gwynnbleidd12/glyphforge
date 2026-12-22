"""Effects on the final cells. They return a new Frame and never touch their input."""

from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar

import numpy as np

from glyphforge.core.frame import Frame
from glyphforge.fx.base import Effect


@dataclass(frozen=True)
class CellClock:
    """When a frame is drawn. The same tick always gives the same random pattern."""

    seed: int = 0
    tick: int = 0

    def rng(self, salt: int, hold: int = 1) -> np.random.Generator:
        """A generator that changes every ``hold`` ticks."""
        return np.random.default_rng((self.seed, self.tick // hold, salt))


def _take(frame: Frame, rows: np.ndarray, cols: np.ndarray) -> Frame:
    return Frame(frame.glyph[rows, cols], frame.fg[rows, cols], frame.bg[rows, cols])


@dataclass
class Drip(Effect):
    """The picture melts downwards, each column at its own pace."""

    length: float = 0.6  # longest drip at amount 1, as a share of the height
    softness: int = 5  # columns that move together

    def apply(self, frame: Frame, amount: float, clock: CellClock) -> Frame:
        """Shift every column down."""
        rows, cols = frame.shape
        noise = np.random.default_rng((clock.seed, 1)).random(cols + self.softness)
        kernel = np.ones(self.softness) / self.softness
        pace = np.convolve(noise, kernel, mode="same")[:cols]
        pace = (pace - pace.min()) / max(float(np.ptp(pace)), 1e-6)
        shift = (amount * self.length * rows * pace).astype(np.int32)
        source = np.maximum(np.arange(rows)[:, None] - shift, 0)
        return _take(frame, source, np.arange(cols)[None, :])


@dataclass
class RowGlitch(Effect):
    """Some rows jump sideways."""

    safe: ClassVar[float] = 0.25
    reach: float = 0.15  # furthest jump at amount 1, as a share of the width

    def apply(self, frame: Frame, amount: float, clock: CellClock) -> Frame:
        """Shift random rows, wrapping around."""
        rows, cols = frame.shape
        rng = clock.rng(2, hold=4)
        shift = rng.uniform(-1.0, 1.0, rows) * (rng.random(rows) < 0.6 * amount)
        shift = np.rint(shift * self.reach * amount * cols).astype(np.int32)
        source = (np.arange(cols)[None, :] - shift[:, None]) % cols
        return _take(frame, np.arange(rows)[:, None], source)


@dataclass
class Scramble(Effect):
    """Inked cells turn into random letters."""

    safe: ClassVar[float] = 0.25

    def apply(self, frame: Frame, amount: float, clock: CellClock) -> Frame:
        """Replace a random share of the glyphs; empty cells stay empty."""
        rng = clock.rng(3, hold=3)
        hit = (rng.random(frame.shape) < amount) & (frame.glyph > 0)
        noise = rng.integers(1, 95, frame.shape)  # the ASCII part of the charset
        return Frame(np.where(hit, noise, frame.glyph).astype(np.uint16), frame.fg, frame.bg)


@dataclass
class Flicker(Effect):
    """The light is unsteady."""

    safe: ClassVar[float] = 0.0

    def apply(self, frame: Frame, amount: float, clock: CellClock) -> Frame:
        """Darken everything by a random amount."""
        light = np.float32(1.0 - amount * clock.rng(4, hold=3).random())
        return Frame(frame.glyph, frame.fg * light, frame.bg * light)


@dataclass
class Fade(Effect):
    """Everything goes to black."""

    def apply(self, frame: Frame, amount: float, clock: CellClock) -> Frame:
        """Darken evenly; amount 1 is black."""
        light = np.float32(1.0 - amount)
        return Frame(frame.glyph, frame.fg * light, frame.bg * light)
