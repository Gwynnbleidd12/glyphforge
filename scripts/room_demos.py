"""Scripted visits to the rooms of scenes/playground.py: stills and timings.

python scripts/room_demos.py stills     saves out/room-<n>.png
python scripts/room_demos.py timings    prints the cost of every stage per room
"""

import sys
from pathlib import Path

import moderngl

from glyphforge.core.grid import Viewport
from glyphforge.core.profiling import Profiler
from glyphforge.glyphs import GlyphAtlas
from glyphforge.gpu import GlyphRenderer
from glyphforge.input.script import ScriptInput
from glyphforge.runtime.compose import Composer
from glyphforge.runtime.offline import render_still
from glyphforge.runtime.simulation import Simulation
from glyphforge.scene import load_scene_class

SCENE = Path(__file__).resolve().parents[1] / "scenes" / "playground.py"


def visit(room: int) -> ScriptInput:
    """A few seconds of typical play in a room (1-6)."""
    script = ScriptInput().key(str(room)).wait(0.6)
    if room == 1:
        script.move((-1.0, 0.4)).move((0.2, -0.3), 0.5).poke().wait(0.25).poke((0.9, 0.3)).wait(0.3)
    elif room == 2:
        script.move((-0.9, 0.0)).wait(0.6).move((0.4, 0.1), 0.35).wait(0.15)
    elif room == 3:
        script.move((0.3, 0.24)).drag((0.45, -0.7), 0.4).wait(0.12)
    elif room == 4:
        script.move((-1.0, -0.4))
        script.drag((0.6, 0.1), 0.3).move((-0.6, 0.5), 0.2).drag((0.9, -0.5), 0.5).wait(0.2)
    elif room == 5:
        script.move((-1.1, 0.5)).move((0.0, 0.1), 0.4).move((1.0, 0.6), 0.5).wait(0.15)
    else:
        script.move((0.0, 0.0)).shake(0.6)
    return script


def timings(frames: int = 400) -> None:
    """Median / p95 milliseconds; the GPU stage waits for the GPU to finish."""
    viewport, atlas = Viewport(1600, 900, (8, 16)), GlyphAtlas((8, 16))
    ctx = moderngl.create_context(standalone=True, require=330)
    renderer = GlyphRenderer(ctx, atlas)
    print(f"{ctx.info['GL_RENDERER']}, grid {viewport.cols}x{viewport.rows}, {frames} frames")
    stages = ("update", "render", "map", "gpu", "total")
    print("room  " + "".join(f"{name:>14}" for name in stages))
    for room in range(1, 7):
        scene = load_scene_class(SCENE)()
        script = visit(room)
        while script.seconds < frames / 60:  # keep playing
            script.move((0.8, 0.3), 0.3).drag((-0.7, -0.4), 0.4).poke().shake(0.4)
        simulation = Simulation(scene, viewport.grid(), script)
        composer, profiler = Composer(scene, atlas), Profiler(window=frames)
        for _ in range(frames):
            with profiler.stage("total"):
                with profiler.stage("update"):
                    simulation.tick()
                with profiler.stage("render"):
                    shading = simulation.render(1.0)
                with profiler.stage("map"):
                    frame = composer.compose(shading, scene.fx, simulation.clock)
                with profiler.stage("gpu"):
                    renderer.draw(frame, viewport, None, scene.fx, tick=simulation.tick_count)
                    ctx.finish()
        cells = ("{:6.2f} /{:6.2f}".format(*profiler.stats_ms(name)) for name in stages)
        print(f"{room:<6}" + "".join(cells))


if __name__ == "__main__":
    if sys.argv[1:] == ["timings"]:
        timings()
    else:
        for number in range(1, 7):
            demo = visit(number)
            path = Path("out") / f"room-{number}.png"
            path.parent.mkdir(exist_ok=True)
            render_still(load_scene_class(SCENE)(), demo.seconds, source=demo).save(path)
            print(f"saved {path}")
