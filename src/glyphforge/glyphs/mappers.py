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


class EdgeMapper:
    """Draws outlines: where luma changes sharply it uses ``| / - \\``.

    Everywhere else ``base`` chooses the glyph. ``threshold`` is the change of luma over
    about one cell that counts as an edge.
    """

    def __init__(self, base: LumaMapper, threshold: float = 0.2) -> None:
        self.base = base
        self.threshold = threshold

    def map(self, luma: np.ndarray, atlas: GlyphAtlas) -> np.ndarray:
        """(rows, cols) float32 luma 0..1 -> (rows, cols) uint16 glyph indices."""
        glyph = self.base.map(luma, atlas)
        p = np.pad(luma, 1, mode="edge")
        # Sobel: difference along one axis, smoothed along the other.
        dx = p[:, 2:] - p[:, :-2]
        dy = p[2:] - p[:-2]
        gx = (dx[:-2] + 2.0 * dx[1:-1] + dx[2:]) / 8.0
        gy = (dy[:, :-2] + 2.0 * dy[:, 1:-1] + dy[:, 2:]) / 8.0
        strong = gx * gx + gy * gy > self.threshold**2
        # The angle must be measured in pixels, and cells are taller than wide.
        angle = np.arctan2(gy[strong] / atlas.cell[1], gx[strong] / atlas.cell[0])
        octant = np.rint(angle * (4.0 / np.pi)).astype(np.int32) % 4
        glyph[strong] = atlas.encode("|/-\\")[octant]
        return glyph
