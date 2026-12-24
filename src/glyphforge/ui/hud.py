"""One line: which file is running, and whose it is."""

from __future__ import annotations

import numpy as np

from glyphforge.core.grid import Rect, Viewport
from glyphforge.glyphs.atlas import GlyphAtlas
from glyphforge.gpu.renderer import Layer
from glyphforge.ui.text import TextLayer

QUIET = 0.55  # brightness of the file name


class Hud:
    """Draws the line into its strip of the picture."""

    def __init__(self, handle: str = "") -> None:
        self.handle = handle

    def layer(
        self, view: Viewport, strip: Rect, atlas: GlyphAtlas, title: str, colors: dict, bg
    ) -> Layer:
        """The line, in the middle of ``strip``. Without a title only the handle is solid."""
        w, h = atlas.cell
        cols = max(1, strip.w // w)
        text = TextLayer(1, cols, atlas, solid=bool(title))
        text.write(0, 1, title, np.float32(QUIET) * colors["plain"])
        text.write(0, -2, self.handle, colors["accent"])
        corner = (strip.x + (strip.w - cols * w) // 2, strip.y + (strip.h - h) // 2)
        inner = Viewport(view.width, view.height, atlas.cell, (1, cols), corner)
        return Layer(text.frame(bg), inner, atlas)
