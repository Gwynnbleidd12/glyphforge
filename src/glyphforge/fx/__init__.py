"""Effects on cells (NumPy) and on pixels (GLSL). Scenes reach them through ``self.fx``."""

from __future__ import annotations

from dataclasses import dataclass, field, fields

from glyphforge.fx.cell import CellClock, Drip, Fade, Flicker, RowGlitch, Scramble
from glyphforge.fx.post import Bloom, ChromaShift, Grain, Scanlines, Vignette

__all__ = [
    "Bloom",
    "CellClock",
    "ChromaShift",
    "Drip",
    "Fade",
    "Flicker",
    "Fx",
    "Grain",
    "RowGlitch",
    "Scanlines",
    "Scramble",
    "Vignette",
]


@dataclass
class Fx:
    """Every effect, all off. Set ``amount`` (0..1) from ``Scene.update`` to use one::

        self.fx.chroma.amount = abs(self.shock.value)

    An effect with amount 0 costs nothing. They are applied in the order below.
    """

    drip: Drip = field(default_factory=Drip)
    glitch: RowGlitch = field(default_factory=RowGlitch)
    scramble: Scramble = field(default_factory=Scramble)
    flicker: Flicker = field(default_factory=Flicker)
    fade: Fade = field(default_factory=Fade)
    chroma: ChromaShift = field(default_factory=ChromaShift)
    bloom: Bloom = field(default_factory=Bloom)
    scanlines: Scanlines = field(default_factory=Scanlines)
    grain: Grain = field(default_factory=Grain)
    vignette: Vignette = field(default_factory=Vignette)

    def reset(self) -> None:
        """Everything off and back to default parameters."""
        for item in fields(self):
            setattr(self, item.name, item.default_factory())

    @property
    def cell_effects(self) -> tuple:
        """The effects that work on a Frame, in order."""
        return self.drip, self.glitch, self.scramble, self.flicker, self.fade
