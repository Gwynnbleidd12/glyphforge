"""Cell-level images: what a scene returns and what the GPU draws."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from glyphforge.color.palette import Palette

CLEAR = 65535  # glyph of overlay cells that let the picture through


@dataclass
class Frame:
    """The final cell grid, ready for the GPU.

    Characters make the picture: ``bg`` is one color for the whole grid, so no cell can be
    filled with a color of its own.
    """

    glyph: np.ndarray  # (rows, cols) uint16, index into GlyphAtlas; 0 = empty
    fg: np.ndarray  # (rows, cols, 3) float32 0..1
    bg: np.ndarray  # (3,) float32 0..1, the same behind every cell

    @property
    def shape(self) -> tuple[int, int]:
        """(rows, cols)."""
        return self.glyph.shape

    @classmethod
    def clear(cls, rows: int, cols: int, bg: np.ndarray | None = None) -> Frame:
        """An empty overlay; ``bg`` is the color behind its text."""
        return cls(
            glyph=np.full((rows, cols), CLEAR, dtype=np.uint16),
            fg=np.zeros((rows, cols, 3), dtype=np.float32),
            bg=np.zeros(3, dtype=np.float32) if bg is None else bg,
        )


@dataclass
class Shading:
    """What ``Scene.render`` returns.

    There is no background here on purpose: it is always ``palette.bg``.
    """

    luma: np.ndarray  # (rows, cols) float32 0..1, chooses the glyph
    color: np.ndarray | None = None  # (rows, cols, 3) float32; None -> palette.ramp(luma)
    glyph_override: np.ndarray | None = None  # (rows, cols) int32, -1 = use the mapper
    palette: Palette | None = None  # None -> the scene's palette
