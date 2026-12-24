"""Level VIII: the light of the Eye is the only light, and the last seal starts the chase."""

import math
from dataclasses import replace

import numpy as np
import pytest
from test_lidless import parts, run, start
from test_lidless_menu import Hand

from glyphforge.fields import angle_between
from glyphforge.input.state import InputState
from glyphforge.world import path, sees, steps_to

F = InputState(keys_pressed=frozenset("f"), keys_down=frozenset("f"))
TOP, RIGHT, BOTTOM = range(3)


def level_eight(broken=True):
    sim, events = start(Hand(), small=False, number=7)
    if broken:
        sim.scene.breaks, sim.scene.player.lit = 0.0, False
    return sim, events


def walk(sim, goal, run_=False, avoid=0.0):
    """One tick on the way to ``goal``, around the Eye if ``avoid`` is given. Returns the input."""
    scene, player = sim.scene, sim.scene.player
    here, state = (player.x, player.y), InputState()
    if goal is not None and math.dist(here, goal) > 0.25:
        world, way = scene.level.map, []
        if avoid:
            rows, cols = np.indices(world.solid.shape) + 0.5
            close = np.hypot(cols - scene.eye.x, rows - scene.eye.y) < avoid
            close &= np.hypot(cols - here[0], rows - here[1]) > 0.8
            way = path(replace(world, solid=world.solid | close, cache={}), here, goal)
        way = way or path(world, here, goal)
        aim = way[1] if len(way) > 1 else goal
        turn = float(angle_between(math.atan2(aim[1] - here[1], aim[0] - here[0]), player.angle))
        look = max(-90.0, min(90.0, 0.35 * turn / parts(sim).T.SENSITIVITY))
        keys = {"w", *(["left_shift"] if run_ else [])} if abs(turn) < 0.6 else ()
        state = InputState(look=(look, 0.0), keys_down=frozenset(keys))
    sim.source.next = state
    sim.tick()
    return state


def flee(sim):
    """Run to the gate; around the Eye if there is a way."""
    scene, used = sim.scene, []
    while scene.phase == "play" and scene.clock < 200.0:
        here = (scene.player.x, scene.player.y)
        near = math.dist(here, scene.level.doorstep) < 0.3
        used.append(walk(sim, scene.level.exit if near else scene.level.doorstep, True, 3.0))
    return used


def follow_the_light(sim):
    """Stay three tiles behind the Eye, step aside for a seal, and run after the last one."""
    scene, used = sim.scene, []
    world = scene.level.map
    while scene.phase == "play" and not all(scene.taken) and scene.clock < 200.0:
        here, eye = (scene.player.x, scene.player.y), (scene.eye.x, scene.eye.y)
        steps = steps_to(world, here)
        left = [p for p, taken in zip(scene.level.seals, scene.taken, strict=True) if not taken]
        seal = min(left, key=lambda p: steps[world.tile(*p)])
        started = any(scene.taken) or here[0] > 3.0 or (eye[0] < 14.0 and eye[1] < 9.0)
        if steps[world.tile(*seal)] <= 5 and math.dist(here, eye) > 2.2:
            goal = seal
        else:
            goal = eye if started and steps[world.tile(*eye)] > 3 else None
        used.append(walk(sim, goal))
    return used + flee(sim)


def last_seal(sim, seal):
    """Put the player on a seal while the others are taken."""
    scene = sim.scene
    scene.taken = [i != seal for i in range(3)]
    scene.player.x, scene.player.y = scene.level.seals[seal]
    scene.keep_last()
    sim.tick()


# -- the light ---------------------------------------------------------------------------


def test_the_lantern_breaks_and_stays_broken():
    sim, events = level_eight(broken=False)
    scene = sim.scene
    assert scene.player.lit
    run(sim, parts(sim).T.LANTERN_LASTS + 0.1)
    assert not scene.player.lit and [n for _, n, _ in events].count("douse") == 1
    sim.source.next = F
    sim.tick()
    assert not scene.player.lit
    scene.phase, scene.phase_time = "caught", 0.0
    run(sim, 3.0)
    assert scene.phase == "play" and not scene.player.lit


def test_only_the_eye_lights_the_walls():
    sim, _ = level_eight()
    scene = sim.scene
    scene.player.x, scene.player.y, scene.player.angle = 14.5, 4.5, 0.0
    shown = []
    for x in (18.5, 11.5):  # in front of the player, and behind
        scene.eye.x, scene.eye.y, scene.eye.clock = x, 4.5, 2.0
        scene.keep_last()
        shown.append(float((sim.render(1.0).luma > 0.1).sum()))
    assert shown[0] > 5.0 * max(shown[1], 1.0)


@pytest.mark.parametrize(("gaze", "noticed"), [(math.pi, True), (0.0, False)])
def test_its_light_shows_you_to_it_only_in_front(gaze, noticed):
    sim, _ = level_eight()
    scene, tuning = sim.scene, parts(sim).T
    scene.player.x, scene.player.y = 14.5, 4.5
    scene.eye.x, scene.eye.y, scene.eye.gaze = 18.0, 4.5, gaze
    world = scene.doors.sight
    assert scene.eye.sees(world, scene.player, False, tuning.NOTICE_GLOW) is noticed
    assert not scene.eye.sees(world, scene.player)  # in every other level it would not


def test_it_blinks_until_the_chase():
    sim, _ = level_eight()
    scene, tuning = sim.scene, parts(sim).T
    lids = []
    for _ in range(round(tuning.BLINKS_EVERY * 60)):
        sim.tick()
        lids.append(scene.lids())
    assert min(lids) < 0.2 and np.mean(np.array(lids) == 1.0) > 0.9
    scene.eye.go("chase")
    scene.eye.clock = tuning.BLINK / 2.0
    assert scene.lids() == 1.0


# -- seals -------------------------------------------------------------------------------


@pytest.mark.parametrize("seal", [TOP, RIGHT, BOTTOM])
def test_being_caught_leads_back_to_the_last_seal(seal):
    sim, _ = level_eight()
    scene, place = sim.scene, sim.scene.level.seals[seal]
    scene.player.x, scene.player.y = place
    sim.tick()
    clock = scene.clock
    scene.phase, scene.phase_time = "caught", 0.0
    run(sim, 3.0, lambda: scene.phase == "play")
    assert scene.taken.count(True) == 1 and scene.taken[seal]
    assert (scene.player.x, scene.player.y) == place and scene.clock == clock
    # It starts far enough away, and cannot see this place.
    assert not scene.eye.sees(scene.doors.sight, scene.player, False, parts(sim).T.NOTICE_GLOW)
    state = scene.save_state()
    other, _ = start(Hand(), state=state, small=False)
    assert other.scene.save_state() == state
    scene.enter_level(7)
    assert not any(scene.taken) and scene.saved is None


def test_the_other_levels_start_over():
    sim, _ = start(Hand(), small=False, number=2)
    scene = sim.scene
    scene.player.x, scene.player.y = scene.level.seals[0]
    sim.tick()
    assert scene.taken[0]
    scene.phase, scene.phase_time = "caught", 0.0
    run(sim, 3.0, lambda: scene.phase == "play")
    assert not any(scene.taken) and scene.player.lit


# -- the chase ---------------------------------------------------------------------------


def test_the_last_seal_starts_the_chase():
    sim, events = level_eight()
    scene, tuning = sim.scene, parts(sim).T
    last_seal(sim, BOTTOM)
    assert scene.eye.state == "chase"
    assert any(n == "eye" and d["to"] == "chase" for _, n, d in events)
    place = (scene.eye.x, scene.eye.y)
    run(sim, tuning.CHASE_WAIT - 0.1)
    assert (scene.eye.x, scene.eye.y) == place  # it stares first
    run(sim, 30.0, lambda: scene.phase == "caught")
    assert scene.phase == "caught"  # standing still does not help, and it never loses you
    run(sim, 3.0, lambda: scene.phase == "play")
    assert all(scene.taken) and scene.eye.state == "chase"


@pytest.mark.parametrize("seal", [TOP, RIGHT, BOTTOM])
def test_one_can_run_from_every_seal(seal):
    """Unless the Eye is right outside: its red light in the doorway says so."""
    for wait in (0.0, 14.0, 28.0):
        sim, _ = level_eight()
        run(sim, wait)
        level, eye = sim.scene.level, sim.scene.eye
        steps = steps_to(level.map, level.seals[seal])
        while steps[level.map.tile(eye.x, eye.y)] <= 7:
            sim.tick()
        last_seal(sim, seal)
        flee(sim)
        assert sim.scene.phase == "escaped", wait


@pytest.mark.parametrize("seal", [TOP, RIGHT, BOTTOM])
def test_one_can_run_after_being_caught_in_the_chase(seal):
    sim, _ = level_eight()
    scene = sim.scene
    last_seal(sim, seal)
    scene.phase, scene.phase_time = "caught", 0.0
    run(sim, 3.0, lambda: scene.phase == "play")
    flee(sim)
    assert scene.phase == "escaped"


def test_walking_is_too_slow():
    tuning = parts(level_eight()[0]).T
    assert tuning.WALK < tuning.HUNT_SPEED < tuning.CHASE_SPEED < tuning.RUN


# -- the whole level ---------------------------------------------------------------------


def test_following_the_light_leads_to_the_end():
    sim, events = level_eight(broken=False)
    scene = sim.scene
    used = follow_the_light(sim)
    assert scene.phase == "escaped" and scene.catches == 0
    again, others = level_eight(broken=False)
    for state in used:
        again.source.next = state
        again.tick()
    assert again.scene.save_state() == scene.save_state() and others == events


def test_the_start_is_out_of_reach():
    sim, _ = level_eight()
    level, reach = sim.scene.level, parts(sim).T.NOTICE_GLOW
    for place in (level.eye, *level.waypoints):
        seen = sees(level.map, place, level.player)
        assert not seen or math.dist(place, level.player) > reach
    ring = [(10.5, row + 0.5) for row in range(4, 15)]  # as close as its way comes
    assert min(math.dist(p, level.player) for p in ring) > 1.5 * reach


def test_the_end_is_dark_and_silent_with_one_blink():
    sim, events = level_eight()
    scene, tuning = sim.scene, parts(sim).T
    scene.taken = [True] * 3
    scene.player.x, scene.player.y = scene.level.doorstep
    sim.tick()
    assert scene.phase == "escaped" and "slam" in [n for _, n, _ in events]
    bright, count = [], len(events)
    while scene.menu.screen == "play":
        sim.tick()
        if scene.menu.screen == "play":
            assert scene.voice_levels() == {}
            if scene.phase_time > 0.7:
                bright.append(sim.render(1.0).luma.max() > 0.1)
    assert len(events) == count
    changes = [i for i in range(1, len(bright)) if bright[i] != bright[i - 1]]
    assert len(changes) == 2 and not bright[0] and not bright[-1]
    assert changes[0] / 60.0 > 4.0 and tuning.END_TIME < 9.0
    assert scene.menu.screen == "title" and scene.reached == 0
