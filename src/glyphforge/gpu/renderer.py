"""The only rasterizer: live and offline both draw through this."""

from __future__ import annotations

import moderngl
import numpy as np
from PIL import Image

from glyphforge.core.frame import Frame
from glyphforge.core.grid import Viewport
from glyphforge.fx import Fx
from glyphforge.glyphs.atlas import GlyphAtlas
from glyphforge.gpu.postchain import PostChain, Surface, load_program


def _bytes(color: np.ndarray) -> np.ndarray:
    """float 0..1 -> contiguous uint8."""
    return (np.clip(color, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8, order="C")


class _CellTextures:
    """One Frame on the GPU."""

    def __init__(self, ctx: moderngl.Context) -> None:
        self._ctx = ctx
        self._textures: list[moderngl.Texture] = []

    def upload(self, frame: Frame) -> None:
        rows, cols = frame.shape
        size = (cols, rows)
        if not self._textures or self._textures[0].size != size:
            self.release()
            self._textures = [
                self._ctx.texture(size, 1, dtype="u2", alignment=1),
                self._ctx.texture(size, 3, alignment=1),
                self._ctx.texture(size, 3, alignment=1),
            ]
            for texture in self._textures:
                texture.filter = (moderngl.NEAREST, moderngl.NEAREST)
        glyph, fg, bg = self._textures
        glyph.write(np.ascontiguousarray(frame.glyph, dtype=np.uint16))
        fg.write(_bytes(frame.fg))
        bg.write(_bytes(frame.bg))
        for unit, texture in enumerate(self._textures):
            texture.use(unit)

    def release(self) -> None:
        for texture in self._textures:
            texture.release()
        self._textures = []


class GlyphRenderer:
    """Draws a Frame, its pixel effects and an overlay into framebuffers of its own."""

    def __init__(self, ctx: moderngl.Context, atlas: GlyphAtlas) -> None:
        self.ctx = ctx
        self._program = load_program(ctx, "glyph")
        for unit, name in enumerate(("u_glyph", "u_fg", "u_bg", "u_atlas")):
            self._program[name].value = unit
        self._triangle = ctx.vertex_array(self._program, [])
        self._cells = _CellTextures(ctx)
        self._overlay = _CellTextures(ctx)
        self._post = PostChain(ctx)
        self._atlas_texture: moderngl.Texture | None = None
        self._surface: Surface | None = None
        self.fbo: moderngl.Framebuffer | None = None  # holds the finished picture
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
        self,
        frame: Frame,
        viewport: Viewport,
        margin: np.ndarray | None = None,
        fx: Fx | None = None,
        overlay: Frame | None = None,
        tick: int = 0,
        reduced: bool = False,
    ) -> moderngl.Framebuffer:
        """Draw and return the framebuffer that holds the pixels.

        ``overlay`` is drawn after the pixel effects, so engine text stays readable; its
        cells with the glyph ``core.frame.CLEAR`` let the picture through.
        """
        size = (viewport.width, viewport.height)
        if self._surface is None or self._surface.size != size:
            if self._surface is not None:
                self._surface.release()
            self._surface = Surface(self.ctx, size)
            self._program["u_size"].value = size
        self._program["u_origin"].value = viewport.origin
        self._program["u_margin"].value = (
            (0.0, 0.0, 0.0) if margin is None else tuple(float(c) for c in margin)
        )
        self._layer(self._cells, frame, self._surface)
        result = self._surface
        if fx is not None:
            result = self._post.apply(result, fx, self.atlas.cell, tick, reduced)
        if overlay is not None:
            self._layer(self._overlay, overlay, result, is_overlay=True)
        self.fbo = result.fbo
        return self.fbo

    def read(self) -> Image.Image:
        """The last drawn picture. Waits for the GPU."""
        data = self.fbo.read(components=3, alignment=1)
        image = Image.frombytes("RGB", self.fbo.size, data)
        return image.transpose(Image.Transpose.FLIP_TOP_BOTTOM)

    def release(self) -> None:
        """Free the GPU objects."""
        items = (self._cells, self._overlay, self._post, self._atlas_texture, self._surface)
        for item in (*items, self._triangle, self._program):
            if item is not None:
                item.release()

    def _layer(
        self, cells: _CellTextures, frame: Frame, target: Surface, is_overlay: bool = False
    ) -> None:
        cells.upload(frame)
        self._atlas_texture.use(3)
        self._program["u_overlay"].value = is_overlay
        target.fbo.use()
        self._triangle.render(moderngl.TRIANGLES, vertices=3)
