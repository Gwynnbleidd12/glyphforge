"""Cell-level images: what a scene returns and what the GPU draws."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass
class Frame:
    """The final cell grid, ready for the GPU."""

    glyph: np.ndarray  # (rows, cols) uint16, index into GlyphAtlas; 0 = empty
    fg: np.ndarray  # (rows, cols, 3) float32 0..1
    bg: np.ndarray  # (rows, cols, 3) float32 0..1

    @property
    def shape(self) -> tuple[int, int]:
        """(rows, cols)."""
        return self.glyph.shape


@dataclass
class Shading:
    """What ``Scene.render`` returns."""

    luma: np.ndarray  # (rows, cols) float32 0..1, chooses the glyph
    color: np.ndarray | None = None  # (rows, cols, 3) float32; None -> palette.ramp(luma)
    bg: np.ndarray | None = None  # broadcastable to (rows, cols, 3); None -> palette.bg
    glyph_override: np.ndarray | None = None  # (rows, cols) int32, -1 = use the mapper
