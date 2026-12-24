"""Text in cells, drawn over the picture."""

from __future__ import annotations

import numpy as np

from glyphforge.core.frame import CLEAR, Frame
from glyphforge.glyphs.atlas import GlyphAtlas


class TextLayer:
    """A small grid of characters. ``solid`` cells hide the picture behind them."""

    def __init__(self, rows: int, cols: int, atlas: GlyphAtlas, solid: bool = True) -> None:
        self.atlas = atlas
        self.glyph = np.full((rows, cols), 0 if solid else CLEAR, np.uint16)
        self.fg = np.zeros((rows, cols, 3), np.float32)

    def write(self, row: int, col: int, text: str, color: np.ndarray) -> None:
        """Put text at a cell; what does not fit is cut. A negative ``col`` counts from the
        right end of the text."""
        rows, cols = self.glyph.shape
        if col < 0:
            col = max(0, cols - len(text) + col + 1)
        text = text[: max(0, cols - col)]
        if text and 0 <= row < rows:
            self.glyph[row, col : col + len(text)] = self.atlas.encode(text)
            self.fg[row, col : col + len(text)] = color

    def frame(self, bg: np.ndarray) -> Frame:
        """The cells, on the background color of the picture."""
        return Frame(self.glyph, self.fg, bg)
