import importlib
import sys
from pathlib import Path

import numpy as np
import pytest

from glyphforge.core.grid import Grid
from glyphforge.input.script import ScriptInput
from glyphforge.runtime.simulation import Simulation
from glyphforge.scene import load_scene_class

SCENES = Path(__file__).resolve().parents[1] / "scenes"
sys.path.insert(0, str(SCENES))
mind_module = importlib.import_module("vigil.mind")
Mind, Senses, MOODS = mind_module.Mind, mind_module.Senses, mind_module.MOODS

DT = 1 / 60


class Life:
    """A mind with a clock."""

    def __init__(self):
        self.mind = Mind()
        self.rng = np.random.default_rng(1)
        self.events, self.moods = [], ["calm"]

    def live(self, seconds, **senses):
        for _ in range(round(seconds / DT)):
            self.events += self.mind.step(DT, Senses(**senses), self.rng)
            if self.mind.mood != self.moods[-1]:
                self.moods.append(self.mind.mood)
        return self

    def poke(self, times, strength=1.0, every=0.5):
        kinds = []
        for _ in range(times):
            kinds.append(self.mind.poke(strength))
            self.live(every, present=True, speed=1.0)
        return kinds


def test_ten_hard_pokes_go_from_surprise_over_pain_to_fury():
    life = Life()
    kinds = life.poke(10, strength=0.9)
    assert kinds[0] == "surprise" and kinds[1] == "pain" and kinds[-1] == "anger"
    assert life.moods.index("hurt") < life.moods.index("furious")


def test_a_life_of_pokes_hardens_it():
    def until_furious(pokes):
        life = Life()
        life.mind.pokes = pokes
        first = life.poke(1)[0]
        count = 1
        while "furious" not in life.moods:
            life.poke(1)
            count += 1
            assert count < 40
        return first, count, life.mind.numb

    first, count, numb = until_furious(0)
    old_first, old_count, old_numb = until_furious(400)
    assert (first, old_first) == ("surprise", "pain")
    assert old_count < count
    assert old_numb < numb - 0.2


def test_soft_pokes_far_apart_do_not_enrage():
    life = Life()
    life.poke(10, strength=0.25, every=3.0)
    assert "furious" not in life.moods and "hurt" not in life.moods


def test_stroking_builds_trust_and_soothes():
    life = Life()
    life.poke(2)
    pain, trust = life.mind.pain.value, life.mind.trust.value
    life.live(4.0, present=True, stroke=1.0, speed=0.5)
    assert life.mind.trust.value > trust + 0.3
    assert life.mind.pain.value < pain - 0.4
    assert life.mind.anger.value < 0.05


def test_a_minute_of_silence_puts_it_to_sleep_and_speed_startles_it():
    life = Life()
    for second in range(60):
        life.live(1.0, idle=float(second), stillness=float(second))
    assert life.mind.mood == "asleep"
    life.live(0.1, present=True, speed=4.0)
    assert life.mind.mood == "wary"
    assert "startle" in life.events


def test_a_slow_hand_wakes_it_gently():
    life = Life()
    life.mind.fatigue.value = 1.0
    life.mind.machine.go("asleep")
    life.live(6.0, present=True, speed=0.3, near=0.8, invited=1.0)
    assert life.mind.mood in ("calm", "curious")
    assert "startle" not in life.events


@pytest.mark.parametrize("mood", MOODS)
@pytest.mark.parametrize("present", [False, True])
def test_no_mood_lasts_forever(mood, present):
    life = Life()
    mind = life.mind
    mind.pain.value = mind.anger.value = mind.dizziness.value = 1.0
    mind.alarm.value = mind.fatigue.value = mind.curiosity.value = 1.0
    mind.trust.value = 0.0
    mind.machine.go(mood)
    for second in range(150):
        life.live(1.0, present=present, idle=float(second), stillness=float(second))
        if mind.mood == "consuming" and present and second > 20:
            mind.swallow()  # the scene always gets there, see below
        if mind.mood != mood:
            return
    pytest.fail(f"stuck in {mood}")


def test_staring_contest_has_two_endings():
    lost = Life()
    lost.live(4.0, present=True, near=0.8, stillness=5.0)
    assert lost.mind.staring > 0.0
    lost.live(0.1, present=True, near=0.8, stillness=0.0, speed=1.0)
    assert "stare_won" in lost.events
    won = Life().live(20.0, present=True, near=0.8, stillness=9.0)
    assert won.events.count("stare_lost") == 1
    assert won.mind.staring == 0.0


# -- in the scene ----------------------------------------------------------------------


def play(script, seconds, watch=lambda scene: None):
    sim = Simulation(load_scene_class(SCENES / "vigil/scene.py")(), Grid.create(52, 160), script)
    seen, events = [], []
    for _ in range(round(seconds * 60)):
        sim.tick()
        seen.append(watch(sim.scene))
        events += [e.name for e in sim.events if e.tick == sim.tick_count]
    return sim, seen, events


def upper(scene):
    return scene.pose_at(1.0, 0.0).upper


def test_pressing_props_the_lids_open_until_it_cries():
    script = ScriptInput().move((0.9, 0.1)).wait(0.5).hold(8.0)
    sim, seen, events = play(script, 8.5, upper)
    assert min(seen[120:]) > 0.9
    assert sim.scene.tears.value > 0.5
    assert sim.scene.pose_at(1.0, 0.0).blood > 0.8


def test_the_lid_can_be_pulled_down_and_snaps_back():
    script = ScriptInput().move((0.0, -0.84)).wait(0.7).drag((0.0, 0.3), over=1.0).wait(1.0)
    sim, seen, events = play(script, 4.0, upper)
    assert sim.scene.reflexes.marks == []
    assert np.mean(seen[105:119]) < 0.35  # well after the flinch
    assert np.max(seen[125:160]) > 0.8
    assert "snap" in events


def test_stroking_the_lid_makes_it_heavy():
    script = ScriptInput().move((-0.6, -0.9)).wait(0.2)
    for i in range(4):
        script.move((0.6 if i % 2 == 0 else -0.6, -0.9), over=1.8)
    sim, seen, _ = play(script, 7.0, upper)
    assert sim.scene.mind.trust.value > 0.6
    assert sim.scene.mind.mood in ("calm", "curious")
    assert np.mean(seen[-60:]) < seen[30] - 0.2


def test_shaking_makes_it_dizzy():
    script = ScriptInput().move((0.0, 0.6)).wait(0.2).shake(2.2, amplitude=0.5)
    _, seen, _ = play(script, 14.0, lambda s: s.mind.mood)
    assert "dizzy" in seen and seen[-1] != "dizzy"


def rage(script):
    for i in range(16):
        script.move((0.9, -0.95), over=0.25).move((0.9, 0.1 * (i % 3)), over=0.1).poke()
    return script


def hunt(script, seconds=30.0):
    sim, moods, events = play(script, seconds, lambda s: (s.mind.mood, s.cursor))
    names = [mood for mood, _ in moods]
    return names, moods, events


def test_fury_swallows_the_cursor_and_starts_over():
    names, moods, events = hunt(rage(ScriptInput().move((1.6, -0.9))))
    assert "furious" in names and "consuming" in names
    assert events.count("swallow") == 1
    assert all((cursor == "scene") == (mood == "consuming") for mood, cursor in moods)
    assert names[-1] not in ("consuming", "furious")


def test_resisting_makes_the_hunt_longer_and_leaving_ends_it():
    still = hunt(rage(ScriptInput().move((1.6, -0.9))))[0]
    fight = rage(ScriptInput().move((1.6, -0.9)))
    for _ in range(12):
        fight.move((1.0, 0.0), over=0.05).move((1.7, 0.0), over=0.4)
    assert hunt(fight)[0].count("consuming") >= still.count("consuming")
    names, _, events = hunt(rage(ScriptInput().move((1.6, -0.9))).leave())
    assert "consuming" not in names[-60:] and "swallow" not in events
