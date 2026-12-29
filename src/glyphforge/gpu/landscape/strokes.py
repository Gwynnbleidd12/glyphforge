"""Things that are not on the grid: grass, its mirror image, and single letters."""

from __future__ import annotations

import moderngl
import numpy as np

from glyphforge.gpu.landscape.cells import Cells
from glyphforge.gpu.landscape.letters import Sheets
from glyphforge.gpu.landscape.programs import Programs, assign, join, source
from glyphforge.landscape.land import Bend, Land

MOST_GRASS = 120_000
# (meters, share of all strokes): dense close by, sparse far away. The close ones come first,
# so that the GPU can skip what they hide.
_PATCHES = ((14.0, 0.24), (25.0, 0.38), (42.0, 0.38))
_CORNERS = np.array([-0.5, 0, 0.5, 0, -0.5, 1, 0.5, 1], np.float32)
_SPRITE_LETTER = (32, 56)


def grass_places(seed: int, count: int = MOST_GRASS) -> np.ndarray:
    """(count, 4) float32: place in the patch 0..1 and two random numbers."""
    return np.random.default_rng(seed).random((count, 4)).astype(np.float32)


class GrassPass:
    """Tens of thousands of strokes at free angles."""

    def __init__(self, ctx: moderngl.Context, programs: Programs) -> None:
        self._ctx = ctx
        self._programs = programs
        self._corners = ctx.buffer(_CORNERS)
        self._places: moderngl.Buffer | None = None
        self._array: moderngl.VertexArray | None = None
        self._program: moderngl.Program | None = None
        self._bend: moderngl.Texture | None = None

    def prepare(self, land: Land) -> None:
        """Compile and scatter the strokes."""
        parts = [("common", source("common.glsl")), ("screen", source("screen.glsl"))]
        parts += [("look", land.look), ("grass", source("grass.vert"))]
        program = self._programs.get(join(*parts), source("grass.frag"))
        if self._places is not None:
            self._places.release()
        self._places = self._ctx.buffer(grass_places(land.seed))
        self._program = program
        self._array = self._ctx.vertex_array(
            program,
            [(self._corners, "2f", "q"), (self._places, "4f/i", "i")],
        )

    def set_bend(self, bend: Bend | None) -> dict[str, object]:
        """Send how the grass is pushed; returns the uniforms that belong to it."""
        push = np.zeros((2, 2, 2), np.float32) if bend is None else bend.push
        size = push.shape[1::-1]
        if self._bend is None or self._bend.size != size:
            if self._bend is not None:
                self._bend.release()
            self._bend = self._ctx.texture(size, 2, dtype="f4")
            self._bend.repeat_x = self._bend.repeat_y = False
        self._bend.write(np.ascontiguousarray(push, np.float32))
        return {"u_bend_area": (-1.0, -1.0, 1.0, 1.0) if bend is None else bend.corner + bend.size}

    def draw(
        self, count: int, mirrored: bool, world: Cells, figure: Cells, values: dict[str, object]
    ) -> None:
        """Draw ``count`` strokes, or their image in the water."""
        self._bend.use(1)
        world.textures[1].use(2)
        figure.textures[0].use(3)
        units = {"u_bend": 1, "u_world_b": 2, "u_figure_a": 3, "u_mirrored": int(mirrored)}
        assign(self._program, {**values, **units})
        for size, share in _PATCHES:
            assign(self._program, {"u_patch": size})
            some = min(round(count * share), MOST_GRASS)
            self._array.render(moderngl.TRIANGLE_STRIP, instances=some)


class SpritePass:
    """Single letters at free places, described by the scene."""

    def __init__(self, ctx: moderngl.Context, programs: Programs, sheets: Sheets) -> None:
        self._ctx = ctx
        self._programs = programs
        self._sheets = sheets
        self._corners = ctx.buffer(_CORNERS)
        self._items: moderngl.Buffer | None = None
        self._array: moderngl.VertexArray | None = None
        self._program: moderngl.Program | None = None
        self._count = 0

    def prepare(self, land: Land) -> None:
        """Compile and upload the items."""
        parts = [("common", source("common.glsl")), ("screen", source("screen.glsl"))]
        parts += [("look", land.look), ("sprite", source("sprite.vert"))]
        self._program = self._programs.get(join(*parts), source("sprite.frag"))
        if self._items is not None:
            self._items.release()
        self._count = len(land.sprites)
        self._items = self._ctx.buffer(np.ascontiguousarray(land.sprites, np.float32))
        self._array = self._ctx.vertex_array(
            self._program, [(self._corners, "2f", "q"), (self._items, "4f/i", "i")]
        )

    def draw(self, marks: np.ndarray, values: dict[str, object]) -> None:
        """Draw all of them."""
        sheet = self._sheets.get(_SPRITE_LETTER)[1]
        if sheet.filter[0] != moderngl.LINEAR_MIPMAP_LINEAR:
            sheet.build_mipmaps(0, 4)
            sheet.filter = (moderngl.LINEAR_MIPMAP_LINEAR, moderngl.LINEAR)
        sheet.use(1)
        own = {"u_sheet": 1, "u_marks": marks, "u_letter": _SPRITE_LETTER}
        assign(self._program, {**values, **own})
        self._array.render(moderngl.TRIANGLE_STRIP, instances=self._count)
