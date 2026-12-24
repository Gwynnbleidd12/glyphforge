"""Everything around the scene, ready to draw. The same for live play, replay and export."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from glyphforge.color.palette import Palette
from glyphforge.core.config import Font
from glyphforge.core.frame import Frame
from glyphforge.glyphs.atlas import GlyphAtlas
from glyphforge.gpu.renderer import Layer
from glyphforge.runtime.simulation import Simulation
from glyphforge.ui.code_panel import CodePanel, Listing
from glyphforge.ui.hud import Hud
from glyphforge.ui.layout import Regions

PLAIN = np.array([0.86, 0.86, 0.83], np.float32)


def text_colors(palette: Palette) -> dict[str, np.ndarray]:
    """Colors for text that suit the palette of the scene."""
    found = np.stack([*palette.colors.values(), *palette.lut[::16]])
    strength = found.max(axis=1) * (found.max(axis=1) - found.min(axis=1))
    accent = found[int(strength.argmax())]  # the most colorful one
    accent = accent / max(float(accent.max()), 0.2) * 0.95
    accent = accent + 0.18 * (1.0 - accent)  # dark blues and reds stay readable
    return {
        "plain": PLAIN,
        "accent": accent.astype(np.float32),
        "soft": (0.5 * accent + 0.5 * PLAIN).astype(np.float32),
        "comment": 0.6 * PLAIN,
    }


class Panels:
    """The title line and the code of one running scene."""

    def __init__(self, scene_path: Path, regions: Regions, handle: str = "") -> None:
        self.scene_path = Path(scene_path)
        self.hud = Hud(handle)
        self.code: CodePanel | None = None
        self._simulation: Simulation | None = None
        self.set_regions(regions)

    def set_regions(self, regions: Regions) -> None:
        """Use another size or division from now on."""
        self.regions = regions
        self._atlas = GlyphAtlas(regions.text_cell, font=Font())
        if self.code is not None:
            self._fit()

    def attach(self, simulation: Simulation) -> None:
        """Start over with a new simulation, and read the code again."""
        if self._simulation is not None and self.code is not None:
            self._simulation.ignore(self.code.hear, self.code.step)
        self._simulation = simulation
        self.code = None
        if self.regions.code is not None:
            self.code = CodePanel(Listing.read(self.scene_path))
            self._fit()
            simulation.follow(self.code.hear, self.code.step)

    def layers(self, frame: Frame, alpha: float = 1.0) -> list[Layer]:
        """What to draw over the picture ``frame``."""
        regions = self.regions
        if self.code is None and not self.hud.handle:
            return []
        colors = text_colors(self._simulation.scene.palette)
        title = self.code.title if self.code is not None else ""
        out = [self.hud.layer(regions.outer, regions.hud, self._atlas, title, colors, frame.bg)]
        if self.code is not None:
            out.append(
                self.code.layer(regions.outer, regions.code, self._atlas, colors, frame.bg, alpha)
            )
        return out

    def _fit(self) -> None:
        (w, h), area = self._atlas.cell, self.regions.code
        self.code.fit(max(8, area.w // w), max(1, area.h // h), self._atlas)
