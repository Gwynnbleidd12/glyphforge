import math
from pathlib import Path

import numpy as np
import pytest

from glyphforge.core.grid import Grid
from glyphforge.input.script import ScriptInput
from glyphforge.runtime.simulation import Simulation
from glyphforge.scene import load_scene_class

SCENE = Path(__file__).resolve().parents[1] / "scenes" / "vigil" / "scene.py"


def run(script, seconds, watch=None):
    """Play a script; returns the simulation and what ``watch(scene)`` gave each tick."""
    sim = Simulation(load_scene_class(SCENE)(), Grid.create(52, 160), script)
    seen = []
    for _ in range(round(seconds * 60)):
        sim.tick()
        if watch:
            seen.append(watch(sim.scene))
    return sim, seen


def opening(scene):
    pose = scene.pose_at(1.0, 0.0)
    return pose.upper


def test_gaze_follows_in_jumps():
    script = ScriptInput().move((-1.3, 0.0)).wait(1.0).move((1.3, 0.0), over=1.0)
    sim, seen = run(script, 3.0, lambda s: s.gaze.value[0])
    assert np.mean(seen[60:75]) < -0.6
    assert np.mean(seen[-30:]) > 0.6
    step = np.abs(np.diff(seen[80:140]))  # while the hand moves steadily
    assert (step < 0.012).mean() > 0.35  # often at rest
    assert step.max() > 5 * np.median(step)  # and then quick


def test_gaze_reacts_late_but_not_too_late():
    script = ScriptInput().move((-1.3, 0.0)).wait(1.0).move((1.3, 0.0), over=0.0)
    _, seen = run(script, 2.0, lambda s: s.gaze.value[0])
    moved = (
        next(i for i, x in enumerate(seen) if i > 78 and x > 0.0) - 78
    )  # the first move takes 0.3 s
    assert 4 <= moved <= 16  # ticks


def test_it_trembles_when_still_and_looks_around_when_alone():
    _, seen = run(ScriptInput().move((0.5, 0.0)), 6.0, lambda s: s.gaze.value[0])
    assert 0.004 < np.std(seen[120:]) < 0.06
    _, seen = run(ScriptInput(), 15.0, lambda s: s.gaze.value[0])
    assert np.ptp(seen) > 0.4


def test_slow_approach_opens_and_fast_approach_squints():
    def pupil(scene):
        return scene.pose_at(1.0, 0.0).pupil

    slow = ScriptInput().move((1.6, 0.8)).wait(0.3).move((0.2, 0.1), over=3.0)
    sim, seen = run(slow, 3.2, pupil)
    assert max(seen) > sim.scene.pose.pupil + 0.12
    assert sim.scene.reflexes.threat.value < 0.05
    fast = ScriptInput().move((1.6, 0.8)).wait(0.3).move((0.2, 0.1), over=0.15)
    sim, seen = run(fast, 1.2, lambda s: s.reflexes.threat.value)
    assert max(seen) > 0.6


def poke_script(over):
    return ScriptInput().move((1.7, -0.9)).wait(1.0).move((0.8, 0.1), over=over).poke()


def test_flinch_starts_on_the_same_tick_and_is_graded():
    soft, hard = (run(poke_script(over), 1.0 + over) for over in (2.0, 0.12))
    peaks = []
    for sim, _ in (soft, hard):
        before = sim.scene.reflexes.flinch.value
        while not any(e.name == "flinch" for e in sim.events):
            sim.tick()
        assert sim.scene.reflexes.flinch.value > before
        values = []
        for _ in range(12):
            values.append(sim.scene.reflexes.flinch.value)
            sim.tick()
        peaks.append(max(values))
    assert peaks[0] < 0.4 < 0.75 < peaks[1]
    assert opening(hard[0].scene) < opening(soft[0].scene)


def test_a_mark_stays_on_the_ball_and_shows():
    script = poke_script(0.12).wait(0.5).move((-1.2, 0.0), over=1.0)  # it looks away
    sim, _ = run(script, 8.0)
    scene = sim.scene
    assert len(scene.reflexes.marks) == 1
    pose = scene.pose_at(1.0, 0.0)
    clean = scene.pose_at(1.0, 0.0)
    clean.marks = np.zeros((0, 4), np.float32)
    difference = np.abs(scene.body.draw(pose).color - scene.body.draw(clean).color).max(axis=-1)
    assert (difference > 0.2).sum() > 15
    u, v = scene.reflexes.marks[0].u, scene.reflexes.marks[0].v
    run_on = [sim.tick() for _ in range(600)]
    assert run_on and (scene.reflexes.marks[0].u, scene.reflexes.marks[0].v) == (u, v)


def test_marks_merge_heal_and_are_limited():
    sim, _ = run(ScriptInput(), 0.1)
    reflexes = sim.scene.reflexes
    reflexes.bruise(0.5, 0.0, 0.5)
    reflexes.bruise(0.52, 0.0, 0.3)
    assert len(reflexes.marks) == 1
    assert reflexes.marks[0].strength == pytest.approx(0.8)
    for _ in range(60 * 300):
        reflexes.step(1 / 60, None, (0.0, 0.0), 0.0)
    assert 0.3 < reflexes.marks[0].strength < 0.35  # healed, but not gone
    for i in range(20):
        reflexes.bruise(math.cos(i), math.sin(i), 0.5)
    assert len(reflexes.marks) == 8


def test_poke_beside_the_eye_leaves_no_mark():
    sim, _ = run(ScriptInput().move((0.0, -0.98)).wait(0.2).poke(), 1.0)
    flinch = next(e for e in sim.events if e.name == "flinch")
    assert not flinch.data["on_ball"]
    assert sim.scene.reflexes.marks == []


@pytest.mark.parametrize("shape", [(52, 160), (120, 67), (6, 12)])
def test_rough_play_stays_finite_and_repeats(shape):
    def play():
        script = ScriptInput().move((0.9, 0.9)).shake(1.0)
        for i in range(12):
            script.move((math.sin(i * 2.4), 0.6 * math.cos(i * 1.7)), over=0.08).poke()
        sim = Simulation(load_scene_class(SCENE)(), Grid.create(*shape), script.leave())
        for _ in range(240):
            sim.tick()
            if sim.tick_count % 8 == 0:
                shading = sim.render(0.5)
                assert shading.luma.dtype == shading.color.dtype == np.float32
                assert np.isfinite(shading.luma).all() and np.isfinite(shading.color).all()
        return shading, sim.scene.gaze.value

    (a, gaze_a), (b, gaze_b) = play(), play()
    assert gaze_a == gaze_b
    np.testing.assert_array_equal(a.color, b.color)
