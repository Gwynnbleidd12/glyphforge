"""Runs the pixel effects as a chain of full-screen passes."""

from __future__ import annotations

from importlib.resources import files

import moderngl

from glyphforge.fx import Fx


def load_program(ctx: moderngl.Context, name: str) -> moderngl.Program:
    """Compile ``shaders/<name>.frag`` with the shared full-screen vertex shader."""
    shaders = files("glyphforge.gpu") / "shaders"
    return ctx.program(
        vertex_shader=(shaders / "screen.vert").read_text(encoding="utf-8"),
        fragment_shader=(shaders / f"{name}.frag").read_text(encoding="utf-8"),
    )


class Surface:
    """A texture that can be drawn into."""

    def __init__(self, ctx: moderngl.Context, size: tuple[int, int]) -> None:
        self.size = size
        self.texture = ctx.texture(size, 4)
        self.texture.filter = (moderngl.LINEAR, moderngl.LINEAR)
        self.texture.repeat_x = self.texture.repeat_y = False
        self.fbo = ctx.framebuffer([self.texture])

    def release(self) -> None:
        """Free the GPU objects."""
        self.fbo.release()
        self.texture.release()


class PostChain:
    """Applies the pixel effects of an :class:`Fx`; effects with amount 0 are skipped."""

    def __init__(self, ctx: moderngl.Context) -> None:
        self.ctx = ctx
        self._programs = {
            name: load_program(ctx, name) for name in ("chroma", "bright", "blur", "glow", "finish")
        }
        self._arrays = {name: ctx.vertex_array(p, []) for name, p in self._programs.items()}
        self._programs["glow"]["u_glow"].value = 1
        self._full: list[Surface] = []
        self._quarter: list[Surface] = []

    def apply(
        self,
        source: Surface,
        fx: Fx,
        cell: tuple[int, int],
        tick: int = 0,
        reduced: bool = False,
    ) -> Surface:
        """Return the surface with the result; it is ``source`` itself if nothing is on."""
        chroma = fx.chroma.strength(reduced)
        bloom = fx.bloom.strength(reduced)
        scan = fx.scanlines.strength(reduced)
        grain = fx.grain.strength(reduced)
        vignette = fx.vignette.strength(reduced)
        if not (chroma or bloom or scan or grain or vignette):
            return source
        self._resize(source.size)
        width, height = source.size
        image, spare = source, list(self._full)

        if chroma:
            image = self._pass("chroma", image, spare.pop(0), u_shift=chroma * cell[0] / width)
        if bloom:
            small, other = self._quarter
            self._pass("bright", image, small, u_target=small.size, u_threshold=fx.bloom.threshold)
            reach = fx.bloom.radius * cell[1] / 4.0  # the fourth sample lands here
            for _ in range(2):  # twice gives a rounder glow
                self._pass("blur", small, other, u_step=(reach / width, 0.0))
                self._pass("blur", other, small, u_step=(0.0, reach / height))
            small.texture.use(1)
            image = self._pass("glow", image, spare.pop(0), u_amount=bloom)
        if scan or grain or vignette:
            image = self._pass(
                "finish",
                image,
                spare.pop(0),
                u_scan=scan,
                u_scan_period=max(2.0, cell[1] / fx.scanlines.lines),
                u_grain=grain,
                u_tick=float(tick % 1024),
                u_vignette=vignette,
                u_vignette_size=fx.vignette.size,
            )
        return image

    def release(self) -> None:
        """Free the GPU objects."""
        for item in (
            *self._full, *self._quarter, *self._arrays.values(), *self._programs.values(),
        ):  # fmt: skip
            item.release()

    def _pass(self, name: str, source: Surface, target: Surface, **uniforms: object) -> Surface:
        program = self._programs[name]
        for key, value in uniforms.items():
            program[key].value = value
        source.texture.use(0)
        target.fbo.use()
        self._arrays[name].render(moderngl.TRIANGLES, vertices=3)
        return target

    def _resize(self, size: tuple[int, int]) -> None:
        if self._full and self._full[0].size == size:
            return
        for surface in (*self._full, *self._quarter):
            surface.release()
        small = (max(1, size[0] // 4), max(1, size[1] // 4))
        self._full = [Surface(self.ctx, size) for _ in range(3)]
        self._quarter = [Surface(self.ctx, small) for _ in range(2)]
