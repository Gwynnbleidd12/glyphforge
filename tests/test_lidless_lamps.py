"""Level IV: lamps on the walls. Their light shows you to the Eye; E puts them out for good."""

import math

import numpy as np
import pytest
from test_lidless import SCENE, parts, run, start
from test_lidless_menu import Hand

from glyphforge.core.grid import Grid
from glyphforge.fields import angle_between
from glyphforge.input.state import InputState
from glyphforge.runtime.simulation import Simulation
from glyphforge.scene import load_scene_class
from glyphforge.world import path, sees, steps_to

WEST, EAST = ((9.5, 8.5), (9.5, 5.6)), ((17.5, 8.5), (17.5, 5.6))
SEAL = (13.5, 1.5)
DOUSE = (*WEST, WEST[0], *EAST, SEAL, *EAST[::-1])  # both lamps first, then the seal


def level_four(source=None):
    sim, events = start(source or Hand(), small=False, number=3)
    sim.scene.player.lit = False
    return sim, events


def walk(sim, places, douse=(), lit=False):
    """Go from place to place and out, putting out the lamps in ``douse`` on the way."""
    scene, tuning, used = sim.scene, parts(sim).T, []
    scene.player.lit = lit
    for goal in [*places, scene.level.doorstep, scene.level.exit]:
        for _ in range(40 * 60):
            player = scene.player
            here = (player.x, player.y)
            if scene.phase != "play" or math.dist(here, goal) < 0.25:
                break
            way = path(scene.level.map, here, goal)
            aim = way[1] if len(way) > 1 else goal
            turn = angle_between(math.atan2(aim[1] - here[1], aim[0] - here[0]), player.angle)
            press = frozenset({"e"} if scene.lamp_in_reach(here) in douse else ())
            look = max(-90.0, min(90.0, 0.35 * float(turn) / tuning.SENSITIVITY))
            keys = press | frozenset({"w"} if abs(turn) < 0.6 else ())
            used.append(InputState(look=(look, 0.0), keys_down=keys, keys_pressed=press))
            sim.source.next = used[-1]
            sim.tick()
    return used


def wins(places, **more):
    """How many of six walks that start at different moments succeed without being caught."""
    won = 0
    for wait in (0, 6, 12, 18, 24, 30):
        sim, _ = level_four()
        run(sim, wait)
        walk(sim, places, **more)
        won += sim.scene.phase == "escaped"
    return won


def put(sim, player, eye, gaze):
    scene = sim.scene
    scene.player.x, scene.player.y = player
    scene.eye.x, scene.eye.y = eye
    scene.eye.gaze = scene.eye.heading = gaze
    scene.eye.rest = 99.0
    scene.eye.clock = 0.0
    scene.keep_last()


def test_the_seal_needs_the_lamps_out():
    assert wins([*WEST, SEAL, *WEST[::-1]]) <= 2


def test_with_both_lamps_out_the_dark_is_yours_again():
    assert wins(DOUSE, douse=(0, 1)) >= 5


def test_the_lantern_does_not_help_there():
    assert wins(DOUSE, douse=(0, 1), lit=True) <= 3


def test_standing_in_lamplight_is_seen_from_afar_and_in_the_dark_not():
    for burning in (True, False):
        sim, _ = level_four()
        scene = sim.scene
        scene.burning[:] = [burning] * 3
        put(sim, (15.0, 2.5), (5.5, 3.5), 0.0)
        assert scene.lamplit((15.0, 2.5)) is burning
        run(sim, 0.3)
        assert scene.eye.seeing is burning


def test_a_wall_stops_the_light_of_a_lamp():
    sim, _ = level_four()
    scene = sim.scene
    assert not scene.lamplit((13.5, 8.5))
    assert scene.lamplit((13.5, 4.5))


def test_e_puts_out_only_the_lamp_in_reach_and_for_good():
    sim, events = level_four()
    scene = sim.scene
    e = frozenset({"e"})
    put(sim, (13.5, 4.5), (22.5, 1.5), 0.0)  # too far from both
    sim.source.next = InputState(keys_pressed=e, keys_down=e)
    sim.tick()
    assert scene.burning == [True] * 3
    put(sim, (10.5, 4.9), (22.5, 1.5), 0.0)
    sim.source.next = InputState(keys_pressed=e, keys_down=e)
    sim.tick()
    assert scene.burning == [False, True, True]
    assert [n for _, n, _ in events].count("douse") == 1
    run(sim, 1.0)
    assert scene.flames == [0.0, 1.0, 1.0]
    sim.source.next = InputState(keys_pressed=e, keys_down=e)
    sim.tick()
    assert scene.burning == [False, True, True]


@pytest.mark.parametrize(("eye", "hears"), [((13.5, 4.5), True), ((22.5, 1.5), False)])
def test_the_eye_hears_a_lamp_go_out_only_nearby(eye, hears):
    sim, _ = level_four()
    scene = sim.scene
    put(sim, (10.5, 4.9), eye, 0.0)
    e = frozenset({"e"})
    sim.source.next = InputState(keys_pressed=e, keys_down=e)
    sim.tick()
    assert (scene.eye.state == "suspicious") is hears


def test_the_first_room_is_safe_and_everything_can_be_reached():
    sim, _ = level_four()
    level, scene = sim.scene.level, sim.scene
    steps = steps_to(level.map, level.player)
    for place in (*level.seals, *level.lamps, level.doorstep):
        assert steps[level.map.tile(*place)] >= 0
    scene.player.lit = True
    for _ in range(60 * 60):  # nobody comes, even with the lantern on
        sim.tick()
        assert not sees(scene.doors.sight, (scene.eye.x, scene.eye.y), level.player)
        assert scene.eye.state == "patrol"


def test_the_same_keys_give_the_same_level():
    sim, events = level_four()
    used = walk(sim, DOUSE, douse=(0, 1))
    assert sim.scene.phase == "escaped" and sim.scene.catches == 0
    again, others = level_four()
    for state in used:
        again.source.next = state
        again.tick()
    assert again.scene.save_state() == sim.scene.save_state() and others == events


def test_a_dark_lamp_stays_dark_after_saving():
    sim, _ = level_four()
    sim.scene.burning[1], sim.scene.flames[1] = False, 0.0
    other, _ = start(state=sim.scene.save_state(), small=False)
    assert other.scene.number == 3 and other.scene.burning == [True, False, True]


@pytest.mark.parametrize("shape", [(52, 160), (24, 60), (90, 80)])
def test_lamps_draw_on_any_grid(shape):
    sim, _ = start(grid=Grid.create(*shape, (10, 17)), small=False, number=3)
    scene = sim.scene
    scene.player.lit = False
    put(sim, (13.5, 2.0), (2.5, 1.5), math.pi)
    scene.player.angle = math.pi / 2.0
    scene.keep_last()
    burning = sim.render(1.0)
    assert burning.luma.dtype == burning.color.dtype == np.float32
    assert np.isfinite(burning.luma).all() and burning.luma.max() > 0.6
    scene.burning[:], scene.flames[:] = [False] * 3, [0.0] * 3
    assert sim.render(1.0).luma.max() < 0.3


def test_a_level_can_be_tried_alone():
    scene = load_scene_class(SCENE.with_name("try_level.py"))()
    sim = Simulation(scene, Grid.create(20, 60, (10, 17)), Hand())
    sim.tick()
    assert scene.menu.screen == "play" and not scene.remembers
    number = scene.number
    scene.finish_level()
    assert scene.number == number
