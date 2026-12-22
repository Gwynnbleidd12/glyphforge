"""Measure every stage of a frame without a window: python scripts/bench.py scenes/membrane.py

The GPU stage waits for the GPU to finish, so it is the real cost, unlike in the live overlay.
"""

import argparse
from pathlib import Path

import moderngl

from glyphforge.core.config import parse_pair, parse_size
from glyphforge.core.grid import Viewport
from glyphforge.core.profiling import Profiler
from glyphforge.glyphs import GlyphAtlas
from glyphforge.gpu import GlyphRenderer
from glyphforge.input.script import ScriptInput
from glyphforge.runtime.compose import Composer
from glyphforge.runtime.simulation import Simulation
from glyphforge.scene import load_scene_class

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("scene", type=Path)
parser.add_argument("--size", type=parse_size, default=(1600, 900))
parser.add_argument("--cell", type=parse_pair, default=(8, 16))
parser.add_argument("--frames", type=int, default=600)
args = parser.parse_args()

# A busy player: always moving, two pokes per second.
events = []
for i in range(args.frames // 30 + 1):
    x, y = (0.5, -0.3) if i % 2 else (-0.4, 0.35)
    events += [
        {"t": i * 0.5 + 0.02, "move": [x, y], "over": 0.3},
        {"t": i * 0.5 + 0.4, "poke": [x, y]},
    ]

viewport = Viewport(*args.size, args.cell)
atlas = GlyphAtlas(args.cell)
scene = load_scene_class(args.scene)()
simulation = Simulation(scene, viewport.grid(), ScriptInput(events))
composer = Composer(scene, atlas)
ctx = moderngl.create_context(standalone=True, require=330)
renderer = GlyphRenderer(ctx, atlas)
profiler = Profiler(window=args.frames)

for _ in range(args.frames):
    with profiler.stage("frame"):
        with profiler.stage("update"):
            simulation.tick()
        with profiler.stage("render"):
            shading = simulation.render(1.0)
        with profiler.stage("map"):
            frame = composer.compose(shading)
        with profiler.stage("gpu"):
            renderer.draw(frame, viewport, composer.palette.bg)
            ctx.finish()

print(f"{ctx.info['GL_RENDERER']}, grid {viewport.cols}x{viewport.rows}, {args.frames} frames")
print("\n".join(profiler.report()[1:]))
