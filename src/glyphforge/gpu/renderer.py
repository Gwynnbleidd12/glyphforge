"""The only rasterizer: live and offline both draw through this."""

from __future__ import annotations

from importlib.resources import files

import moderngl
import numpy as np
from PIL import Image

from glyphforge.core.frame import Frame
from glyphforge.core.grid import Viewport
from glyphforge.glyphs.atlas import GlyphAtlas


def _bytes(color: np.ndarray) -> np.ndarray:
    """float 0..1 -> contiguous uint8."""
    return (np.clip(color, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8, order="C")


class GlyphRenderer:
    """Draws a Frame into its own framebuffer of exactly the viewport's size."""

    def __init__(self, ctx: moderngl.Context, atlas: GlyphAtlas) -> None:
        self.ctx = ctx
        shaders = files("glyphforge.gpu") / "shaders"
        self._program = ctx.program(
            vertex_shader=(shaders / "glyph.vert").read_text(encoding="utf-8"),
            fragment_shader=(shaders / "glyph.frag").read_text(encoding="utf-8"),
        )
        for unit, name in enumerate(("u_glyph", "u_fg", "u_bg", "u_atlas")):
            self._program[name].value = unit
        self._triangle = ctx.vertex_array(self._program, [])
        self._cells: list[moderngl.Texture] = []
        self._atlas_texture: moderngl.Texture | None = None
        self._target: moderngl.Texture | None = None
        self.fbo: moderngl.Framebuffer | None = None
        self.set_atlas(atlas)

    def set_atlas(self, atlas: GlyphAtlas) -> None:
        """Switch to another atlas, e.g. after a DPI change."""
        if self._atlas_texture is not None:
            self._atlas_texture.release()
        sheet = atlas.sheet()
        height, width = sheet.shape
        self.atlas = atlas
        self._atlas_texture = self.ctx.texture((width, height), 1, sheet.tobytes(), alignment=1)
        self._atlas_texture.filter = (moderngl.NEAREST, moderngl.NEAREST)
        self._program["u_columns"].value = width // atlas.cell[0]
        self._program["u_cell"].value = atlas.cell

    def draw(
        self, frame: Frame, viewport: Viewport, margin: np.ndarray | None = None
    ) -> moderngl.Framebuffer:
        """Draw ``frame`` and return the framebuffer that holds the pixels."""
        rows, cols = frame.shape
        self._resize(viewport, rows, cols)
        glyph, fg, bg = self._cells
        glyph.write(np.ascontiguousarray(frame.glyph, dtype=np.uint16))
        fg.write(_bytes(frame.fg))
        bg.write(_bytes(frame.bg))
        self._program["u_origin"].value = viewport.origin
        self._program["u_margin"].value = (
            (0.0, 0.0, 0.0) if margin is None else tuple(float(c) for c in margin)
        )
        for unit, texture in enumerate((glyph, fg, bg, self._atlas_texture)):
            texture.use(unit)
        self.fbo.use()
        self._triangle.render(moderngl.TRIANGLES, vertices=3)
        return self.fbo

    def read(self) -> Image.Image:
        """The last drawn picture. Waits for the GPU."""
        data = self.fbo.read(components=3, alignment=1)
        image = Image.frombytes("RGB", self.fbo.size, data)
        return image.transpose(Image.Transpose.FLIP_TOP_BOTTOM)

    def release(self) -> None:
        """Free the GPU objects."""
        for item in (*self._cells, self._atlas_texture, self.fbo, self._target):
            if item is not None:
                item.release()
        self._triangle.release()
        self._program.release()

    def _resize(self, viewport: Viewport, rows: int, cols: int) -> None:
        if not self._cells or self._cells[0].size != (cols, rows):
            for texture in self._cells:
                texture.release()
            size = (cols, rows)
            self._cells = [
                self.ctx.texture(size, 1, dtype="u2", alignment=1),
                self.ctx.texture(size, 3, alignment=1),
                self.ctx.texture(size, 3, alignment=1),
            ]
            for texture in self._cells:
                texture.filter = (moderngl.NEAREST, moderngl.NEAREST)
        pixels = (viewport.width, viewport.height)
        if self.fbo is None or self.fbo.size != pixels:
            if self.fbo is not None:
                self.fbo.release()
                self._target.release()
            self._target = self.ctx.texture(pixels, 4)
            self.fbo = self.ctx.framebuffer([self._target])
            self._program["u_size"].value = pixels
