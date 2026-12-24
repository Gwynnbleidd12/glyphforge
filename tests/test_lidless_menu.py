"""Title, pause, settings, and the way through all levels."""

import json
import math

import numpy as np
import pytest
from test_lidless import SCENE, parts, run, start

from glyphforge.core.grid import Grid
from glyphforge.fields import angle_between
from glyphforge.glyphs.atlas import DEFAULT_CHARSET
from glyphforge.input.replay import ReplayInput
from glyphforge.input.state import InputState, NullInput
from glyphforge.record.recording import Recorder, Recording
from glyphforge.runtime.simulation import Simulation
from glyphforge.scene import load_scene_class
from glyphforge.world import path

GRID = Grid.create(52, 160, (10, 17))


class Hand:
    """Input that a test sets for the next tick only."""

    def __init__(self):
        self.next = InputState()

    def take(self, tick):
        state, self.next = self.next, InputState()
        return state


@pytest.fixture
def game():
    """The game as it starts for the first time."""
    return Simulation(load_scene_class(SCENE)(), GRID, Hand())


def press(sim, *keys):
    for key in keys:
        sim.source.next = InputState(keys_pressed=frozenset({key}), keys_down=frozenset({key}))
        sim.tick()


def place(sim, name):
    """Where the line ``name`` stands, in scene units."""
    menu = sim.scene.menu
    names = menu.lines(sim.scene.reached)
    row = menu.rows(len(names), GRID)[names.index(name)]
    return 0.0, (row + 0.5) / GRID.rows * 2.0 - 1.0


def test_it_starts_with_the_title_and_leaves_the_mouse_alone(game):
    scene = game.scene
    assert scene.menu.screen == "title" and scene.cursor == "system"
    run(game, 1.0)
    assert scene.clock == 0.0 and not scene.done
    press(game, "enter")
    assert (scene.menu.screen, scene.cursor, scene.number) == ("play", "captured", 0)


def test_quit_closes_the_window(game):
    press(game, "up", "enter")
    assert game.scene.done


def test_pause_stops_everything_and_goes_on_exactly_there(game):
    scene = game.scene
    press(game, "enter")
    run(game, 3.0)
    before = scene.save_state()
    press(game, "escape")
    assert scene.menu.screen == "pause" and scene.cursor == "system"
    run(game, 5.0)
    paused = scene.save_state()
    assert {k: v for k, v in paused.items() if k != "stare"} | {"screen": "play"} == {
        k: v for k, v in before.items() if k != "stare"
    }
    press(game, "escape")
    assert scene.menu.screen == "play" and scene.cursor == "captured"


def test_a_picture_does_not_shake_while_paused_with_a_door_half_open(game):
    scene = game.scene
    scene.enter_level(2)
    scene.doors.raised[0] = 0.5
    press(game, "escape")
    game.tick()
    assert scene.doors.at(0.0) == scene.doors.at(1.0)


def test_restart_and_main_menu(game):
    scene = game.scene
    press(game, "enter")
    run(game, 4.0)
    press(game, "escape", "down", "enter")
    assert scene.menu.screen == "play" and scene.clock == 0.0
    press(game, "escape", "up", "enter")
    assert scene.menu.screen == "title"


def test_the_mouse_chooses_and_clicks(game):
    scene = game.scene
    x, y = place(game, "settings")
    run(game, 0.5)
    game.source.next = InputState(cursor=(0.0, -0.9))
    game.tick()
    game.source.next = InputState(cursor=(x, y))
    game.tick()
    assert scene.menu.lines(0)[scene.menu.chosen] == "settings"
    game.source.next = InputState(cursor=(x, y), pressed=(("left", x, y),))
    game.tick()
    assert scene.menu.screen == "settings"
    game.source.next = InputState(cursor=(0.0, -0.9), pressed=(("left", 0.0, -0.9),))
    game.tick()
    assert scene.menu.screen == "settings"  # beside the lines nothing happens


def test_a_mouse_that_was_just_let_go_chooses_nothing(game):
    press(game, "enter", "escape")
    x, y = place(game, "settings")
    for _ in range(5):
        game.source.next = InputState(cursor=(x, y))
        game.tick()
    assert game.scene.menu.chosen == 0


def test_settings_change_the_game_and_survive(game):
    scene = game.scene
    press(game, "down", "enter")
    press(game, "right", "down", "left", "down", "enter", "down", "enter", "down", "enter")
    s = scene.settings
    assert (s.speed, s.fov, s.sway, s.calm, s.language) == (1.2, -5, False, True, "en")
    press(game, "escape")
    assert scene.menu.screen == "title"
    assert scene.menu.lines(0)[scene.menu.chosen] == "settings"
    again = Simulation(
        type(scene)(), GRID, NullInput(), state=json.loads(json.dumps(scene.save_state()))
    )
    assert again.scene.settings == s

    press(game, "up", "enter")
    angle = scene.player.angle
    game.source.next = InputState(look=(100.0, 0.0))
    game.tick()
    turned = scene.player.angle - angle
    assert turned == pytest.approx(100.0 * parts(game).T.SENSITIVITY * 1.2)
    assert scene.fx.chroma.amount == 0.0


@pytest.mark.parametrize(
    "damage",
    [
        {"settings": {"speed": 99, "language": "xx", "other": 1}},
        {"number": 7, "reached": 9},
        {"taken": []},
    ],
)
def test_damaged_memory_starts_something_playable(game, damage):
    state = json.loads(json.dumps(game.scene.save_state())) | damage
    sim = Simulation(type(game.scene)(), GRID, Hand(), state=state)
    assert sim.scene.settings.language == "tr" and sim.scene.reached < len(parts(sim).LEVELS)
    press(sim, "enter")
    assert np.isfinite(sim.render(1.0).luma).all()


def test_all_levels_then_the_title(game):
    scene = game.scene
    press(game, "enter")
    for number in range(len(parts(game).LEVELS)):
        assert scene.number == scene.reached == number
        if scene.eye:
            scene.eye.rest = 99.0
        scene.taken = [True] * len(scene.level.seals)
        scene.player.x, scene.player.y = scene.level.doorstep
        run(game, 0.1)
        assert scene.phase == "escaped"
        tuning = parts(game).T
        run(game, tuning.END_TIME if scene.level.chase else tuning.ESCAPED_TIME)
    assert scene.menu.screen == "title" and scene.reached == 0
    assert scene.total > 0.0


def test_continue_goes_to_the_level_that_was_reached(game):
    scene = game.scene
    scene.enter_level(1)
    press(game, "escape", "up", "enter")
    assert scene.menu.lines(scene.reached)[0] == "continue"
    press(game, "enter")
    assert (scene.menu.screen, scene.number) == ("play", 1)


@pytest.mark.parametrize("language", ["tr", "en"])
def test_every_word_exists_and_can_be_drawn(game, language):
    menu, settings = game.scene.menu, game.scene.settings
    settings.language = language
    charset = set(DEFAULT_CHARSET)
    for screen in ("title", "pause", "settings"):
        menu.open(screen)
        for name in menu.lines(1):
            assert set(menu.text(name, settings, 1)) <= charset


@pytest.mark.parametrize("shape", [(52, 160), (24, 60), (90, 80), (12, 30)])
@pytest.mark.parametrize("screen", ["title", "pause", "settings"])
def test_menus_draw_on_any_grid_and_change_nothing(shape, screen):
    sim = Simulation(load_scene_class(SCENE)(), Grid.create(*shape, (10, 17)), NullInput())
    sim.scene.enter_level(1)
    sim.scene.show(screen)
    sim.tick()
    before = json.dumps(sim.scene.save_state())
    out = sim.render(0.5)
    assert out.luma.shape == shape and out.luma.dtype == out.color.dtype == np.float32
    assert np.isfinite(out.luma).all() and (out.glyph_override >= 0).any()
    assert json.dumps(sim.scene.save_state()) == before


def test_a_recording_with_menus_gives_the_same(tmp_path):
    class Script:
        def take(self, tick):
            keys = {30: "enter", 200: "escape", 230: "down", 240: "enter", 400: "escape"}
            keys |= {420: "escape"}
            pressed = frozenset({keys[tick]} if tick in keys else ())
            return InputState(keys_pressed=pressed, keys_down=pressed or frozenset("w"))

    scene_class = load_scene_class(SCENE)
    state = json.loads(json.dumps(Simulation(scene_class(), GRID, NullInput()).scene.save_state()))
    recording = Recording.begin(
        SCENE, seed=7, size=(1600, 884), cell=(10, 17), grid=GRID.shape, state=state
    )
    recorder = Recorder(Script(), recording, tmp_path / "menu.gfrec")
    sim = Simulation(scene_class(), GRID, recorder, state=state)
    run(sim, 10.0)
    recorder.close()
    loaded = Recording.load(tmp_path / "menu.gfrec")
    again = Simulation(scene_class(), GRID, ReplayInput(loaded), state=loaded.state)
    for _ in range(loaded.ticks):
        again.tick()
    assert again.scene.save_state() == sim.scene.save_state()


# -- what the first two levels teach ------------------------------------------------------


def walk(sim, places, lit=False, run_to=()):
    """Go from place to place; True if the player got out."""
    scene, tuning = sim.scene, parts(sim).T
    scene.player.lit = lit
    places = [*places, scene.level.doorstep, scene.level.exit]
    for goal in places:
        for _ in range(40 * 60):
            player = scene.player
            here = (player.x, player.y)
            if scene.phase != "play":
                return scene.phase == "escaped"
            if math.dist(here, goal) < 0.25:
                break
            way = path(scene.level.map, here, goal)
            aim = way[1] if len(way) > 1 else goal
            turn = angle_between(math.atan2(aim[1] - here[1], aim[0] - here[0]), player.angle)
            keys = {"w"} if abs(turn) < 0.6 else set()
            if keys and goal in run_to:
                keys.add("left_shift")
            look = max(-90.0, min(90.0, 0.35 * float(turn) / tuning.SENSITIVITY))
            sim.source.next = InputState(look=(look, 0.0), keys_down=frozenset(keys))
            sim.tick()
    return False


def tries(number, *args, **more):
    """How many of six walks that start at different moments succeed."""
    won = 0
    for wait in (0, 3, 6, 9, 13, 17):
        sim, _ = start(Hand(), small=False, number=number)
        sim.scene.player.lit = more.get("lit", False)
        run(sim, wait)
        won += walk(sim, *args, **more)
    return won


def test_level_one_is_about_light():
    seal = [(10.5, 2.5)]
    assert tries(0, seal, lit=False) >= 4 > 2 > tries(0, seal, lit=True)


def test_level_two_is_about_noise():
    corner, west, north, east = (1.5, 7.5), (1.5, 4.5), (1.5, 1.5), (17.5, 4.5)
    seal = (9.5, 4.5)
    assert tries(1, [corner, west, north, east, seal, east], run_to=[west]) == 6
    assert tries(1, [east, seal]) <= 2
