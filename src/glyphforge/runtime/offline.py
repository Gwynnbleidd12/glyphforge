"""Draw without a window."""

from __future__ import annotations

import moderngl
from PIL import Image

from glyphforge.core.config import DEFAULT_CELL, TICK_RATE
from glyphforge.core.grid import Viewport
from glyphforge.glyphs.atlas import GlyphAtlas
from glyphforge.gpu.renderer import GlyphRenderer
from glyphforge.input.state import InputSource, NullInput
from glyphforge.runtime.compose import Composer
from glyphforge.runtime.simulation import Simulation
from glyphforge.scene.scene import Scene


def render_still(
    scene: Scene,
    t: float,
    size: tuple[int, int] = (1600, 900),
    cell: tuple[int, int] = DEFAULT_CELL,
    source: InputSource | None = None,
    seed: int | None = None,
    reduced_flashing: bool = False,
) -> Image.Image:
    """Simulate ``t`` seconds of ``source`` and return the picture at that moment."""
    viewport = Viewport(*size, cell)
    atlas = GlyphAtlas(cell)
    simulation = Simulation(scene, viewport.grid(), source or NullInput(), seed)
    for _ in range(round(t * TICK_RATE)):
        simulation.tick()
    composer = Composer(scene, atlas, reduced_flashing)
    clock = simulation.clock
    shading = simulation.render(1.0)
    frame = composer.compose(shading, scene.fx, clock, t)
    margin = (shading.palette or composer.palette).bg
    ctx = moderngl.create_context(standalone=True, require=330)
    try:
        renderer = GlyphRenderer(ctx, atlas)
        renderer.draw(frame, viewport, margin, scene.fx, None, clock.tick, reduced_flashing)
        image = renderer.read()
        renderer.release()
        return image
    finally:
        ctx.release()
