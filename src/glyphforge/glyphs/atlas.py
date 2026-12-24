"""Characters drawn once at the exact cell size."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from glyphforge.core.config import DEFAULT_CELL, Font, bundled_font, default_font

_ASCII = "".join(chr(c) for c in range(33, 127))
_TURKISH = "çğıöşüÇĞİÖŞÜâîûÂÎÛ"
# Drawn as flat coverage instead of from the font, so neighbours tile without seams.
_SHADES = {"░": 0.25, "▒": 0.5, "▓": 0.75, "█": 1.0}
DEFAULT_CHARSET = " " + _ASCII + _TURKISH + "".join(_SHADES)

_SHEET_COLUMNS = 16
_BOLD_FILE = "JetBrainsMono-Bold.ttf"
_BOLD_STROKE = 0.01  # em; thickens the regular font when the bold file is not there


_DEFAULT_INDEX = {char: i for i, char in enumerate(DEFAULT_CHARSET)}


def encode(text: str) -> np.ndarray:
    """(len(text),) int32 values for ``Shading.glyph_override``; unknown characters give '?'.

    Valid for the default charset, which the engine always uses for scenes.
    """
    return np.array([_DEFAULT_INDEX.get(c, _DEFAULT_INDEX["?"]) for c in text], dtype=np.int32)


class GlyphAtlas:
    """Coverage and measured density of every glyph. Index 0 is always the empty glyph.

    ``coverage`` is (glyphs, height, width) uint8; ``density`` is (glyphs,) float32, the
    fraction of the cell that is inked.
    """

    def __init__(
        self,
        cell: tuple[int, int] = DEFAULT_CELL,
        font_path: str | Path | None = None,
        charset: str = DEFAULT_CHARSET,
        font: Font | None = None,
    ) -> None:
        self.cell = cell
        self.font = font or Font()
        bold_file = bundled_font(_BOLD_FILE) if self.font.bold and font_path is None else None
        self._stroke = _BOLD_STROKE if self.font.bold and bold_file is None else 0.0
        self.chars = " " + "".join(dict.fromkeys(charset.replace(" ", "")))
        self._index = {char: i for i, char in enumerate(self.chars)}
        self.coverage = self._draw(Path(font_path or bold_file or default_font()))
        self.density = (self.coverage.mean(axis=(1, 2)) / 255.0).astype(np.float32)

    def __len__(self) -> int:
        return len(self.chars)

    def index(self, char: str) -> int:
        """Index of ``char``; raises KeyError if the atlas does not have it."""
        return self._index[char]

    def encode(self, text: str) -> np.ndarray:
        """(len(text),) uint16 glyph indices; unknown characters become '?'."""
        fallback = self._index.get("?", 0)
        return np.array([self._index.get(c, fallback) for c in text], dtype=np.uint16)

    def sheet(self) -> np.ndarray:
        """All glyphs in one (H, W) uint8 image, 16 per row, for the GPU texture."""
        w, h = self.cell
        rows = -(-len(self) // _SHEET_COLUMNS)
        padded = np.zeros((rows * _SHEET_COLUMNS, h, w), dtype=np.uint8)
        padded[: len(self)] = self.coverage
        tiles = padded.reshape(rows, _SHEET_COLUMNS, h, w)
        return tiles.transpose(0, 2, 1, 3).reshape(rows * h, _SHEET_COLUMNS * w)

    def _draw(self, font_path: Path) -> np.ndarray:
        w, h = self.cell
        font, top, bottom = self._fit(font_path)
        baseline = round((h - (bottom - top)) / 2 - top)
        left = round((w - font.getlength("M")) / 2)
        out = np.zeros((len(self.chars), h, w), dtype=np.uint8)
        for i, char in enumerate(self.chars):
            if char in _SHADES:
                out[i] = round(255 * _SHADES[char])
            elif char != " ":
                image = Image.new("L", (w, h))
                ImageDraw.Draw(image).text(
                    (left, baseline),
                    char,
                    255,
                    font,
                    anchor="ls",
                    stroke_width=self._stroke * font.size,
                )
                out[i] = np.asarray(image)
        return out

    def _fit(self, path: Path) -> tuple[ImageFont.FreeTypeFont, float, float]:
        """Largest font whose advance and ink fit the cell, with its ink top and bottom."""
        w, h = self.cell
        text = "".join(c for c in self.chars if c not in _SHADES)
        if self.font.wide:
            text = "".join(c for c in "#&%X0" if c in self.chars) or text
        size = 1.5 * h
        while size > 2.0:
            font = ImageFont.truetype(str(path), size)
            _, top, _, bottom = font.getbbox(text, anchor="ls")
            if font.getlength("M") <= w and bottom - top <= h:
                return font, top, bottom
            size -= 0.25
        raise ValueError(f"cell {w}x{h} is too small for text")
