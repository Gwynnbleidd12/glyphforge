"""Level VII: both. The Eye punishes light, the Still One punishes darkness."""

import math

import numpy as np
from test_lidless import run, start
from test_lidless_menu import Hand
from test_lidless_six import follow

from glyphforge.world import sees, steps_to

SEAL = ("go", 29.5, 6.5)
SIDE_ROOM = ("go", 10.5, 10.5)
# Out of a room when the Eye has just gone past.
TIMED = [SIDE_ROOM, ("eye", 25.5, 10.5), SEAL, ("eye", 25.5, 10.5)]


def by_ear(scene):
    """Light only while the Still One is close: a long look beside it, short ones before."""
    far = math.dist((scene.player.x, scene.player.y), (scene.still.x, scene.still.y))
    return scene.still.alarm > 0 or far < 3.0 or (far < 4.5 and scene.clock % 0.8 < 0.25)


def level_seven():
    sim, events = start(Hand(), small=False, number=6)
    sim.scene.player.lit = False
    return sim, events


def wins(plan):
    """How many of four tries that start at different moments succeed without being caught."""
    won = 0
    for wait in (0, 4, 9, 14):
        sim, _ = level_seven()
        run(sim, wait)
        follow(sim, plan)
        won += sim.scene.phase == "escaped" and sim.scene.catches == 0
    return won


def test_darkness_alone_fails():
    assert wins([("lit", False), *TIMED]) == 0


def test_light_alone_fails():
    assert wins([("lit", True), *TIMED]) == 0


def test_light_at_the_right_moments_wins():
    assert wins([("lit", by_ear), *TIMED]) == 4


def test_a_flash_does_not_wake_the_eye_but_a_long_light_does():
    states = []
    for seconds in (0.25, 3.0):
        sim, _ = level_seven()
        scene = sim.scene
        scene.player.x, scene.player.y = 25.5, 10.5  # the lamp does not reach here
        scene.eye.x, scene.eye.y, scene.eye.gaze = 19.5, 10.5, 0.0
        scene.keep_last()
        scene.player.lit = True
        seen = set()
        for tick in range(180):
            scene.player.lit = tick < seconds * 60
            sim.tick()
            seen.add(scene.eye.state)
        states.append("hunt" in seen)
    assert states == [False, True]


def test_wherever_the_still_one_stands_no_room_is_shut():
    sim, _ = level_seven()
    level, doors = sim.scene.level, sim.scene.doors
    rooms = [(10.5, 10.5), *level.seals, level.doorstep]
    never = {level.map.tile(*p) for p in (*rooms, level.player, *level.doors)}
    for row, col in np.argwhere(~level.map.solid):
        if (row, col) in never:
            continue
        doors.block = (col + 0.5, row + 0.5)
        steps = steps_to(doors.ways, level.player)
        for place in rooms:
            assert steps[level.map.tile(*place)] >= 0, (row, col)


def test_the_rooms_keep_the_still_one_out():
    for x, y in ((3.5, 6.5), (10.5, 10.5), (29.5, 5.5)):
        sim, _ = level_seven()
        scene = sim.scene
        scene.player.x, scene.player.y = x, y
        scene.eye.x, scene.eye.y = 25.5, 10.5
        scene.keep_last()
        for _ in range(25 * 60):
            sim.tick()
            assert scene.catches == 0
            assert math.dist((scene.still.x, scene.still.y), (x, y)) > 1.5


def test_the_start_is_out_of_sight():
    sim, _ = level_seven()
    level = sim.scene.level
    for place in (level.eye, *level.waypoints):
        assert not sees(level.map, place, level.player)
    assert not sees(sim.scene.doors.sight, level.still, level.player)


def test_the_same_input_gives_the_same_level():
    sim, events = level_seven()
    used = follow(sim, [("lit", by_ear), *TIMED])
    assert sim.scene.phase == "escaped"
    again, others = level_seven()
    for state in used:
        again.source.next = state
        again.tick()
    assert again.scene.save_state() == sim.scene.save_state() and others == events
