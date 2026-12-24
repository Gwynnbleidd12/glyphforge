"""The first level: doors, three seals and the sounds of the game."""

import importlib
import math

import numpy as np
import pytest
from test_lidless import Walker, parts, run, start

from glyphforge.core.grid import Grid
from glyphforge.input.script import ScriptInput
from glyphforge.world import sees, steps_to


def own(sim, name):
    """Another file of the game, as the running scene uses it."""
    return importlib.import_module(f"{type(sim.scene).__module__.rpartition('.')[0]}.{name}")


def beside_a_door(source=None):
    """The player in the first room, two tiles in front of a shut door; the Eye far away."""
    sim, events = start(source, small=False)
    scene = sim.scene
    door = min(sim.scene.level.doors, key=lambda p: math.dist(p, (8.5, 3.5)))
    scene.player.x, scene.player.y, scene.player.angle = door[0] - 2.0, door[1], 0.0
    scene.eye.x, scene.eye.y, scene.eye.rest = 29.5, 14.5, 99.0
    scene.keep_last()
    return sim, events, door, sim.scene.level.doors.index(door)


# -- doors -------------------------------------------------------------------------------


def test_a_door_opens_for_the_player_and_shuts_again():
    sim, events, door, i = beside_a_door(ScriptInput().hold_keys("w", seconds=3.0).wait(4.0))
    raised = sim.scene.doors.raised
    run(sim, 0.2)
    assert raised[i] == 0.0
    assert run(sim, 2.8, lambda: sim.scene.player.x > door[0] + 1.0) is not None
    assert raised[i] == 1.0
    run(sim, 4.0)
    assert raised[i] == 0.0
    assert [n for _, n, _ in events].count("door") == 2


def test_a_shut_door_stops_bodies_eyes_and_light_but_not_the_way():
    sim, _, door, i = beside_a_door()
    level, doors = sim.scene.level, sim.scene.doors
    before, behind = (door[0] - 1.0, door[1]), (door[0] + 1.0, door[1])
    assert not sees(doors.sight, before, behind)
    assert doors.bodies.blocked(*level.map.tile(*door))
    assert steps_to(level.map, before)[level.map.tile(*behind)] == 2
    doors.raised[i] = 0.6  # one can look through before one can walk through
    assert sees(doors.sight, before, behind)
    assert doors.bodies.blocked(*level.map.tile(*door))
    doors.raised[i] = 1.0
    assert not doors.bodies.blocked(*level.map.tile(*door))


def test_nobody_is_ever_inside_a_shut_door():
    sim, _ = start(Walker(careful=False), small=False)
    scene, level = sim.scene, sim.scene.level
    for _ in range(60 * 60):
        sim.tick()
        for who in (scene.player, scene.eye):
            assert not scene.doors.bodies.blocked(*level.map.tile(who.x, who.y))


def test_the_eye_opens_doors_and_you_hear_from_where():
    sim, events, door, _ = beside_a_door()
    scene = sim.scene
    scene.player.angle = math.pi / 2.0  # the door is to the left
    scene.eye.x, scene.eye.y, scene.eye.gaze = door[0] + 1.5, door[1], 0.0
    scene.eye.rest, scene.player.lit = 0.0, False
    scene.eye.waypoint = 0  # behind the door
    scene.keep_last()
    run(sim, 3.0)
    heard = [d for _, n, d in events if n == "door"]
    assert heard and heard[0]["pos"][0] < -0.5 and 0.0 < heard[0]["strength"] <= 1.0


def test_a_moving_door_hides_only_its_upper_part():
    sim, _, _, i = beside_a_door()
    scene = sim.scene
    pictures = []
    for raised in (0.0, 0.5, 1.0):
        scene.doors.raised[i] = raised
        scene.doors.last = list(scene.doors.raised)
        surface = sim.render(1.0)
        assert surface.luma.dtype == surface.color.dtype == np.float32
        assert np.isfinite(surface.luma).all()
        pictures.append(surface.luma.copy())
    shut, half, opened = (p[:, 26:34] for p in pictures)
    assert np.allclose(half[6:9], shut[6:9]) and not np.allclose(half[6:9], opened[6:9])
    assert np.allclose(half[12:], opened[12:]) and not np.allclose(half[11:14], shut[11:14])


# -- three seals -------------------------------------------------------------------------


def test_every_seal_has_another_way_when_the_eye_blocks_one():
    sim, _ = start(small=False)
    level = sim.scene.level
    assert len(level.seals) == 3
    marks = {level.map.tile(*p) for p in (level.player, *level.seals)}
    for row, col in np.argwhere(~level.map.solid):
        if (row, col) in marks:
            continue
        solid = level.map.solid.copy()
        solid[row, col] = True
        steps = steps_to(type(level.map)(solid, level.map.chars, level.map.marks), level.player)
        assert all(steps[level.map.tile(*p)] > 0 for p in level.seals), (row, col)


def test_the_gate_waits_for_all_three():
    sim, events = start(small=False)
    scene, level = sim.scene, sim.scene.level
    scene.eye.rest = 99.0
    for i, place in enumerate(level.seals):
        scene.player.x, scene.player.y = level.doorstep
        run(sim, 0.1)
        assert scene.phase == "play"
        scene.player.x, scene.player.y = place
        run(sim, 0.1)
        assert scene.taken.count(True) == i + 1
    assert [d["left"] for _, n, d in events if n == "seal"] == [2, 1, 0]
    run(sim, 3.0)
    assert min(scene.locks) > 0.9
    scene.player.x, scene.player.y = level.doorstep
    run(sim, 0.1)
    assert scene.phase == "escaped"


def test_the_level_can_be_finished():
    sim, _ = start(Walker(careful=True), small=False)
    assert run(sim, 150, lambda: sim.scene.phase == "escaped") is not None
    assert sim.scene.catches == 0


# -- sounds ------------------------------------------------------------------------------


def test_steps_are_heard_in_the_rhythm_of_the_walk():
    script = ScriptInput().hold_keys("w", seconds=4.0).wait(0.5)
    script.hold_keys("w", "left_shift", seconds=4.0)
    sim, events = start(script, small=False)
    sim.scene.eye.rest = 99.0
    sim.scene.player.y = 19.5  # the free lane of the long hall
    run(sim, 9.0)
    tuning = parts(sim).T
    steps = [(tick, d["strength"]) for tick, n, d in events if n == "step"]
    walked = [s for tick, s in steps if tick < 250]
    ran = [s for tick, s in steps if tick > 270]
    assert set(walked) == {tuning.STEP_LOUD[0]} and set(ran) == {tuning.STEP_LOUD[1]}
    assert len(walked) == pytest.approx(4.0 * tuning.WALK / (tuning.STRIDE / 2.0), abs=1)
    assert len(ran) > 1.4 * len(walked)


def test_the_stare_is_heard_only_while_it_watches():
    sim, _ = start(small=False)
    scene = sim.scene
    assert scene.voice_levels()["stare"].gain == 0.0
    scene.sharp.snap(1.0)
    assert scene.voice_levels()["stare"].gain > 0.3


@pytest.mark.parametrize(
    "name", ["step", "door", "seal", "hum", "stare", "douse", "clack", "scrape", "rattle"]
)
def test_the_sounds_are_clean(name):
    sim, _ = start(small=False)
    sound = getattr(own(sim, "sounds"), name)()
    takes = getattr(sound, "variants", None) or (sound.data,)
    for x in takes:
        assert x.dtype == np.float32 and np.isfinite(x).all()
        assert np.abs(x).max() == pytest.approx(1.0, abs=1e-3)
        if hasattr(sound, "data"):  # a loop: its end leads to its start
            assert abs(x[0] - x[-1]) <= np.abs(np.diff(x)).max()
        else:
            assert abs(x[0]) < 0.01 and abs(x[-1]) < 0.01


@pytest.mark.parametrize("shape", [(52, 160), (90, 80)])
def test_the_count_of_seals_is_written(shape):
    sim, _ = start(grid=Grid.create(*shape, (10, 17)), small=False)
    sim.scene.told = 0.5
    told = sim.render(1.0).glyph_override
    sim.scene.told = 99.0
    plain = sim.render(1.0).glyph_override
    assert told is not None and (plain is None or not np.array_equal(told, plain))
