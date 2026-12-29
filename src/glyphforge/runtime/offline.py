"""Draw without a window."""

from __future__ import annotations

import math
import tempfile
from collections.abc import Callable
from pathlib import Path

import moderngl
from PIL import Image

from glyphforge.audio.director import record, write_wav
from glyphforge.core.config import DEFAULT_CELL, TICK_RATE
from glyphforge.core.grid import Viewport
from glyphforge.glyphs.atlas import GlyphAtlas
from glyphforge.gpu.renderer import GlyphRenderer
from glyphforge.input.replay import ReplayInput
from glyphforge.input.state import InputSource, NullInput
from glyphforge.record.recording import Recording, RecordingError
from glyphforge.record.video import VideoWriter
from glyphforge.runtime.compose import Composer
from glyphforge.runtime.pointer import pointer
from glyphforge.runtime.simulation import Simulation
from glyphforge.scene.loader import load_scene_class
from glyphforge.scene.scene import Scene
from glyphforge.ui import Layout, Panels, Regions


def render_still(
    scene: Scene,
    t: float,
    size: tuple[int, int] = (1600, 900),
    cell: tuple[int, int] | None = None,
    source: InputSource | None = None,
    seed: int | None = None,
    reduced_flashing: bool = False,
) -> Image.Image:
    """Simulate ``t`` seconds of ``source`` and return the picture at that moment."""
    cell = cell or scene.cell or DEFAULT_CELL
    viewport = Viewport(*size, cell)
    atlas = GlyphAtlas(cell, font=scene.font)
    simulation = Simulation(scene, viewport.grid(), source or NullInput(), seed)
    for _ in range(round(t * TICK_RATE)):
        simulation.tick()
    composer = Composer(scene, atlas, reduced_flashing)
    clock = simulation.clock
    shading = simulation.render(1.0)
    frame = composer.compose(shading, scene.fx, clock, t)
    ctx = moderngl.create_context(standalone=True, require=330)
    try:
        renderer = GlyphRenderer(ctx, atlas)
        renderer.draw(frame, viewport, scene.fx, None, clock.tick, reduced_flashing)
        image = renderer.read()
        renderer.release()
        return image
    finally:
        ctx.release()


def replayed(recording: Recording) -> tuple[Simulation, Regions]:
    """The recorded session, ready to run, and how its picture is divided."""
    scene = load_scene_class(recording.scene_path)()
    regions = Layout(recording.layout).split(Viewport(*recording.size, recording.cell))
    grid = regions.scene.grid()
    if grid.shape != recording.grid:
        raise RecordingError(
            f"the recording has a grid of {recording.grid}, this version makes {grid.shape}"
        )
    source = ReplayInput(recording)
    return Simulation(scene, grid, source, recording.seed, recording.state), regions


def video_size(
    recorded: tuple[int, int], scale: float = 1.0, size: tuple[int, int] | None = None
) -> tuple[int, int]:
    """Size of the video in pixels, always even. Raises ValueError for another shape."""
    if size is not None:
        if size[0] % 2 or size[1] % 2:
            raise ValueError(f"a video needs an even size, got {size[0]}x{size[1]}")
        if abs(size[0] / size[1] / (recorded[0] / recorded[1]) - 1.0) > 0.005:
            w, h = recorded
            height = round(size[0] * h / w / 2) * 2
            raise ValueError(
                f"the recording is {w}x{h} and cannot become {size[0]}x{size[1]}: the shape is "
                f"different. Use e.g. {size[0]}x{height}, or record with --size"
            )
        return size
    if scale <= 0.0:
        raise ValueError("scale must be positive")
    return tuple(max(2, int(side * scale) // 2 * 2) for side in recorded)


def export_video(
    recording: Recording,
    out: Path,
    fps: int = 60,
    scale: float = 1.0,
    size: tuple[int, int] | None = None,
    quality: str = "normal",
    progress: Callable[[int, int], None] | None = None,
) -> tuple[int, int]:
    """Run a recorded session again and write it as MP4 with sound; returns the video size.

    The cells stay the same; a bigger video has bigger, sharper characters. They are drawn
    at a whole multiple of the recorded size and only then made smaller if necessary.
    """
    if fps not in (30, 60):
        raise ValueError("fps must be 30 or 60")
    target = video_size(recording.size, scale, size)
    n = max(1, math.ceil(target[0] / recording.size[0] - 0.01))
    simulation, regions = replayed(recording)
    with tempfile.TemporaryDirectory() as folder:
        audio = None
        if simulation.scene.sounds or simulation.scene.voices:
            audio = Path(folder) / "sound.wav"
            write_wav(audio, record(replayed(recording)[0], recording.seconds))
        regions = regions.scaled(n)
        view, outer = regions.scene, regions.outer
        ctx = moderngl.create_context(standalone=True, require=330)
        try:
            atlas = GlyphAtlas(view.cell, font=simulation.scene.font)
            renderer = GlyphRenderer(ctx, atlas)
            composer = Composer(simulation.scene, atlas, recording.reduced_flashing)
            panels = Panels(recording.scene_path, regions, recording.handle)
            panels.attach(simulation)
            source = (outer.width, outer.height)
            with VideoWriter(out, source, target, fps, quality, audio) as video:
                for tick in range(1, recording.ticks + 1):
                    simulation.tick()
                    if (tick - 1) % (TICK_RATE // fps):
                        continue
                    frame = composer.compose(
                        simulation.render(1.0),
                        simulation.scene.fx,
                        simulation.clock,
                        simulation.render_time(1.0),
                    )
                    fbo = renderer.draw(
                        frame,
                        view,
                        simulation.scene.fx,
                        tick=tick,
                        reduced=recording.reduced_flashing,
                        layers=panels.layers(frame),
                        pointer=pointer(simulation, view),
                        scale=n,
                    )
                    video.write(fbo.read(components=3, alignment=1))
                    if progress is not None:
                        progress(tick, recording.ticks)
            renderer.release()
        finally:
            ctx.release()
    return target
