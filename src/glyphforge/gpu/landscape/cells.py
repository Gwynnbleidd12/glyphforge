"""The two passes that march rays: one pixel per cell."""

from __future__ import annotations

import moderngl
import numpy as np

from glyphforge.gpu.landscape.programs import Programs, assign, join, source
from glyphforge.landscape.land import Land


class Cells:
    """Results of one pass: color and brightness, and what the letter needs to know."""

    def __init__(self, ctx: moderngl.Context, programs: Programs, fragment: str) -> None:
        self._ctx = ctx
        self._programs = programs
        self._name = fragment
        self._program: moderngl.Program | None = None
        self._array: moderngl.VertexArray | None = None
        self.textures: list[moderngl.Texture] = []
        self._fbo: moderngl.Framebuffer | None = None
        self.cell = (1, 1)
        self.origin = (0, 0)  # of cell (0, 0) in pixels, from the bottom left

    def prepare(self, land: Land) -> None:
        """Compile for this land."""
        parts = [("common", source("common.glsl")), ("look", land.look), ("shapes", land.shapes)]
        parts += [("march", source("march.glsl")), (self._name, source(self._name))]
        program = self._programs.get(source("screen.vert"), join(*parts))
        if program is not self._program:
            self._program = program
            self._array = self._ctx.vertex_array(program, [])

    def draw(
        self,
        size: tuple[int, int],
        cell: tuple[int, int],
        phase: tuple[float, float],
        values: dict[str, object],
    ) -> None:
        """Fill the cells of a picture of ``size`` pixels. ``phase`` moves the grid, in pixels
        right and up; only its remainder matters, so letters can travel with a surface."""
        self.cell = cell
        shift = [round(p) % c - c for p, c in zip(phase, cell, strict=True)]
        self.origin = (shift[0], shift[1])
        count = tuple(-(-s // c) + 1 for s, c in zip(size, cell, strict=True))
        if not self.textures or self.textures[0].size != count:
            self._allocate(count)
        self._fbo.use()
        assign(self._program, {**values, "u_cell": cell, "u_origin": self.origin})
        self._array.render(moderngl.TRIANGLES, vertices=3)

    def read(self) -> tuple[np.ndarray, np.ndarray]:
        """Both results as (rows, cols, 4) float32, bottom row first. For tests: it waits."""
        cols, rows = self.textures[0].size
        return tuple(
            np.frombuffer(t.read(), np.float32).reshape(rows, cols, 4) for t in self.textures
        )

    def release(self) -> None:
        """Free the textures."""
        for item in (self._fbo, *self.textures):
            if item is not None:
                item.release()
        self._fbo, self.textures = None, []

    def _allocate(self, count: tuple[int, int]) -> None:
        self.release()
        self.textures = [self._ctx.texture(count, 4, dtype="f4") for _ in range(2)]
        for texture in self.textures:
            texture.filter = (moderngl.NEAREST, moderngl.NEAREST)
        self._fbo = self._ctx.framebuffer(self.textures)
