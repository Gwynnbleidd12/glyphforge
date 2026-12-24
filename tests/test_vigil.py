import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from glyphforge.core.grid import Grid
from glyphforge.glyphs import GlyphAtlas
from glyphforge.input.state import NullInput
from glyphforge.runtime.compose import Composer
from glyphforge.runtime.simulation import Simulation
from glyphforge.scene import load_scene_class

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from vigil_poses import POSES  # noqa: E402

SCENE = ROOT / "scenes" / "vigil" / "scene.py"


def start(shape=(56, 200)):
    sim = Simulation(load_scene_class(SCENE)(), Grid.create(*shape), NullInput())
    sim.tick()
    return sim


@pytest.mark.parametrize("shape", [(56, 200), (50, 87), (120, 67), (6, 12)])
def test_every_pose_is_finite_float32(shape):
    sim = start(shape)
    extremes = [{"gaze": (x, y), "pupil": 0.9} for x in (-1, 1) for y in (-1, 1)]
    for values in [*POSES.values(), *extremes]:
        shading = sim.scene.body.draw(replace(sim.scene.pose, **values))
        for array in (shading.luma, shading.color):
            assert array.dtype == np.float32
            assert array.shape[:2] == shape
            assert np.isfinite(array).all()


def test_lids_hide_the_iris_and_the_gaze_moves_it():
    sim = start()
    body, pose = sim.scene.body, sim.scene.pose

    def iris(**values):
        shading = body.draw(replace(pose, blood=0.0, **values))
        red, green = shading.color[..., 0], shading.color[..., 1]
        return (green < 0.3 * red) & ~body.sparks & (shading.luma > 0.3)

    assert iris().sum() > 100
    assert iris(upper=0.0, lower=0.0).sum() == 0
    left, right = (np.nonzero(iris(gaze=(x, 0.0)))[1].mean() for x in (-0.6, 0.6))
    assert right - left > 40


def test_it_blinks_and_repeats():
    first, second = start(), start()
    for sim in (first, second):
        for _ in range(60 * 20):
            sim.tick()
    np.testing.assert_array_equal(first.render(0.5).luma, second.render(0.5).luma)
    names = [event.name for event in first.events]
    assert "blink" in names and "beat" in names


def test_brightness_drives_the_character_and_the_color():
    sim = start((52, 160))
    body = sim.scene.body
    atlas = GlyphAtlas(sim.scene.cell, font=sim.scene.font)
    composer = Composer(sim.scene, atlas)
    for values in POSES.values():
        frame = composer.compose(body.draw(replace(sim.scene.pose, **values)))
        used = {atlas.chars[i] for i in np.unique(frame.glyph)}
        assert used <= set(" `-:=+*#%&@")
    shading = body.draw(replace(sim.scene.pose, gaze=(0.0, 0.0), blood=0.0))
    frame = composer.compose(shading)
    white = shading.color[..., 1] > 0.85 * shading.color[..., 0]  # bone only
    order = {atlas.index(c): i for i, c in enumerate(" `-:=+*#%&@")}
    step = np.vectorize(order.get)(frame.glyph)
    light = frame.fg.max(axis=-1)
    assert light[white & (step <= 4)].mean() < light[white & (step >= 8)].mean()
    assert frame.fg.max(axis=-1).min() > 0.15  # dimmed, never swallowed
    # The pupil is empty around the small reflection.
    ring = np.hypot(sim.grid.x, sim.grid.y)
    assert (step[(ring > 0.12) & (ring < 0.17)] <= 1).all()


def test_scene_chooses_cell_and_font():
    scene = load_scene_class(SCENE)
    assert scene.cell == (10, 17)
    plain = GlyphAtlas(scene.cell)
    bold = GlyphAtlas(scene.cell, font=scene.font)
    assert bold.density[bold.index("#")] > 1.5 * plain.density[plain.index("#")]
