"""Shading -> Frame: glyph and color choice, shared by live and offline."""

from __future__ import annotations

import numpy as np

from glyphforge.core.frame import Frame, Shading
from glyphforge.glyphs.atlas import GlyphAtlas
from glyphforge.glyphs.mappers import LumaMapper
from glyphforge.scene.scene import Scene


class Composer:
    """Applies a scene's ramp and palette to what the scene returned."""

    def __init__(self, scene: Scene, atlas: GlyphAtlas) -> None:
        self.atlas = atlas
        self.palette = scene.palette
        self.mapper = LumaMapper(scene.ramp, scene.gamma, scene.hysteresis)

    def compose(self, shading: Shading) -> Frame:
        """Build the final cells. Raises ValueError if a shape is wrong."""
        luma = np.asarray(shading.luma, dtype=np.float32)
        if luma.ndim != 2:
            raise ValueError(f"Shading.luma must be (rows, cols), got {luma.shape}")
        luma = np.clip(np.nan_to_num(luma), 0.0, 1.0)
        glyph = self.mapper.map(luma, self.atlas)
        if shading.glyph_override is not None:
            override = shading.glyph_override
            glyph = np.where(override >= 0, override, glyph).astype(np.uint16)
        full = (*luma.shape, 3)
        color = self.palette.ramp(luma) if shading.color is None else shading.color
        bg = self.palette.bg if shading.bg is None else shading.bg
        return Frame(
            glyph=glyph,
            fg=np.broadcast_to(np.asarray(color, np.float32), full),
            bg=np.broadcast_to(np.asarray(bg, np.float32), full),
        )
