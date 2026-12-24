"""Level VI: the Still One. Light holds it on the way in; on the way out the Eye is awake."""

import math

import numpy as np
import pytest
from test_lidless import parts, run, start
from test_lidless_menu import Hand

from glyphforge.fields import angle_between
from glyphforge.input.state import InputState
from glyphforge.world import path, sees, steps_to

SEAL = ("go", 24.5, 3.5)
LIT, DARK = ("lit", True), ("lit", False)
SIDE_ROOM = [("go", 15.5, 9.5), DARK, ("go", 11.5, 9.5), ("wait", 6.0)]
HOME = [("go", 10.5, 5.5), ("go", 5.5, 6.5)]


def level_six():
    sim, events = start(Hand(), small=False, number=5)
    sim.scene.player.lit = False
    return sim, events


def follow(sim, plan):
    """Do the steps of a plan, then walk out. Returns the input of every tick.

    ``lit`` takes True, False or a function of the scene; ``eye`` waits until the Eye is there.
    """
    scene, tuning, used, lit = sim.scene, parts(sim).T, [], False
    ways_out = [("go", *scene.level.doorstep), ("go", *scene.level.exit)]
    for kind, *more in [*plan, *ways_out]:
        if kind == "lit":
            lit = more[0]
            continue
        for tick in range(40 * 60):
            player = scene.player
            here = (player.x, player.y)
            if scene.phase != "play" or scene.catches:
                return used
            look, keys = 0.0, set()
            if kind == "wait":
                if tick >= more[0] * 60:
                    break
            elif kind == "eye":
                if math.dist((scene.eye.x, scene.eye.y), more) < 1.2:
                    break
            else:
                if math.dist(here, more) < 0.3:
                    break
                way = path(scene.doors.ways, here, tuple(more))
                aim = way[1] if len(way) > 1 else more
                wanted = math.atan2(aim[1] - here[1], aim[0] - here[0])
                turn = float(angle_between(wanted, player.angle))
                look = max(-90.0, min(90.0, 0.35 * turn / tuning.SENSITIVITY))
                keys = {"w"} if abs(turn) < 0.6 else set()
            press = frozenset({"f"} if player.lit != (lit(scene) if callable(lit) else lit) else ())
            state = InputState(look=(look, 0.0), keys_down=press | keys, keys_pressed=press)
            used.append(state)
            sim.source.next = state
            sim.tick()
    return used


def wins(plan):
    """How many of five tries that start at different moments succeed without being caught."""
    won = 0
    for wait in (0, 3, 6, 10, 15):
        sim, _ = level_six()
        run(sim, wait)
        follow(sim, plan)
        won += sim.scene.phase == "escaped" and sim.scene.catches == 0
    return won


def test_darkness_is_not_safe_here():
    assert wins([DARK, SEAL]) == 0


def test_light_alone_does_not_bring_you_home():
    assert wins([LIT, SEAL]) <= 1


def test_light_the_side_room_and_then_the_dark_do():
    assert wins([LIT, SEAL, *SIDE_ROOM, *HOME]) >= 4


def test_the_eye_sleeps_until_the_seal_is_taken():
    sim, events = level_six()
    scene = sim.scene
    assert scene.eye is None
    assert set(scene.voice_levels()) == {"room"}
    follow(sim, [LIT, SEAL])
    taken = next(t for t, n, _ in events if n == "seal")
    woken = next(t for t, n, _ in events if n == "eye")
    assert woken == taken and scene.eye is not None


def test_a_woken_eye_does_not_slide_in_from_nowhere():
    sim, _ = level_six()
    scene = sim.scene
    scene.player.x, scene.player.y = scene.level.seals[0]
    sim.tick()
    assert scene.last[4:] == (scene.eye.x, scene.eye.y)
    assert np.isfinite(sim.render(0.5).luma).all()


def test_beside_the_first_lamp_nothing_reaches_you():
    sim, events = level_six()
    scene = sim.scene
    run(sim, 60.0)
    names = [n for _, n, _ in events]
    assert "scrape" in names and "rattle" not in names and scene.catches == 0
    # But it came close enough to be met.
    steps = steps_to(scene.level.map, scene.level.player)
    assert steps[scene.level.map.tile(scene.still.x, scene.still.y)] < 12


def test_doors_keep_it_out():
    sim, _ = level_six()
    scene = sim.scene
    scene.player.x, scene.player.y = 13.5, 9.5
    scene.keep_last()
    for _ in range(40 * 60):
        sim.tick()
        row, _ = scene.level.map.tile(scene.still.x, scene.still.y)
        assert row < 7
    assert scene.catches == 0


def test_wherever_it_stands_there_is_a_way_around():
    sim, _ = level_six()
    level, doors = sim.scene.level, sim.scene.doors
    never = {level.map.tile(*p) for p in (level.player, level.doorstep, *level.seals, *level.doors)}
    for row, col in np.argwhere(~level.map.solid):
        if (row, col) in never:
            continue
        doors.block = (col + 0.5, row + 0.5)
        steps = steps_to(doors.ways, level.player)
        for place in (*level.seals, level.doorstep):
            assert steps[level.map.tile(*place)] >= 0, (row, col)


def test_the_two_never_stand_in_each_other_and_the_eye_goes_on():
    sim, _ = level_six()
    scene, level = sim.scene, sim.scene.level
    scene.taken[0] = True
    scene.wake_eye()
    scene.player.x, scene.player.y = 13.5, 10.5  # behind the doors, in the dark
    scene.keep_last()
    visited = set()
    for _ in range(90 * 60):
        sim.tick()
        eye = scene.eye
        assert not scene.doors.bodies.blocked(*level.map.tile(eye.x, eye.y))
        near = [i for i, p in enumerate(level.waypoints) if math.dist(p, (eye.x, eye.y)) < 0.4]
        visited |= set(near)
        assert scene.phase == "play"
    assert len(visited) >= 2


def test_the_start_is_out_of_sight():
    sim, _ = level_six()
    level = sim.scene.level
    for place in (level.eye, level.still, *level.waypoints):
        assert not sees(level.map, place, level.player)


def test_the_same_input_gives_the_same_level():
    plan = [LIT, SEAL, *SIDE_ROOM, *HOME]
    sim, events = level_six()
    used = follow(sim, plan)
    assert sim.scene.phase == "escaped"
    again, others = level_six()
    for state in used:
        again.source.next = state
        again.tick()
    assert again.scene.save_state() == sim.scene.save_state() and others == events


@pytest.mark.parametrize("awake", [False, True])
def test_it_survives_saving_before_and_after_the_eye_wakes(awake):
    sim, _ = level_six()
    if awake:
        sim.scene.player.x, sim.scene.player.y = sim.scene.level.seals[0]
    run(sim, 1.0)
    state = sim.scene.save_state()
    other, _ = start(Hand(), state=state, small=False)
    assert other.scene.number == 5 and (other.scene.eye is not None) is awake
    assert other.scene.save_state() == state
