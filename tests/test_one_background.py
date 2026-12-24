"""Characters make the picture; the background is one color in the whole frame."""

from dataclasses import fields
from pathlib import Path

import numpy as np
import pytest

from glyphforge.core.frame import Shading
from glyphforge.core.grid import Grid
from glyphforge.glyphs import RAMPS, GlyphAtlas
from glyphforge.input.script import ScriptInput
from glyphforge.runtime.compose import Composer
from glyphforge.runtime.simulation import Simulation
from glyphforge.scene import load_scene_class

SCENES = Path(__file__).resolve().parents[1] / "scenes"
CASES = [("membrane.py", ""), ("vigil/scene.py", "")]
CASES += [("playground.py", str(room)) for room in range(1, 7)]


def test_a_scene_cannot_choose_a_background():
    assert "bg" not in {field.name for field in fields(Shading)}


@pytest.mark.parametrize(("scene", "key"), CASES)
def test_frame_has_one_background_even_with_every_cell_effect(scene, key):
    script = ScriptInput()
    if key:
        script.key(key)
    script.move((0.3, 0.1), 0.2).poke().shake(0.5).wait(0.2)
    sim = Simulation(load_scene_class(SCENES / scene)(), Grid.create(45, 160), script)
    composer = Composer(sim.scene, GlyphAtlas())
    for _ in range(round(script.seconds * 60)):
        sim.tick()
    shading = sim.render(1.0)
    expected = (shading.palette or sim.scene.palette).bg
    fx = sim.scene.fx
    fx.reset()
    frame = composer.compose(shading, fx, sim.clock)
    assert frame.bg.shape == (3,)  # one color, not one per cell
    np.testing.assert_array_equal(frame.bg, expected)
    fx.drip.amount = fx.glitch.amount = fx.scramble.amount = fx.flicker.amount = 0.7
    assert composer.compose(shading, fx, sim.clock).bg.shape == (3,)


@pytest.mark.parametrize("cell", [(8, 16), (10, 20), (12, 24)])
@pytest.mark.parametrize("name", ["classic", "blocks"])
def test_general_ramps_get_fuller_at_every_step(name, cell):
    atlas = GlyphAtlas(cell)
    density = atlas.density[RAMPS[name].indices(atlas)]
    assert (np.diff(density) > 0).all()


def test_symbols_keep_their_hand_made_order():
    ramp, atlas = RAMPS["symbols"], GlyphAtlas((10, 17))
    assert ramp.chars == " `-:=+*#%&@"
    assert [atlas.chars[i] for i in ramp.indices(atlas)] == list(ramp.chars)
