import sys
from pathlib import Path

import numpy as np
import pytest

from glyphforge.core.grid import Grid
from glyphforge.glyphs import GlyphAtlas
from glyphforge.input.script import ScriptInput
from glyphforge.input.state import NullInput
from glyphforge.runtime.compose import Composer
from glyphforge.runtime.simulation import Simulation
from glyphforge.scene import load_scene_class

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from room_demos import visit  # noqa: E402

SCENE = ROOT / "scenes" / "playground.py"
ATLAS = GlyphAtlas()


def start(source, shape=(45, 160)):
    return Simulation(load_scene_class(SCENE)(), Grid.create(*shape), source)


@pytest.mark.parametrize("room", range(1, 7))
def test_room_reacts_resizes_and_repeats(room):
    def run(fps):
        script = visit(room)
        sim = start(script)
        ticks = round(script.seconds * 60)
        while sim.tick_count < ticks:
            sim.advance(1 / fps)
        return sim

    sim, again = run(60), run(144)
    assert sim.scene.index == room - 1
    shading = sim.render(1.0)
    assert np.asarray(shading.luma).dtype == np.float32
    np.testing.assert_array_equal(shading.luma, again.render(1.0).luma)

    quiet = start(ScriptInput().key(str(room)))
    for _ in range(sim.tick_count):
        quiet.tick()
    assert np.abs(quiet.render(1.0).luma - shading.luma).max() > 0.2

    composer = Composer(sim.scene, ATLAS)
    for shape in ((40, 70), (100, 90), (12, 30)):
        sim.resize(Grid.create(*shape))
        sim.tick()
        frame = composer.compose(sim.render(0.5), sim.scene.fx, sim.clock)
        assert frame.shape == shape


def test_letters_fall_apart_and_come_back():
    sim = start(ScriptInput().key("6").wait(0.5).move((0, 0)).shake(0.8).wait(6))
    distance = []
    for _ in range(420):
        sim.tick()
        room = sim.scene.rooms[5]
        distance.append(float(np.abs(room.bits.pos - room.home).mean()))
    assert max(distance) > 0.2
    assert distance[-1] < 0.01
    assert room.mood.state == "whole"


def test_rope_swings_and_settles():
    sim = start(visit(3))
    room = None
    widest = 0.0
    for _ in range(900):
        sim.tick()
        room = sim.scene.rooms[2]
        widest = max(widest, float(np.abs(room.shape - room.rest).max()))
    assert 0.5 < widest < 2.0
    assert np.abs(room.shape - room.rest).max() < 0.02


def test_reload_keeps_the_room():
    sim = start(ScriptInput().key("4").wait(1))
    sim.tick()
    state = sim.scene.save_state()
    again = Simulation(load_scene_class(SCENE)(), sim.grid, NullInput(), state=state)
    assert again.scene.index == 3


def test_swarm_does_not_collapse_into_clumps():
    script = ScriptInput().key("2")
    for _ in range(12):  # chase them around for a while
        script.move((1.2, 0.6), 0.3).poke().move((-1.2, -0.5), 0.3).poke().move((0.0, 0.7), 0.3)
    script.wait(1.0)
    sim = start(script)
    for _ in range(round(script.seconds * 60)):
        sim.tick()
    density = sim.scene.rooms[1].bugs.density(sim.grid)
    assert density.sum() > 1700  # nearly all of them are still on screen
    assert (density > 0).sum() > 600
