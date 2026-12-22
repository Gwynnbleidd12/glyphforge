from pathlib import Path

import numpy as np
import pytest

from glyphforge import Scene, Shading
from glyphforge.core.config import DT
from glyphforge.core.grid import Grid
from glyphforge.glyphs import GlyphAtlas
from glyphforge.input.gestures import Gestures
from glyphforge.input.live import LiveInput
from glyphforge.input.script import ScriptInput
from glyphforge.input.state import InputState, NullInput
from glyphforge.react import CellBuffer
from glyphforge.runtime.compose import Composer
from glyphforge.runtime.simulation import Simulation
from glyphforge.scene import load_scene_class

ROOT = Path(__file__).resolve().parents[1]
MEMBRANE = ROOT / "scenes" / "membrane.py"
DEMO = ROOT / "scenes" / "membrane_demo.json"


class Recorder(Scene):
    def setup(self, ctx):
        self.seen = []
        self.marks = CellBuffer(ctx.grid)

    def update(self, ctx):
        self.seen.append(ctx.input)

    def render(self, ctx):
        return Shading(luma=np.zeros(ctx.grid.shape, np.float32))


def membrane(source, seed=None):
    return Simulation(load_scene_class(MEMBRANE)(), Grid.create(30, 90), source, seed)


def fingerprint(sim):
    s = sim.scene
    return (
        s.focus.value, s.focus.velocity, s.shock.value, s.press.value,
        s.scars.value.tobytes(), s.waves.tobytes(), sim._rng.random(),
    )  # fmt: skip


def test_same_input_gives_same_state_at_any_frame_rate():
    ticks = 180
    results = []
    for fps in (30, 60, 144):
        sim = membrane(ScriptInput.load(DEMO))
        while sim.tick_count < ticks:
            sim.advance(1.0 / fps)
            sim.render()  # drawing must not matter
        assert sim.tick_count == ticks
        results.append(fingerprint(sim))
    assert results[0] == results[1] == results[2]
    assert sim.scene.pokes == 2


def test_render_does_not_change_state():
    sim = membrane(ScriptInput.load(DEMO))
    for _ in range(70):
        sim.tick()
    first = sim.render(0.5).luma
    np.testing.assert_array_equal(first, sim.render(0.5).luma)


def test_clicks_between_ticks_arrive_exactly_once():
    source = LiveInput()
    sim = Simulation(Recorder(), Grid.create(10, 20), source)
    sent = 0
    for frame in range(300):  # 144 fps, so many frames run no tick at all
        if frame % 2 == 0:
            source.press("left", sent, 0.0)
            source.release("left", sent, 0.0)
            source.key_down("a")
            source.key_up("a")
            sent += 1
        sim.advance(1.0 / 144)
    sim.tick()
    presses = [p for state in sim.scene.seen for p in state.pressed]
    releases = [p for state in sim.scene.seen for p in state.released]
    assert [p[1] for p in presses] == list(range(sent))
    assert len(releases) == sent
    assert any("a" in state.keys_pressed for state in sim.scene.seen)
    assert not any(state.keys_down for state in sim.scene.seen)


def test_one_frame_with_several_ticks_delivers_a_click_once():
    source = LiveInput()
    sim = Simulation(Recorder(), Grid.create(10, 20), source)
    source.press("left", 0.0, 0.0)
    assert sim.advance(4.5 * DT) == 4
    assert [len(s.pressed) for s in sim.scene.seen] == [1, 0, 0, 0]
    assert all("left" in s.buttons for s in sim.scene.seen)


def test_long_stall_drops_time():
    sim = Simulation(Recorder(), Grid.create(10, 20), NullInput())
    assert sim.advance(10.0) == 5
    assert sim.advance(0.0) == 0
    assert 0.0 <= sim.alpha <= 1.0


def test_losing_focus_releases_everything():
    source = LiveInput()
    source.press("left", 0.1, 0.2)
    source.key_down("space")
    source.take(1)
    source.release_all()
    state = source.take(2)
    assert not state.buttons and not state.keys_down
    assert state.released == (("left", 0.1, 0.2),)


def test_buffers_follow_a_resize():
    sim = Simulation(Recorder(), Grid.create(10, 20), NullInput())
    sim.resize(Grid.create(30, 40))
    assert sim.scene.marks.value.shape == (30, 40)


def drive(points, press_at_end=True):
    gestures = Gestures()
    for point in points:
        gestures.update(InputState(cursor=point), DT)
    if press_at_end:
        gestures.update(InputState(cursor=points[-1], pressed=(("left", *points[-1]),)), DT)
    return gestures


def test_velocity_of_a_steady_move():
    gestures = drive([(i * 2.0 * DT, 0.0) for i in range(60)], press_at_end=False)
    assert gestures.velocity == pytest.approx((2.0, 0.0), abs=0.01)
    assert gestures.speed == pytest.approx(2.0, abs=0.01)
    assert gestures.pokes == ()


def test_poke_strength_is_graded():
    still = drive([(0.0, 0.0)] * 30).pokes[0]
    slow = drive([(i * 1.0 * DT, 0.0) for i in range(30)]).pokes[0]
    fast = drive([(i * 10.0 * DT, 0.0) for i in range(30)]).pokes[0]
    assert still.strength == pytest.approx(0.25)
    assert still.strength < slow.strength < 0.6 < fast.strength <= 1.0


def test_entering_the_window_is_not_a_fast_move():
    gestures = Gestures()
    gestures.update(InputState(cursor=None), DT)
    gestures.update(InputState(cursor=(1.5, 0.9)), DT)
    assert gestures.speed == 0.0


def test_script_errors_are_clear():
    for bad in ({"t": 1}, {"move": [0, 0]}, {"t": 1, "mvoe": [0, 0]}):
        with pytest.raises(ValueError, match="event needs"):
            ScriptInput([bad])


def test_membrane_runs_and_reacts():
    sim = membrane(ScriptInput.load(DEMO))
    composer = Composer(sim.scene, GlyphAtlas())
    for _ in range(100):
        sim.tick()
    shading = sim.render(1.0)
    assert shading.luma.dtype == np.float32 and shading.color.dtype == np.float32
    frame = composer.compose(shading)
    assert frame.glyph.dtype == np.uint16 and frame.shape == (30, 90)
    assert [e.name for e in sim.events] == ["poke", "poke"]
    calm = membrane(NullInput())
    for _ in range(100):
        calm.tick()
    assert np.abs(shading.luma - calm.render(1.0).luma).max() > 0.2
