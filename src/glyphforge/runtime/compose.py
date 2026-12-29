"""Shading -> Frame: glyphs, colors and cell effects, shared by live and offline."""

from __future__ import annotations

import numpy as np

from glyphforge.core.frame import Frame, Shading
from glyphforge.fx import CellClock, Fx
from glyphforge.fx.safety import FlashGuard
from glyphforge.glyphs.atlas import GlyphAtlas
from glyphforge.glyphs.mappers import EdgeMapper, LumaMapper
from glyphforge.landscape.land import Landscape
from glyphforge.scene.scene import Scene


class Composer:
    """Applies a scene's ramp, palette and cell effects to what the scene returned."""

    def __init__(self, scene: Scene, atlas: GlyphAtlas, reduced_flashing: bool = False) -> None:
        self.atlas = atlas
        self.reduced_flashing = reduced_flashing
        self.palette = scene.palette
        self.mapper: LumaMapper | EdgeMapper = LumaMapper(scene.ramp, scene.gamma, scene.hysteresis)
        if scene.edges is not None:
            self.mapper = EdgeMapper(self.mapper, scene.edges)
        self._guard = FlashGuard()

    def compose(
        self,
        shading: Shading | Landscape,
        fx: Fx | None = None,
        clock: CellClock | None = None,
        t: float = 0.0,
    ) -> Frame | Landscape:
        """Build the final cells. Raises ValueError if a shape is wrong.

        A Landscape passes through: its cells are made on the GPU, so the scene's ramp and the
        cell effects do not apply to it.
        """
        if isinstance(shading, Landscape):
            return shading
        frame = self._cells(shading)
        clock = clock or CellClock()
        for effect in fx.cell_effects if fx is not None else ():
            amount = effect.strength(self.reduced_flashing)
            if amount > 0.0:
                frame = effect.apply(frame, amount, clock)
        if self.reduced_flashing:
            frame = self._guard.limit(frame, self.atlas.density, t)
        return frame

    def _cells(self, shading: Shading) -> Frame:
        luma = np.asarray(shading.luma, dtype=np.float32)
        if luma.ndim != 2:
            raise ValueError(f"Shading.luma must be (rows, cols), got {luma.shape}")
        luma = np.clip(np.nan_to_num(luma), 0.0, 1.0)
        glyph = self.mapper.map(luma, self.atlas)
        if shading.glyph_override is not None:
            override = shading.glyph_override
            glyph = np.where(override >= 0, override, glyph).astype(np.uint16)
        full = (*luma.shape, 3)
        palette = shading.palette or self.palette
        color = palette.ramp(luma) if shading.color is None else shading.color
        return Frame(
            glyph=glyph,
            fg=np.broadcast_to(np.asarray(color, np.float32), full),
            bg=np.asarray(palette.bg, np.float32),
        )
