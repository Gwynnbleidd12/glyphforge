"""Runs the passes of a landscape in order."""

from __future__ import annotations

import moderngl
import numpy as np

from glyphforge.gpu.landscape.cells import Cells
from glyphforge.gpu.landscape.finish import Canvas, FinishPass, SignPass
from glyphforge.gpu.landscape.letters import LetterPass, Sheets
from glyphforge.gpu.landscape.programs import Programs
from glyphforge.gpu.landscape.strokes import GrassPass, SpritePass
from glyphforge.gpu.landscape.timing import GpuTimer
from glyphforge.landscape.land import Land, Landscape

_RANGE = (0.2, 70.0)  # nearest and farthest depth in meters
_GROUND_UNIT = 0


class LandscapeRenderer:
    """Everything the GPU needs for one land. The scene is never asked and never told."""

    def __init__(self, ctx: moderngl.Context) -> None:
        self._ctx = ctx
        self.timer = GpuTimer(ctx)
        self._programs = Programs(ctx)
        self._sheets = Sheets(ctx)
        self.world = Cells(ctx, self._programs, "world.frag")
        self.figure = Cells(ctx, self._programs, "figure.frag")
        self._letters = LetterPass(ctx, self._programs, self._sheets)
        self._grass = GrassPass(ctx, self._programs)
        self._sprites = SpritePass(ctx, self._programs, self._sheets)
        self._finish = FinishPass(ctx, self._programs)
        self._signs = SignPass(ctx, self._programs)
        self._canvas: Canvas | None = None
        self._ground: moderngl.Texture | None = None
        self._land: Land | None = None

    def prepare(self, land: Land) -> None:
        """Compile and upload. Raises ``moderngl.Error`` if the scene's shaders are wrong; the
        land that was shown before stays usable."""
        if land is self._land:
            return
        for part in (self.world, self.figure, self._grass, self._sprites, self._letters):
            part.prepare(land)
        if self._ground is not None:
            self._ground.release()
        rows, cols = land.ground.data.shape[:2]
        data = np.ascontiguousarray(land.ground.data, np.float32)
        self._ground = self._ctx.texture((cols, rows), 4, data.tobytes(), dtype="f4")
        self._ground.repeat_x = self._ground.repeat_y = False
        self._land = land

    def draw(
        self,
        scene: Landscape,
        target: moderngl.Framebuffer,
        area: tuple[int, int, int, int],
        scale: int = 1,
    ) -> None:
        """Draw into ``area`` = (left, bottom, width, height) of ``target``.

        ``scale`` is the number of pixels per pixel of the live picture: an export with
        ``scale`` 2 has the same letters, twice as big.
        """
        ctx, quality, timer = self._ctx, scene.quality, self.timer
        self.prepare(scene.land)
        corner, size = area[:2], area[2:]
        cell = tuple(c * scale for c in quality.cell)
        small = tuple(c * scale for c in quality.figure_cell)
        values = self._values(scene, size)
        timer.begin()
        ctx.disable(moderngl.DEPTH_TEST | moderngl.BLEND | moderngl.CULL_FACE)
        self._ground.use(_GROUND_UNIT)

        half = size[1] / 2.0
        phase = (scene.drift[0] * half, -scene.drift[1] * half)
        with timer.stage("cells"):
            mirror = {"u_mirror": quality.mirror}
            self.world.draw(size, cell, phase, {**values, **mirror})
        bounds = (0.0, -1e4, 0.0, 0.1)  # nobody
        if scene.figure is not None:
            bounds = (*scene.figure, float(scene.values.get("figure_radius", 2.7)))
            x, y, depth = scene.camera.project(scene.figure)
            phase = (x * half, -y * half) if depth > 0.1 else (0.0, 0.0)
        with timer.stage("figure"):
            self.figure.draw(size, small, phase, {**values, "u_bounds": bounds})

        values |= {
            "u_cell": cell,
            "u_origin": self.world.origin,
            "u_figure_cell": small,
            "u_figure_origin": self.figure.origin,
            "u_range": _RANGE,
        }
        if self._canvas is None or (self._canvas.size, self._canvas.samples) != (
            size,
            min(quality.samples, ctx.max_samples),
        ):
            if self._canvas is not None:
                self._canvas.release()
            self._canvas = Canvas(ctx, size, quality.samples)
        ctx.enable(moderngl.DEPTH_TEST)
        ctx.depth_func = "<="
        with timer.stage("letters"):
            self._canvas.begin()
            self._letters.draw(self.world, self.figure, values)
        self._ground.use(_GROUND_UNIT)
        values |= self._grass.set_bend(scene.bend)
        with timer.stage("grass"):
            self._grass.draw(quality.grass, False, self.world, self.figure, values)
        if quality.mirror and quality.mirror_grass:
            ctx.enable(moderngl.BLEND)
            ctx.blend_func = moderngl.SRC_ALPHA, moderngl.ONE_MINUS_SRC_ALPHA
            with timer.stage("grass mirror"):
                self._grass.draw(quality.grass, True, self.world, self.figure, values)
            ctx.disable(moderngl.BLEND)
        with timer.stage("sprites"):
            self._sprites.draw(self._letters.marks, values)
        ctx.disable(moderngl.DEPTH_TEST)
        ctx.depth_func = "<"
        with timer.stage("resolve"):
            self._canvas.resolve()
        with timer.stage("post"):
            self._finish.draw(self._canvas, target, corner)
            self._signs.draw(scene.signs, target, corner, size)

    def release(self) -> None:
        """Free the big GPU objects."""
        items = (self.world, self.figure, self._letters, self._sheets, self._canvas)
        for item in (*items, self._ground, self._programs):
            if item is not None:
                item.release()
        self._canvas = self._ground = self._land = None

    def _values(self, scene: Landscape, size: tuple[int, int]) -> dict[str, object]:
        camera, ground = scene.camera, scene.land.ground
        return {
            **{f"u_{name}": value for name, value in scene.values.items()},
            "u_time": float(scene.t),
            "u_eye": camera.eye,
            "u_right": camera.right,
            "u_up": camera.up,
            "u_forward": camera.forward,
            "u_fov": float(camera.fov),
            "u_size": size,
            "u_water": float(ground.water),
            "u_ground": _GROUND_UNIT,
            "u_ground_corner": ground.corner,
            "u_ground_size": ground.size,
            "u_background": scene.land.background,
        }
