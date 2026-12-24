"""Level V: stones. The Eye goes to where one lands, and one can put out a distant lamp."""

import math

import numpy as np
import pytest
from test_lidless import parts, run, start
from test_lidless_menu import Hand

from glyphforge.core.grid import Grid
from glyphforge.fields import angle_between
from glyphforge.input.state import InputState
from glyphforge.world import path, sees, steps_to

PICK, WEST, SEAL = [("go", 4.5, 15.5), ("go", 5.5, 14.5)], ("go", 7.5, 7.5), ("go", 12.5, 2.5)
EAST_ARM, AT_THE_LAMP = ("throw", 0.0), ("throw", math.radians(-6.8))
SOUTH_ARM = ("throw", math.pi / 2.0)
LURE = [*PICK, WEST, EAST_ARM, ("wait", 3.0), SEAL, ("wait", 9.0), SOUTH_ARM, ("wait", 3.0)]


def level_five():
    sim, events = start(Hand(), small=False, number=4)
    sim.scene.player.lit = False
    return sim, events


def follow(sim, plan):
    """Do the steps of a plan, then walk out. Returns the input of every tick."""
    scene, tuning, used = sim.scene, parts(sim).T, []
    ways_out = [("go", *scene.level.doorstep), ("go", *scene.level.exit)]
    for kind, *more in [*plan, *ways_out]:
        for tick in range(40 * 60):
            player = scene.player
            here = (player.x, player.y)
            if scene.phase != "play" or scene.catches:
                return used
            state, last = InputState(), False
            if kind == "wait":
                last = tick >= more[0] * 60
            else:
                wanted = more[0]
                if kind == "go":
                    if math.dist(here, more) < 0.2:
                        break
                    way = path(scene.level.map, here, tuple(more))
                    aim = way[1] if len(way) > 1 else more
                    wanted = math.atan2(aim[1] - here[1], aim[0] - here[0])
                turn = float(angle_between(wanted, player.angle))
                last = kind == "throw" and abs(turn) < 0.004
                walks = kind == "go" and abs(turn) < 0.6
                state = InputState(
                    look=(max(-90.0, min(90.0, 0.35 * turn / tuning.SENSITIVITY)), 0.0),
                    keys_down=frozenset({"w"} if walks else ()),
                    pressed=(("right", 0.0, 0.0),) if last else (),
                )
            used.append(state)
            sim.source.next = state
            sim.tick()
            if last:
                break
    return used


def wins(plan):
    """How many of six tries that start at different moments succeed without being caught."""
    won = 0
    for wait in (0, 2, 4, 6, 9, 13):
        sim, _ = level_five()
        run(sim, wait)
        follow(sim, plan)
        won += sim.scene.phase == "escaped" and sim.scene.catches == 0
    return won


def put(sim, player, angle=0.0, stones=3, eye=None):
    """The player somewhere with stones in the pocket; the Eye far away unless told."""
    scene = sim.scene
    scene.player.x, scene.player.y = player
    scene.player.angle, scene.pocket = angle, stones
    del scene.stones[: stones + len(scene.stones) - 3]
    scene.eye.x, scene.eye.y = eye or (12.5, 11.5)
    scene.eye.rest = 0.0 if eye else 99.0
    scene.keep_last()


def throw(sim, angle=None):
    if angle is not None:
        sim.scene.player.angle = angle
    sim.source.next = InputState(pressed=(("right", 0.0, 0.0),))
    sim.tick()


def test_nobody_gets_past_the_eye_without_a_stone():
    assert wins([WEST, SEAL]) <= 2


def test_a_stone_opens_the_way():
    assert wins(LURE) >= 5


def test_the_eye_goes_to_where_a_stone_lands():
    sim, events = level_five()
    put(sim, (7.5, 7.5), eye=(12.5, 7.5))
    throw(sim)
    run(sim, 1.5)
    stone = sim.scene.stones[-1]
    assert stone.x > 16.0 and sim.scene.eye.state in ("suspicious", "search")
    eye, fell = sim.scene.eye, tuple(sim.scene.eye.known)
    assert math.dist(fell, (stone.x, stone.y)) < 2.5
    assert run(sim, 8.0, lambda: math.dist((eye.x, eye.y), fell) < 0.5)
    assert "clack" in [n for _, n, _ in events]


def test_a_stone_puts_out_a_distant_lamp():
    sim, events = level_five()
    put(sim, (7.5, 7.5))
    throw(sim, AT_THE_LAMP[1])
    assert run(sim, 1.5, lambda: sim.scene.burning == [False]) is not None
    assert "douse" in [n for _, n, _ in events]
    sim, _ = level_five()
    put(sim, (7.5, 7.5))
    throw(sim, 0.0)
    run(sim, 3.0)
    assert sim.scene.burning == [True]


def test_you_carry_three_and_pick_them_up_only_where_they_lie():
    sim, _ = level_five()
    scene = sim.scene
    assert scene.pocket == 0
    throw(sim)
    assert len(scene.stones) == 3 and not any(s.flies for s in scene.stones)
    for place in list(scene.level.stones):
        scene.player.x, scene.player.y = place
        run(sim, 0.1)
    assert (scene.pocket, len(scene.stones)) == (3, 0)
    throw(sim, math.pi)
    run(sim, 3.0)
    assert (scene.pocket, len(scene.stones)) == (2, 1)
    scene.player.x, scene.player.y = scene.stones[0].x, scene.stones[0].y
    run(sim, 0.1)
    assert (scene.pocket, len(scene.stones)) == (3, 0)


def test_stones_never_get_into_walls_and_always_come_to_rest():
    sim, _ = level_five()
    level = sim.scene.level
    for i, angle in enumerate(np.linspace(0.0, 2.0 * math.pi, 40, endpoint=False)):
        put(sim, [(7.5, 7.5), (12.5, 2.5), (1.4, 9.5), (15.6, 8.6)][i % 4], float(angle))
        throw(sim)
        stone = sim.scene.stones[-1]
        for _ in range(5 * 60):
            stone.step(1 / 60, sim.scene.doors.bodies)
            assert not sim.scene.doors.bodies.blocked(*level.map.tile(stone.x, stone.y))
            assert 0.0 <= stone.z < 1.0
        assert not stone.flies and stone.landed


def test_a_shut_door_stops_a_stone():
    sim, _ = level_five()
    door = sim.scene.level.doors[0]
    put(sim, (door[0], door[1] - 3.0), math.pi / 2.0)
    throw(sim)
    stone = sim.scene.stones[-1]
    assert run(sim, 2.0, lambda: stone.landed) is not None
    assert stone.y < door[1] - 0.5


def test_the_first_room_is_for_trying():
    sim, _ = level_five()
    level, scene = sim.scene.level, sim.scene
    steps = steps_to(level.map, level.player)
    for place in (*level.seals, *level.stones, *level.lamps, level.doorstep):
        assert steps[level.map.tile(*place)] >= 0
    for angle in np.linspace(0.0, 2.0 * math.pi, 12, endpoint=False):
        put(sim, (4.5, 14.5), float(angle), eye=(scene.eye.x, scene.eye.y))
        throw(sim)
        run(sim, 2.5)
        assert scene.eye.state == "patrol"
        assert not sees(scene.doors.sight, (scene.eye.x, scene.eye.y), level.player)


def test_the_same_input_gives_the_same_level():
    sim, events = level_five()
    used = follow(sim, LURE)
    assert sim.scene.phase == "escaped"
    again, others = level_five()
    for state in used:
        again.source.next = state
        again.tick()
    assert again.scene.save_state() == sim.scene.save_state() and others == events


def test_a_flying_stone_survives_saving():
    sim, _ = level_five()
    put(sim, (7.5, 7.5))
    throw(sim)
    run(sim, 0.3)
    other, _ = start(Hand(), state=sim.scene.save_state(), small=False)
    assert other.scene.pocket == 2 and other.scene.stones[-1].flies
    for s in (sim, other):
        run(s, 3.0)
    assert other.scene.save_state()["stones"] == sim.scene.save_state()["stones"]


@pytest.mark.parametrize("shape", [(52, 160), (24, 60), (90, 80)])
def test_stones_are_seen_only_in_the_light(shape):
    sim, _ = start(Hand(), grid=Grid.create(*shape, (10, 17)), small=False, number=4)
    scene = sim.scene
    pictures = []
    for lit in (True, False):
        for there in (True, False):
            scene.begin()
            put(sim, (2.5, 14.5), stones=0 if there else 3)
            scene.player.lit = lit
            if there:
                scene.stones[0].x, scene.stones[0].y = 4.0, 14.5
            out = sim.render(1.0)
            assert out.luma.dtype == out.color.dtype == np.float32 and np.isfinite(out.luma).all()
            pictures.append(out.luma.copy())
    assert not np.array_equal(pictures[0], pictures[1])
    assert np.array_equal(pictures[2], pictures[3])
