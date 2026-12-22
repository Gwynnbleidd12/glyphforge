"""Choose a glyph for every cell."""

from __future__ import annotations

import numpy as np

from glyphforge.glyphs.atlas import GlyphAtlas
from glyphforge.glyphs.ramp import RAMPS, Ramp


class LumaMapper:
    """Brighter cells get denser glyphs.

    ``hysteresis`` is in ramp steps (0..1): a cell keeps its previous glyph until its
    brightness is that far beyond the glyph's range. This stops shimmering.
    """

    def __init__(
        self, ramp: Ramp = RAMPS["classic"], gamma: float = 1.0, hysteresis: float = 0.25
    ) -> None:
        if not 0.0 <= hysteresis < 1.0:
            raise ValueError("hysteresis must be in 0..1")
        self.ramp = ramp
        self.gamma = gamma
        self.hysteresis = hysteresis
        self._levels: np.ndarray | None = None  # (rows, cols) int32, last frame
        self._bound: tuple[GlyphAtlas, Ramp, np.ndarray] | None = None

    def reset(self) -> None:
        """Forget the previous frame."""
        self._levels = None

    def map(self, luma: np.ndarray, atlas: GlyphAtlas) -> np.ndarray:
        """(rows, cols) float32 luma 0..1 -> (rows, cols) uint16 glyph indices."""
        if self._bound is None or self._bound[0] is not atlas or self._bound[1] is not self.ramp:
            self._bound = (atlas, self.ramp, self.ramp.indices(atlas))
            self._levels = None
        indices = self._bound[2]
        count = len(indices)
        position = (luma if self.gamma == 1.0 else luma**self.gamma) * count
        levels = np.minimum(position.astype(np.int32), count - 1)
        last = self._levels
        if last is not None and last.shape == levels.shape and self.hysteresis > 0.0:
            h = self.hysteresis
            keep = (position > last - h) & (position < last + 1 + h)
            levels = np.where(keep, last, levels)
        self._levels = levels
        return indices[levels]
