"""The only rasterizer: live and offline both draw through this."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import NamedTuple

import moderngl
import numpy as np
from PIL import Image

from glyphforge.core.frame import Frame
from glyphforge.core.grid import Rect, Viewport, fit
from glyphforge.fx import Fx
from glyphforge.glyphs.atlas import GlyphAtlas
from glyphforge.gpu.landscape import LandscapeRenderer
from glyphforge.gpu.postchain import PostChain, Surface, load_program
from glyphforge.landscape.land import Landscape


def _bytes(color: np.ndarray) -> np.ndarray:
    """float 0..1 -> contiguous uint8."""
    return (np.clip(color, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8, order="C")


@dataclass
class Layer:
    """Cells drawn over the finished picture, with characters of their own size."""

    frame: Frame
    viewport: Viewport
    atlas: GlyphAtlas
    clip: Rect | None = None  # nothing is drawn outside


class Pointer(NamedTuple):
    """The drawn hand, in pixels from the top left."""

    tip: tuple[float, float] | None  # None = not visible
    size: float
    ring: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)  # x, y, radius, strength


class _AtlasTexture:
    """The characters of one atlas on the GPU."""

    def __init__(self, ctx: moderngl.Context, atlas: GlyphAtlas) -> None:
        sheet = atlas.sheet()
        height, width = sheet.shape
        self.atlas = atlas  # also keeps the atlas alive, so its id stays unique
        self.columns = width // atlas.cell[0]
        self.texture = ctx.texture((width, height), 1, sheet.tobytes(), alignment=1)
        self.texture.filter = (moderngl.NEAREST, moderngl.NEAREST)

    def release(self) -> None:
        self.texture.release()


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
            ]
            for texture in self._textures:
                texture.filter = (moderngl.NEAREST, moderngl.NEAREST)
        glyph, fg = self._textures
        glyph.write(np.ascontiguousarray(frame.glyph, dtype=np.uint16))
        fg.write(_bytes(frame.fg))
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
        for unit, name in enumerate(("u_glyph", "u_fg", "u_atlas")):
            self._program[name].value = unit
        self._triangle = ctx.vertex_array(self._program, [])
        self._cells = _CellTextures(ctx)
        self._extra: list[_CellTextures] = []  # one per layer
        self._sheets: dict[int, _AtlasTexture] = {}  # by id of the atlas
        self._present = load_program(ctx, "present")
        self._pointer = load_program(ctx, "pointer")
        self._present_array = ctx.vertex_array(self._present, [])
        self._pointer_array = ctx.vertex_array(self._pointer, [])
        self._post = PostChain(ctx)
        self._surface: Surface | None = None
        self._landscape: LandscapeRenderer | None = None  # made when a scene needs it
        self.fbo: moderngl.Framebuffer | None = None  # holds the finished picture
        self.set_atlas(atlas)

    def set_atlas(self, atlas: GlyphAtlas) -> None:
        """Switch to another atlas, e.g. after a DPI change."""
        for sheet in self._sheets.values():
            sheet.release()
        self._sheets = {}
        self.atlas = atlas

    @property
    def landscape(self) -> LandscapeRenderer:
        """The passes for scenes that return a ``Landscape``."""
        if self._landscape is None:
            self._landscape = LandscapeRenderer(self.ctx)
        return self._landscape

    def draw(
        self,
        frame: Frame | Landscape,
        viewport: Viewport,
        fx: Fx | None = None,
        overlay: Frame | None = None,
        tick: int = 0,
        reduced: bool = False,
        layers: Sequence[Layer] = (),
        pointer: Pointer | None = None,
        scale: int = 1,
    ) -> moderngl.Framebuffer:
        """Draw and return the framebuffer that holds the pixels.

        ``overlay`` is drawn after the pixel effects, so engine text stays readable; its
        cells with the glyph ``core.frame.CLEAR`` let the picture through. ``layers`` come
        before it, and ``pointer`` in between. ``scale`` is how many times bigger than live a
        landscape is drawn; a Frame gets that from its viewport.
        """
        size = (viewport.width, viewport.height)
        if self._surface is None or self._surface.size != size:
            if self._surface is not None:
                self._surface.release()
            self._surface = Surface(self.ctx, size)
        if isinstance(frame, Landscape):
            self._draw_landscape(frame, viewport, scale)
        else:
            base = Layer(frame, viewport, self.atlas)
            self._cells_to(self._surface.fbo, base, self._cells, is_overlay=False)
        result = self._surface
        if fx is not None:
            result = self._post.apply(result, fx, self.atlas.cell, tick, reduced)
        self.fbo = result.fbo
        for i, layer in enumerate(layers):
            self.stamp(layer, self.fbo, i + 1)
        if pointer is not None:
            self._point(pointer, size[1])
        if overlay is not None:
            self.stamp(Layer(overlay, viewport, self.atlas), self.fbo)
        return self.fbo

    def stamp(self, layer: Layer, target: moderngl.Framebuffer, slot: int = 0) -> None:
        """Draw cells over what is in ``target``. ``slot`` keeps textures of the same size."""
        while len(self._extra) <= slot:
            self._extra.append(_CellTextures(self.ctx))
        self._cells_to(target, layer, self._extra[slot], is_overlay=True)

    def present(self, target: moderngl.Framebuffer, size: tuple[int, int]) -> None:
        """Copy the picture to ``target``, made smaller or bigger to fit, with black bars."""
        if size == self._surface.size:
            self.ctx.copy_framebuffer(target, self.fbo)
            return
        area = fit(self._surface.size, size)
        bottom = size[1] - area.y - area.h
        target.use()
        target.viewport = (0, 0, *size)
        target.clear(0.0, 0.0, 0.0, 1.0)
        target.viewport = (area.x, bottom, area.w, area.h)
        self._present["u_corner"].value = (area.x, bottom)
        self._present["u_area"].value = (area.w, area.h)
        self.fbo.color_attachments[0].use(0)
        self._present_array.render(moderngl.TRIANGLES, vertices=3)
        target.viewport = (0, 0, *size)

    def read(self) -> Image.Image:
        """The last drawn picture. Waits for the GPU."""
        data = self.fbo.read(components=3, alignment=1)
        image = Image.frombytes("RGB", self.fbo.size, data)
        return image.transpose(Image.Transpose.FLIP_TOP_BOTTOM)

    def release(self) -> None:
        """Free the GPU objects."""
        items = (self._cells, *self._extra, self._post, *self._sheets.values(), self._surface)
        items = (*items, self._landscape)
        arrays = (self._triangle, self._present_array, self._pointer_array)
        for item in (*items, *arrays, self._program, self._present, self._pointer):
            if item is not None:
                item.release()

    def _draw_landscape(self, scene: Landscape, view: Viewport, scale: int) -> None:
        area = (0, 0, view.width, view.height)
        if view.corner is not None:  # it shares the picture, e.g. with the code panel
            (x, y), w, h = view.origin, view.cols * view.cell[0], view.rows * view.cell[1]
            area = (x, view.height - y - h, w, h)
            self._surface.fbo.clear(*(float(c) for c in scene.bg), 1.0)
        self.landscape.draw(scene, self._surface.fbo, area, scale)

    def _cells_to(
        self, target: moderngl.Framebuffer, layer: Layer, cells: _CellTextures, is_overlay: bool
    ) -> None:
        frame, view, atlas, clip = layer.frame, layer.viewport, layer.atlas, layer.clip
        sheet = self._sheets.get(id(atlas))
        if sheet is None:
            if len(self._sheets) > 8:  # sizes that are no longer in use
                for old in self._sheets.values():
                    old.release()
                self._sheets.clear()
            sheet = self._sheets[id(atlas)] = _AtlasTexture(self.ctx, atlas)
        cells.upload(frame)
        sheet.texture.use(2)
        program = self._program
        program["u_columns"].value = sheet.columns
        program["u_cell"].value = atlas.cell
        program["u_size"].value = (view.width, view.height)
        program["u_origin"].value = view.origin
        program["u_bg"].value = tuple(float(c) for c in frame.bg)
        program["u_overlay"].value = is_overlay
        target.use()
        if clip is not None:
            target.scissor = (clip.x, view.height - clip.y - clip.h, clip.w, clip.h)
        self._triangle.render(moderngl.TRIANGLES, vertices=3)
        if clip is not None:
            target.scissor = None

    def _point(self, pointer: Pointer, height: int) -> None:
        program = self._pointer
        x, y = pointer.tip or (0.0, 0.0)
        program["u_height"].value = float(height)
        program["u_arrow"].value = (x, y, pointer.size if pointer.tip else 0.0)
        program["u_ring"].value = pointer.ring
        program["u_line"].value = max(1.5, 0.07 * pointer.size)
        self.fbo.use()
        self.ctx.enable(moderngl.BLEND)
        self.ctx.blend_func = moderngl.SRC_ALPHA, moderngl.ONE_MINUS_SRC_ALPHA
        self._pointer_array.render(moderngl.TRIANGLES, vertices=3)
        self.ctx.disable(moderngl.BLEND)
