"""The last steps: smoothing, halo, and letters on the screen itself."""

from __future__ import annotations

from collections.abc import Sequence

import moderngl
import numpy as np

from glyphforge.glyphs.atlas import DEFAULT_CHARSET, GlyphAtlas
from glyphforge.gpu.landscape.programs import Programs, assign, source
from glyphforge.landscape.land import Sign

_CORNERS = np.array([-0.5, 0, 0.5, 0, -0.5, 1, 0.5, 1], np.float32)
_SIGN_SHARE = 0.030  # height of a sign, of the picture


class Canvas:
    """The picture before the halo, with depth and ``samples`` per pixel."""

    def __init__(self, ctx: moderngl.Context, size: tuple[int, int], samples: int) -> None:
        self._ctx = ctx
        self.size = size
        self.samples = min(samples, ctx.max_samples)
        self.texture = ctx.texture(size, 4, dtype="f2")
        self.texture.repeat_x = self.texture.repeat_y = False
        self._flat = ctx.framebuffer([self.texture], ctx.depth_renderbuffer(size))
        self._many = self._flat
        if self.samples:
            self._many = ctx.framebuffer(
                [ctx.renderbuffer(size, 4, samples=self.samples, dtype="f2")],
                ctx.depth_renderbuffer(size, samples=self.samples),
            )

    def begin(self) -> None:
        """Draw into it from now on."""
        self._many.use()
        self._many.clear(depth=1.0)

    def resolve(self) -> None:
        """Mix the samples into ``texture``."""
        if self._many is not self._flat:
            self._ctx.copy_framebuffer(self._flat, self._many)

    def release(self) -> None:
        for fbo in {self._flat, self._many}:
            for item in (*fbo.color_attachments, fbo.depth_attachment, fbo):
                item.release()


class FinishPass:
    """Halo and vignette, drawn straight into the target."""

    def __init__(self, ctx: moderngl.Context, programs: Programs) -> None:
        self._program = programs.get(source("screen.vert"), source("finish.frag"))
        self._array = ctx.vertex_array(self._program, [])

    def draw(self, canvas: Canvas, target: moderngl.Framebuffer, corner: tuple[int, int]) -> None:
        """``corner`` is the bottom left pixel of the picture in the target."""
        target.use()
        whole = target.viewport
        target.viewport = (*corner, *canvas.size)
        canvas.texture.use(0)
        assign(self._program, {"u_image": 0, "u_size": canvas.size, "u_corner": corner})
        self._array.render(moderngl.TRIANGLES, vertices=3)
        target.viewport = whole


class SignPass:
    """Letters that stay in place on the screen."""

    def __init__(self, ctx: moderngl.Context, programs: Programs) -> None:
        self._ctx = ctx
        self._program = programs.get(source("sign.vert"), source("sign.frag"))
        self._corners = ctx.buffer(_CORNERS)
        self._items = ctx.buffer(reserve=7 * 4 * 512, dynamic=True)
        self._array = ctx.vertex_array(
            self._program,
            [(self._corners, "2f", "q"), (self._items, "4f 3f/i", "i", "tint")],
        )
        self._atlas: GlyphAtlas | None = None
        self._sheet: moderngl.Texture | None = None

    def draw(
        self,
        signs: Sequence[Sign],
        target: moderngl.Framebuffer,
        corner: tuple[int, int],
        size: tuple[int, int],
    ) -> None:
        """Draw over the finished picture."""
        signs = [s for s in signs if s.text and s.strength > 0.0]
        if not signs:
            return
        height = max(12, round(_SIGN_SHARE * size[1]))
        cell = (round(height * 0.55), height)
        if self._atlas is None or self._atlas.cell != cell:
            if self._sheet is not None:
                self._sheet.release()
            self._atlas = GlyphAtlas(cell, charset=DEFAULT_CHARSET)
            sheet = self._atlas.sheet()
            self._sheet = self._ctx.texture(sheet.shape[::-1], 1, sheet.tobytes(), alignment=1)
        rows = []
        for sign in signs:
            left = size[0] / 2 + sign.x * size[1] / 2 - len(sign.text) * cell[0] / 2
            top = round(size[1] / 2 + sign.y * size[1] / 2 - cell[1] / 2)
            for n, glyph in enumerate(self._atlas.encode(sign.text)):
                rows.append((round(left) + n * cell[0], top, glyph, sign.strength, *sign.color))
        rows = rows[:512]
        self._items.write(np.array(rows, np.float32))
        self._sheet.use(0)
        assign(self._program, {"u_sheet": 0, "u_letter": cell, "u_size": size})
        target.use()
        whole = target.viewport
        target.viewport = (*corner, *size)
        self._ctx.enable(moderngl.BLEND)
        self._ctx.blend_func = moderngl.SRC_ALPHA, moderngl.ONE_MINUS_SRC_ALPHA
        self._array.render(moderngl.TRIANGLE_STRIP, instances=len(rows))
        self._ctx.disable(moderngl.BLEND)
        target.viewport = whole
