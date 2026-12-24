import importlib
import json
import math
import shutil
import sys
from pathlib import Path

import numpy as np
import pytest

from glyphforge.core.grid import Grid
from glyphforge.glyphs import GlyphAtlas
from glyphforge.input.replay import ReplayInput
from glyphforge.input.script import ScriptInput
from glyphforge.input.state import NullInput
from glyphforge.record.recording import Recorder, Recording, scene_hash
from glyphforge.runtime.reload import SceneWatcher, reload
from glyphforge.runtime.simulation import Simulation
from glyphforge.scene import SceneLoadError, load_scene_class
from glyphforge.world import MapError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from lidless_walk import SCENE, Walker  # noqa: E402

GRID = Grid.create(20, 60, (10, 17))


def start(source=None, state=None, grid=GRID, small=True, number=2):
    """A running level: the small map for tests, or number 0..2 of the game."""
    scene_class = load_scene_class(SCENE)
    module = sys.modules[scene_class.__module__]
    if small:  # a map whose places the tests know
        module.LEVELS = [module.Level((ROOT / "tests" / "lidless_map.txt").read_text())]
        number = 0
    scene = scene_class()
    if isinstance(source, Walker):
        source.play(scene)
    if isinstance(source, Recorder):
        source.source.play(scene)
    sim = Simulation(scene, grid, source or NullInput(), state=state)
    if state is None:
        scene.enter_level(number)
        scene.intro = 0.0
    events = []
    sim.follow(lambda name, data: events.append((sim.tick_count, name, data)))
    return sim, events


def parts(sim):
    """The module of the scene; its names lead to the other files."""
    return sys.modules[type(sim.scene).__module__]


def meet(sim, player, eye, gaze=math.pi, lit=True):
    """Put both somewhere. The long hall runs along y = 9.5 from x = 1 to 25."""
    scene = sim.scene
    scene.player.x, scene.player.y = player
    scene.player.lit = lit
    scene.eye.x, scene.eye.y = eye
    scene.eye.gaze = scene.eye.heading = gaze
    scene.eye.rest = 60.0  # stand still
    scene.keep_last()


def run(sim, seconds, until=None):
    """Tick until ``until()`` is true; returns the seconds it took, or None."""
    for i in range(round(seconds * 60)):
        sim.tick()
        if until is not None and until():
            return (i + 1) / 60
    return None


# -- the level ---------------------------------------------------------------------------


def test_a_level_that_cannot_be_finished_is_refused():
    sim, _ = start()
    level_class = type(sim.scene.level)
    good = "########\n#P1..2S#\n#.....E#\n#X######"
    assert level_class(good).doorstep == (1.5, 2.5)
    for bad, why in (
        ("########\n#P1#.2S#\n#..#..E#\n#X######", "seal cannot be reached"),
        ("########\n#P1..2S#\n#.....E#\n########\n#X######", "exit cannot be reached"),
        ("########\n#P1..2S#\n#......#\n#X######", "exactly one E"),
        ("########\n#P1..2.#\n#.....E#\n#X######", "at least one S"),
        ("########\n#P1...S#\n#.....E#\n#X######", "two waypoints"),
        ("########\n#PP1.2S#\n#.....E#\n#X######", "exactly one P"),
    ):
        with pytest.raises(MapError, match=why):
            level_class(bad)


# -- walking -----------------------------------------------------------------------------


def test_walking_running_and_turning():
    script = ScriptInput().hold_keys("w", seconds=1.0).wait(0.5)
    script.hold_keys("w", "left_shift", seconds=1.0).wait(0.5).turn(300, over=0.2)
    sim, _ = start(script)
    meet(sim, (3.0, 9.5), (24.5, 14.5), gaze=0.0, lit=False)
    sim.scene.player.angle = 0.0
    tuning = parts(sim).T
    run(sim, 1.5)
    walked = sim.scene.player.x - 3.0
    assert walked == pytest.approx(tuning.WALK, rel=0.05)
    assert sim.scene.player.y == pytest.approx(9.5)
    run(sim, 1.5)
    assert sim.scene.player.x - 3.0 - walked == pytest.approx(tuning.RUN, rel=0.05)
    run(sim, 0.5)
    assert sim.scene.player.angle == pytest.approx(300 * tuning.SENSITIVITY)


def test_the_player_never_enters_a_wall():
    rng = np.random.default_rng(5)
    script = ScriptInput()
    for _ in range(60):
        keys = rng.choice(["w", "a", "s", "d", "left_shift"], 3)
        script.turn(float(rng.uniform(-900, 900))).hold_keys(*map(str, keys), seconds=0.5)
    sim, _ = start(script)
    world, places = sim.scene.level.map, set()
    for _ in range(30 * 60):
        sim.tick()
        place = world.tile(sim.scene.player.x, sim.scene.player.y)
        assert not world.blocked(*place)
        places.add(place)
    assert len(places) > 10


# -- being noticed -------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("away", "lit", "noticed"),
    [(8.5, True, True), (9.5, True, False), (1.7, False, False), (1.3, False, True)],
)
def test_the_lantern_decides_from_how_far_it_notices(away, lit, noticed):
    sim, _ = start()
    meet(sim, (18.0 - away, 9.5), (18.0, 9.5), lit=lit)
    run(sim, 0.3)
    assert (sim.scene.eye.state == "suspicious") is noticed


def test_it_does_not_see_behind_itself_or_through_walls():
    sim, _ = start()
    meet(sim, (12.0, 9.5), (18.0, 9.5), gaze=0.0)
    sim.tick()
    assert not sim.scene.eye.seeing
    sim, _ = start()
    meet(sim, (5.0, 14.5), (9.0, 14.5))  # a wall at x = 7
    run(sim, 1.0)
    assert sim.scene.eye.state == "patrol"


def test_there_is_always_a_warning_before_a_hunt():
    for owner_wants in (0.8, 0.1):  # even if tuning.py asks for less than is fair
        sim, events = start()
        parts(sim).T.WARNING = owner_wants
        meet(sim, (14.0, 9.5), (18.0, 9.5))
        eye, pupils = sim.scene.eye, []
        for _ in range(240):
            sim.tick()
            if eye.state == "suspicious":
                pupils.append(eye.focus)
            if eye.state == "hunt":
                break
        assert eye.state == "hunt"
        ticks = {data["to"]: tick for tick, name, data in events if name == "eye"}
        assert (ticks["hunt"] - ticks["suspicious"]) / 60 >= max(0.6, owner_wants) - 0.04
        assert pupils == sorted(pupils)  # it can be seen coming


def test_going_dark_in_time_saves_you():
    sim, _ = start(ScriptInput().wait(0.4).key("f"))
    meet(sim, (12.0, 9.5), (18.0, 9.5))
    run(sim, 0.3)
    assert sim.scene.eye.state == "suspicious"
    states = set()
    run(sim, 4.0, until=lambda: states.add(sim.scene.eye.state))
    assert not sim.scene.player.lit
    assert states == {"suspicious", "patrol"}  # it stared and gave up


def test_going_dark_during_a_hunt_leaves_it_searching():
    sim, _ = start(ScriptInput().wait(1.2).key("f"))
    meet(sim, (10.0, 9.5), (18.0, 9.5))
    eye = sim.scene.eye
    assert run(sim, 1.5, until=lambda: eye.state == "hunt")
    sim.scene.player.lit = True
    assert run(sim, 3.0, until=lambda: eye.state == "search")
    known = tuple(eye.known)
    sim.scene.player.x, sim.scene.player.y = 4.5, 1.5  # slip away in the dark
    run(sim, 1.0)
    assert tuple(eye.known) == known  # it does not know
    assert run(sim, 25.0, until=lambda: eye.state == "patrol")


def test_running_draws_it_to_the_noise_not_to_you():
    for keys, expected in ((("w",), False), (("w", "left_shift"), True)):
        sim, _ = start(ScriptInput().hold_keys(*keys, seconds=0.9))
        meet(sim, (12.0, 9.5), (24.0, 9.5), gaze=0.0, lit=False)
        sim.scene.player.angle = math.pi
        eye, states = sim.scene.eye, set()
        run(sim, 1.0, until=lambda s=states, e=eye: s.add(e.state))
        assert ("suspicious" in states) is expected
    heard = tuple(eye.known)
    assert run(sim, 3.0, until=lambda: eye.state == "search")
    sim.scene.player.x, sim.scene.player.y = 4.5, 1.5
    eye.rest = 0.0
    assert run(sim, 20.0, until=lambda: math.dist((eye.x, eye.y), heard) < 0.5)


def test_the_eye_stays_out_of_walls_and_visits_every_waypoint():
    sim, _ = start()
    level = sim.scene.level
    sim.scene.player.lit = False
    visited = set()
    for _ in range(120 * 60):
        sim.scene.eye.step(
            1 / 60, level, sim.scene.doors, sim.scene.player, False, np.random.default_rng(0)
        )
        eye = sim.scene.eye
        assert not level.map.blocked(*level.map.tile(eye.x, eye.y))
        visited |= {i for i, p in enumerate(level.waypoints) if math.dist(p, (eye.x, eye.y)) < 0.3}
    assert visited == set(range(len(level.waypoints)))


# -- the whole game --------------------------------------------------------------------------


def test_being_caught_starts_the_level_again_within_two_seconds():
    sim, events = start()
    meet(sim, (14.0, 9.5), (17.0, 9.5))
    assert run(sim, 6.0, until=lambda: sim.scene.phase == "caught")
    run(sim, 0.5)
    assert (sim.render(1.0).luma > 0.3).mean() > 0.75  # the Eye is all there is to see
    seconds = run(sim, 3.0, until=lambda: sim.scene.phase == "play")
    assert seconds + 0.5 <= 2.0
    level = sim.scene.level
    assert (sim.scene.player.x, sim.scene.player.y) == level.player
    assert [name for _, name, _ in events if name not in ("beat", "step", "door")][-1] == "caught"


def test_the_exit_needs_the_seal():
    sim, _ = start(ScriptInput().hold_keys("w", seconds=2.0))
    level = sim.scene.level
    sim.scene.player.x, sim.scene.player.y = level.doorstep
    sim.scene.player.angle = math.pi
    run(sim, 1.0)
    assert sim.scene.phase == "play"
    sim.scene.taken = [True]
    run(sim, 0.2)
    assert sim.scene.phase == "escaped"


@pytest.mark.parametrize("small", [True, False])
def test_the_map_can_be_finished_and_the_recording_gives_the_same(tmp_path, small):
    begin = json.loads(json.dumps(start(small=small)[0].scene.save_state()))
    recording = Recording.begin(
        SCENE, seed=7, size=(600, 340), cell=(10, 17), grid=GRID.shape, state=begin
    )
    recorder = Recorder(Walker(), recording, tmp_path / "walk.gfrec")
    sim, events = start(recorder, begin, small=small)
    assert run(sim, 150.0, until=lambda: sim.scene.phase == "escaped")
    recorder.close()
    names = [name for _, name, _ in events if name in ("lantern", "seal", "escaped")]
    assert names == ["lantern", *["seal"] * (1 if small else 3), "escaped"]
    assert sim.scene.catches == 0

    loaded = Recording.load(tmp_path / "walk.gfrec")
    assert loaded.warnings() == []
    again, events_again = start(ReplayInput(loaded), loaded.state, small=small)
    for _ in range(loaded.ticks):
        again.tick()
    assert events_again == events
    assert again.scene.save_state() == sim.scene.save_state()
    np.testing.assert_array_equal(again.render(0.5).luma, sim.render(0.5).luma)


def test_a_saved_state_goes_on_where_it_was():
    sim, _ = start(Walker())
    run(sim, 8.0)
    state = json.loads(json.dumps(sim.scene.save_state()))
    other, _ = start(None, state)
    assert other.scene.save_state() == state
    np.testing.assert_array_equal(other.render(1.0).luma, other.render(0.0).luma)  # no jump
    state["player"]["x"] = 0.5  # inside a wall: the map was edited
    assert start(None, state)[0].scene.player.x == sim.scene.level.player[0]


# -- picture and sound ------------------------------------------------------------------------


@pytest.mark.parametrize("shape", [(52, 160), (120, 67), (6, 12)])
def test_every_picture_is_finite_float32_and_changes_nothing(shape):
    sim, _ = start(grid=Grid.create(*shape, (10, 17)))
    scene, level = sim.scene, sim.scene.level
    rng = np.random.default_rng(3)
    floor = np.argwhere(~level.map.solid)
    for i in range(40):
        spots = floor[rng.integers(len(floor), size=2)][:, ::-1] + rng.uniform(0.25, 0.75, (2, 2))
        (px, py), (ex, ey) = spots.tolist()
        meet(sim, (px, py), (ex, ey), gaze=float(rng.uniform(-3, 3)), lit=bool(i % 2))
        scene.player.angle = float(rng.uniform(-9, 9))
        scene.taken, scene.locks = [bool(i % 3)], [float(i % 3) / 2]
        scene.phase = ("play", "play", "play", "caught", "escaped")[i % 5]
        scene.phase_time = float(rng.uniform(0, 1.8))
        scene.keep_last()
        before = json.dumps(scene.save_state())
        shading = sim.render(0.5)
        assert json.dumps(scene.save_state()) == before
        for array in (shading.luma, shading.color):
            assert array.dtype == np.float32
            assert np.isfinite(array).all()


def test_darkness_is_empty_and_only_the_eye_is_red():
    sim, _ = start(grid=Grid.create(52, 160, (10, 17)))
    meet(sim, (3.5, 2.5), (24.0, 14.5), lit=False)
    sim.scene.player.angle = 0.0
    steps = importlib.import_module(type(sim.scene).__module__.rsplit(".", 1)[0] + ".look").STEPS
    assert (sim.render(1.0).luma * steps < 1.0).all()

    def red(shading):
        r, g, _ = np.moveaxis(shading.color, -1, 0)
        return ((r > 0.3) & (g < 0.25 * r) & (shading.luma * steps >= 1.0)).sum()

    sim.scene.player.lit = True
    lit = sim.render(1.0)
    assert (lit.luma * steps >= 1.0).mean() > 0.3 and red(lit) == 0
    meet(sim, (12.5, 9.5), (17.5, 9.5), lit=False)
    assert red(sim.render(1.0)) > 50


def test_the_heart_and_the_hum_tell_where_it_is():
    beats, sides = [], []
    for eye in ((24.0, 9.5), (13.5, 9.5)):
        sim, events = start()
        meet(sim, (12.0, 9.5), eye, gaze=0.0, lit=False)
        run(sim, 10.0)
        beats.append(sum(name == "beat" for _, name, _ in events))
    assert beats[1] > 1.5 * beats[0]
    meet(sim, (12.0, 9.5), (15.0, 9.5), lit=False)
    scene = sim.scene
    for angle in (0.0, -math.pi / 2, math.pi / 2, math.pi):  # ahead, right, left, behind
        scene.player.angle = angle
        sides.append(scene.voice_levels()["hum"])
    assert [round(s.pan, 3) for s in sides] == [0.0, 1.0, -1.0, 0.0]
    assert sides[0].gain > sides[3].gain


def test_saving_tuning_or_the_map_changes_the_running_game(tmp_path):
    folder = tmp_path / "lidless"
    shutil.copytree(SCENE.parent, folder, ignore=shutil.ignore_patterns("__pycache__"))
    scene, tuning, level = folder / "scene.py", folder / "tuning.py", folder / "level3.txt"
    watcher = SceneWatcher(scene)
    assert watcher._matters(tuning) and watcher._matters(level)
    before = scene_hash(scene)

    old = Simulation(load_scene_class(scene)(), GRID, NullInput())
    old.scene.enter_level(2)
    old.scene.player.x, old.scene.taken[1] = 3.25, True
    tuning.write_text(tuning.read_text(encoding="utf-8").replace("WALK = 1.9", "WALK = 5.0"))
    new, _ = reload(scene, old, GlyphAtlas((10, 17)))
    assert parts(new).T.WALK == 5.0
    assert new.scene.player.x == 3.25 and new.scene.taken == [False, True, False]
    assert scene_hash(scene) != before

    level.write_text(level.read_text(encoding="utf-8").replace("S", "."))
    with pytest.raises(SceneLoadError, match="at least one S"):  # the old one keeps running
        reload(scene, new, GlyphAtlas((10, 17)))
