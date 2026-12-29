"""Turns both grids of cells into letters with depth."""

from __future__ import annotations

import moderngl
import numpy as np

from glyphforge.core.config import Font
from glyphforge.glyphs.atlas import GlyphAtlas
from glyphforge.gpu.landscape.cells import Cells
from glyphforge.gpu.landscape.programs import Programs, assign, source
from glyphforge.landscape.land import Land

_FONT = Font(bold=True, wide=True)


class Sheets:
    """The letters of a land at the sizes in use."""

    def __init__(self, ctx: moderngl.Context) -> None:
        self._ctx = ctx
        self._charset = ""
        self._kept: dict[tuple[int, int], tuple[GlyphAtlas, moderngl.Texture]] = {}

    def set_charset(self, charset: str) -> None:
        if charset != self._charset:
            self.release()
            self._charset = charset

    def get(self, cell: tuple[int, int]) -> tuple[GlyphAtlas, moderngl.Texture]:
        """Atlas and texture for letters of exactly ``cell`` pixels, 16 in a row."""
        if cell not in self._kept:
            atlas = GlyphAtlas(cell, charset=self._charset, font=_FONT)
            sheet = atlas.sheet()
            texture = self._ctx.texture(sheet.shape[::-1], 1, sheet.tobytes(), alignment=1)
            self._kept[cell] = atlas, texture
        return self._kept[cell]

    def release(self) -> None:
        for _, texture in self._kept.values():
            texture.release()
        self._kept = {}


class LetterPass:
    """Chooses a letter per cell by material and brightness and draws it."""

    def __init__(self, ctx: moderngl.Context, programs: Programs, sheets: Sheets) -> None:
        self._ctx = ctx
        self._sheets = sheets
        self._program = programs.get(source("screen.vert"), source("letters.frag"))
        self._array = ctx.vertex_array(self._program, [])
        self._choices: moderngl.Texture | None = None
        self.marks = np.zeros(16, np.int32)

    def prepare(self, land: Land) -> None:
        """Look up every letter of the land in the atlas."""
        charset = "".join("".join(rows) for rows in land.letters) + land.marks
        self._sheets.set_charset(charset)
        atlas, _ = self._sheets.get((8, 16))
        rows = [[atlas.index(c) for c in row] for rows in land.letters for row in rows]
        self.release()
        self._choices = self._ctx.texture(
            (8, len(rows)), 1, np.array(rows, np.int32).tobytes(), dtype="i4"
        )
        self._choices.filter = (moderngl.NEAREST, moderngl.NEAREST)
        self.marks = np.zeros(16, np.int32)
        self.marks[: len(land.marks)] = [atlas.index(c) for c in land.marks]

    def draw(self, world: Cells, figure: Cells, values: dict[str, object]) -> None:
        """Draw into the framebuffer in use."""
        textures = {
            "u_world_a": world.textures[0],
            "u_world_b": world.textures[1],
            "u_figure_a": figure.textures[0],
            "u_figure_b": figure.textures[1],
            "u_sheet": self._sheets.get(world.cell)[1],
            "u_figure_sheet": self._sheets.get(figure.cell)[1],
            "u_letters": self._choices,
        }
        for unit, texture in enumerate(textures.values()):
            texture.use(unit)
        units = {name: unit for unit, name in enumerate(textures)}
        assign(self._program, {**values, **units, "u_marks": self.marks})
        self._array.render(moderngl.TRIANGLES, vertices=3)

    def release(self) -> None:
        if self._choices is not None:
            self._choices.release()
            self._choices = None
