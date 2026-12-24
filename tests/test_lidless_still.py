"""The Still One in its test room: it is a wall to the eye, and it only moves unseen."""

import math
import sys
from dataclasses import asdict
from pathlib import Path

import numpy as np
import pytest

from glyphforge.core.grid import Grid
from glyphforge.fields import angle_between
from glyphforge.input.state import InputState, NullInput
from glyphforge.runtime.simulation import Simulation
from glyphforge.scene import load_scene_class
from glyphforge.world import MapError, path

GAME = Path(__file__).resolve().parents[1] / "games" / "lidless"
GRID = Grid.create(26, 80, (10, 17))


class Bot:
    """Walks to the gate and looks where it goes. ``lantern(seconds)`` says if it is on."""

    def __init__(self, lantern, wait=0.0):
        self.lantern, self.wait, self.scene = lantern, wait, None

    def take(self, tick):
        scene, player = self.scene, self.scene.player
        press = frozenset({"f"} if player.lit != self.lantern(tick / 60.0) else ())
        if tick < self.wait * 60 or scene.phase != "play":
            return InputState(keys_down=press, keys_pressed=press)
        here = (player.x, player.y)
        way = path(scene.doors.bodies, here, scene.level.doorstep)
        goal = way[1] if len(way) > 1 else scene.level.exit
        turn = math.atan2(goal[1] - here[1], goal[0] - here[0])
        turn = float(angle_between(turn, player.angle))
        speed = sys.modules[type(scene).__mro__[1].__module__].T.SENSITIVITY
        look = max(-90.0, min(90.0, 0.35 * turn / speed))
        walk = frozenset({"w"} if abs(turn) < 0.6 else ())
        return InputState(look=(look, 0.0), keys_down=press | walk, keys_pressed=press)


def room(source=None, state=None):
    scene = load_scene_class(GAME / "still_room.py")()
    if isinstance(source, Bot):
        source.scene = scene
    sim = Simulation(scene, GRID, source or NullInput(), state=state)
    scene.intro = 0.0
    events = []
    sim.follow(lambda name, data: events.append((sim.tick_count, name)))
    return sim, events


def tuning(sim):
    return sys.modules[type(sim.scene).__mro__[1].__module__].T


def meet(sim, player, still, angle=0.0, lit=True):
    scene = sim.scene
    scene.player.x, scene.player.y = player
    scene.player.angle, scene.player.lit = angle, lit
    scene.still.x, scene.still.y = scene.doors.block = still
    scene.keep_last()


def run(sim, seconds):
    for _ in range(round(seconds * 60)):
        sim.tick()
        if sim.scene.phase != "play":
            break


def names(events):
    return [name for _, name in events]


def test_it_looks_exactly_like_a_wall():
    sim, _ = room()
    scene = sim.scene
    spots = [((18.5, 10.0), 3.0, (15.5, 8.5)), ((3.5, 8.8), 0.3, (5.5, 9.5))]
    spots.append(((16.8, 3.2), -0.1, (20.5, 3.5)))
    text = (GAME / "room_still.txt").read_text(encoding="utf-8")
    head, _, rows = text.partition("\n\n")
    for player, angle, still in spots:
        meet(sim, player, still, angle)
        shown = sim.render(1.0)
        shown = shown.luma.copy(), shown.color.copy()
        lines = [list(line) for line in rows.replace("W", ".").strip("\n").splitlines()]
        lines[int(still[1])][int(still[0])] = "#"
        level = type(scene.level)(head + "\n\n" + "\n".join(map("".join, lines)))
        walled = load_scene_class(GAME / "still_room.py")
        walled.levels = (level,)
        other = Simulation(walled(), GRID, NullInput())
        other.scene.intro = 0.0
        other.scene.player.x, other.scene.player.y = player
        other.scene.player.angle = angle
        other.scene.keep_last()
        real = other.render(1.0)
        assert np.array_equal(shown[0], real.luma)
        assert np.array_equal(shown[1], real.color)
        scene.doors.block = None  # and it is really on the picture
        assert not np.array_equal(shown[0], sim.render(1.0).luma)


@pytest.mark.parametrize("wait", [0.0, 3.0])
def test_nobody_sees_it_move(wait):
    bot = Bot(lambda t: t % 2.0 < 1.4, wait)
    sim, events = room(bot)
    scene = sim.scene
    for _ in range(40 * 60):
        old = scene.doors.block
        sim.tick()
        new = scene.doors.block
        if scene.phase != "play":
            break
        if new != old:
            for alpha in (0.0, 0.5, 1.0):
                after = sim.render(alpha).luma.copy()
                scene.doors.block = old
                before = sim.render(alpha).luma.copy()
                scene.doors.block = new
                assert np.array_equal(before, after)
    assert names(events).count("scrape") > 5


def test_light_holds_it_and_darkness_lets_it_go():
    sim, events = room()
    meet(sim, (14.5, 13.5), (19.5, 13.5))
    run(sim, 4.0)
    assert "scrape" not in names(events)
    assert sim.scene.still.lit
    sim.scene.player.lit = False
    run(sim, tuning(sim).STILL_STEP + 0.1)
    assert names(events).count("scrape") == 1
    assert (sim.scene.still.x, sim.scene.still.y) == (18.5, 13.5)


def test_it_comes_from_behind_even_with_the_lantern_on():
    sim, events = room()
    meet(sim, (14.5, 13.5), (19.5, 13.5), angle=math.pi)
    run(sim, 2.5)
    assert "scrape" in names(events)


def test_it_warns_before_it_takes_you_and_light_stops_it():
    sim, events = room()
    meet(sim, (18.5, 13.7), (18.5, 15.5), angle=-math.pi / 2, lit=False)
    run(sim, 0.6 * tuning(sim).STILL_WARNING)
    assert names(events).count("rattle") == 1
    sim.scene.player.angle, sim.scene.player.lit = math.pi / 2, True
    run(sim, 2.0)
    assert sim.scene.phase == "play" and sim.scene.still.alarm == 0.0
    sim.scene.player.lit = False
    run(sim, 3.0)
    assert sim.scene.phase == "caught"
    warned, taken = (max(t for t, n in events if n == name) for name in ("rattle", "caught"))
    assert (taken - warned) / 60.0 == pytest.approx(tuning(sim).STILL_WARNING, abs=0.05)


def test_it_is_slower_than_walking():
    sim, _ = room()
    assert 1.0 / tuning(sim).STILL_STEP < 0.7 * tuning(sim).WALK


def test_the_room_can_be_left_with_light_but_not_in_the_dark():
    sim, events = room(Bot(lambda t: True))
    run(sim, 60.0)
    assert sim.scene.phase == "escaped" and "caught" not in names(events)
    sim, _ = room(Bot(lambda t: False))
    run(sim, 60.0)
    assert sim.scene.phase == "caught"


def test_the_same_input_gives_the_same_room():
    ends = []
    for _ in range(2):
        sim, events = room(Bot(lambda t: t % 1.1 < 0.3))
        run(sim, 20.0)
        ends.append((events, sim.scene.save_state()))
    assert ends[0] == ends[1]


def test_it_survives_saving():
    sim, _ = room(Bot(lambda t: False))
    run(sim, 4.0)
    state = sim.scene.save_state()
    other, _ = room(state=state)
    assert asdict(other.scene.still) == asdict(sim.scene.still)
    assert other.scene.doors.block == sim.scene.doors.block


def test_the_room_is_not_in_the_game():
    game = load_scene_class(GAME / "scene.py")
    module = sys.modules[game.__module__]
    assert game.levels is None and len(module.LEVELS) == 3
    assert all(level.still is None and level.eye for level in module.LEVELS)


def test_the_header_is_checked():
    room()
    level = type(room()[0].scene.level)
    text = (GAME / "room_still.txt").read_text(encoding="utf-8")
    for broken in (
        text.replace("eye: no", "eye: maybe"),
        text.replace("eye: no", "ear: no"),
        text.replace("eye: no\n", ""),
        text.replace("W", "E"),
        text.replace("P", "S").replace("W", "P"),
    ):
        with pytest.raises(MapError):
            level(broken)
