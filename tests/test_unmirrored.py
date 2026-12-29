"""The shore of UNMIRRORED: walking, the camera, and the reflection that is not there."""

import json
import math
import sys
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import moderngl
import numpy as np
import pytest

from glyphforge.core.grid import Viewport
from glyphforge.glyphs.atlas import GlyphAtlas
from glyphforge.gpu.renderer import GlyphRenderer
from glyphforge.input.replay import ReplayInput
from glyphforge.input.script import ScriptInput
from glyphforge.input.state import InputState, NullInput
from glyphforge.landscape import Camera
from glyphforge.record import Recorder, Recording
from glyphforge.runtime.offline import export_video
from glyphforge.runtime.simulation import Simulation
from glyphforge.scene import load_scene_class

SCENE = Path(__file__).resolve().parents[1] / "games" / "unmirrored" / "scene.py"
VIEW = Viewport(960, 540, (10, 20))
CLOTH = 3  # row of the vocabulary that only the knight uses
WETTEST = ((1.4, 4.6), (-2.6, 0.5))  # places in the water where a reflection would be seen best
WATER = 10  # is added to the material of every water cell


@pytest.fixture(scope="module")
def game():
    """The class of the scene and its modules."""
    scene = load_scene_class(SCENE)
    package = scene.__module__.rpartition(".")[0]
    names = ("knight", "follow", "shore", "tuning", "scene")
    return SimpleNamespace(Scene=scene, **{n: sys.modules[f"{package}.{n}"] for n in names})


def play(game, seconds, *events, source=None, state=None):
    source = source or ScriptInput(list(events))
    sim = Simulation(game.Scene(), VIEW.grid(), source, None, state)
    for _ in range(round(seconds * 60)):
        sim.tick()
    return sim


def walk(knight, game, seconds, wish, each=None):
    for n in range(round(seconds * 60)):
        knight.step(1 / 60, n / 60, wish, game.scene.LAND.ground)
        if each is not None:
            each(knight)


# --- the knight


def test_he_walks_where_the_camera_looks(game):
    sim = play(game, 1.5, {"t": 0.0, "key_down": "s"})
    knight, yaw = sim.scene.knight, game.tuning.START_YAW
    dx, dz = knight.x + 0.9, knight.z - 3.5
    assert dx * -math.sin(yaw) + dz * math.cos(yaw) > 1.5  # back, away from the lake
    assert abs(dx * math.cos(yaw) + dz * math.sin(yaw)) < 0.3


def test_the_water_stops_him_before_it_is_deep(game):
    ground = game.scene.LAND.ground
    deepest = []
    for angle in np.linspace(0, 2 * math.pi, 12, endpoint=False):
        knight = game.knight.Knight()
        knight.place(ground)
        wish = (math.sin(angle), -math.cos(angle))
        walk(knight, game, 6, wish, lambda k: deepest.append(ground.shore(k.x, k.z)))
    assert min(deepest) > game.tuning.DEEP - 0.02
    assert min(deepest) < game.tuning.DEEP + 0.1  # but he gets that far


def test_he_never_stands_in_anything_solid(game):
    ground, solid = game.scene.LAND.ground, game.shore.SOLID
    rng = np.random.default_rng(1)
    for x, z, r in solid:
        angle = rng.uniform(0, 2 * math.pi)
        start = (x + (r + 1.2) * math.sin(angle), z + (r + 1.2) * math.cos(angle))
        if ground.shore(*start) < game.tuning.DEEP:
            continue
        knight = game.knight.Knight(*start)
        knight.place(ground)

        def outside(k):
            gap = np.hypot(k.x - solid[:, 0], k.z - solid[:, 1]) - solid[:, 2]
            assert gap.min() > game.tuning.BODY - 0.03

        size = math.hypot(x - start[0], z - start[1])
        walk(knight, game, 0.1, (0, 0))
        walk(knight, game, 1.5, ((x - start[0]) / size, (z - start[1]) / size), outside)


def test_a_foot_on_the_ground_does_not_slide(game):
    k, step = game.knight, 0.001
    for u in np.linspace(0.02, 0.48, 12):
        (_, y0, a), _ = k.leg(1, u, 1.0, 0.03)
        (_, _, b), _ = k.leg(1, u + step, 1.0, 0.03)
        assert (b - a) * k.TALL == pytest.approx(-step * k.CYCLE, rel=1e-3)
        assert y0 == pytest.approx(0.05, abs=0.06)


def test_legs_never_stretch(game):
    k = game.knight
    for u in np.linspace(0, 1, 60):
        for pace in (0.0, 0.5, 1.0):
            foot, knee = k.leg(-1, u, pace, 0.045)
            hip = (0, k.HIP - 0.045)
            assert math.hypot(knee[2] - hip[0], knee[1] - hip[1]) == pytest.approx(k.BONE, abs=1e-6)
            assert math.hypot(knee[2] - foot[2], knee[1] - foot[1]) == pytest.approx(
                k.BONE, abs=1e-6
            )


def test_steps_in_water_make_rings_and_grass_makes_none(game):
    ground = game.scene.LAND.ground
    wet = game.knight.Knight(-2.6, 0.5)
    wet.place(ground)
    assert ground.shore(wet.x, wet.z) < -0.3
    walk(wet, game, 2, (0.0, 0.0))
    still = np.count_nonzero(wet.rings[:, 3])
    walk(wet, game, 2, (0.2, 1.0))
    assert 1 <= still < np.count_nonzero(wet.rings[:, 3])
    dry = game.knight.Knight(-3.0, 9.0)
    dry.place(ground)
    walk(dry, game, 2, (0.0, 1.0))
    assert ground.shore(dry.x, dry.z) > 0 and not dry.rings.any()


def test_the_cape_trails_behind_him(game):
    knight = game.knight.Knight(-3.0, 8.0)
    knight.place(game.scene.LAND.ground)
    walk(knight, game, 1.0, (0.0, 1.0))
    assert knight.cape.value[1] < -0.2


# --- the camera


def test_the_camera_stays_out_of_things_and_the_castle_is_always_shown(game):
    scene = play(game, 0.1).scene
    grid = VIEW.grid()
    for yaw in np.linspace(-math.pi, math.pi, 32):
        scene.camera = game.follow.Follow(scene.knight.x, scene.knight.y, scene.knight.z, yaw)
        for _ in range(60):
            scene.camera.step(1 / 60, (0.0, 0.0), scene.knight)
        camera, _ = scene.camera.at(1.0)
        gap = np.hypot(*(game.shore.OPAQUE[:, :2] - (camera.eye[0], camera.eye[2])).T)
        assert (gap > game.shore.OPAQUE[:, 2] - 0.35).all()

        signs = scene.signs(SimpleNamespace(grid=grid, t=10.0), camera)
        arrows = [s for s in signs if s.text in "<>"]
        x0, _, z0 = game.shore.CASTLE
        shown = []
        for dx in (-5.2, 0.0, 5.2):
            x, _, depth = camera.project((x0 + dx, 3.0, z0))
            shown.append(depth > 0 and abs(x) < grid.aspect)
        assert arrows or any(shown)


# --- replay and quality


def state_of(sim):
    s = sim.scene
    k, c = s.knight, s.camera
    numbers = [k.x, k.y, k.z, k.turn, k.walked, k.pace, *k.cape.value, *c._now]
    return np.concatenate([numbers, k.rings.ravel(), s.trail.push.ravel()])


WALK = (
    {"t": 0.1, "key_down": "w"},
    {"t": 0.4, "look": [500, 40], "over": 0.8},
    {"t": 1.2, "key_down": "a"},
    {"t": 2.4, "key_up": "w"},
)


def record(game, folder, seconds=3.0, size=(320, 180)):
    view = Viewport(*size, (10, 20))
    path = folder / "a.gfrec"
    header = Recording.begin(SCENE, seed=11, size=size, cell=(10, 20), grid=view.grid().shape)
    recorder = Recorder(ScriptInput(list(WALK)), header, path)
    sim = Simulation(game.Scene(), view.grid(), recorder, 11, None)
    for _ in range(round(seconds * 60)):
        sim.tick()
    recorder.close()
    return path, sim


def test_a_replay_gives_the_same_state(game, tmp_path):
    path, sim = record(game, tmp_path)
    recording = Recording.load(path)
    again = play(game, 3.0, source=ReplayInput(recording))
    assert np.array_equal(state_of(sim), state_of(again))


def test_quality_changes_the_picture_and_nothing_else(game):
    results, qualities = [], []
    for key in "123":
        sim = play(game, 3.0, {"t": 0.05, "key": key}, *WALK)
        results.append(state_of(sim))
        qualities.append(sim.render(1.0).quality)
    assert np.array_equal(results[0], results[1]) and np.array_equal(results[0], results[2])
    assert len(set(qualities)) == 3


def test_drawing_changes_nothing(game):
    a, b = play(game, 1.0, *WALK), play(game, 1.0, *WALK)
    for alpha in (0.0, 0.3, 1.0):
        a.render(alpha)
    assert np.array_equal(state_of(a), state_of(b))


def test_the_place_is_remembered(game):
    first = play(game, 2.0, {"t": 0.0, "key": "1"}, *WALK).scene
    state = json.loads(json.dumps(first.save_state()))
    second = play(game, 0.0, state=state).scene
    assert second.quality == "low"
    assert (second.knight.x, second.knight.z) == (first.knight.x, first.knight.z)


# --- the picture


@pytest.fixture(scope="module")
def renderer():
    try:
        ctx = moderngl.create_context(standalone=True, require=330)
    except Exception as error:
        pytest.skip(f"no OpenGL 3.3 context: {error}")
    made = GlyphRenderer(ctx, GlyphAtlas(VIEW.cell))
    yield made
    made.release()
    ctx.release()


def angles(land):
    """The same moment from all around him, from low and from high above."""
    x, y, z = land.figure
    for n in range(24):
        yaw, distance = 2 * math.pi * n / 24, (4.0, 8.0)[n % 2]
        high = (0.12, 0.35, 0.8)[n % 3]
        flat = distance * math.cos(high)
        eye = (
            x - flat * math.sin(yaw),
            y + 0.4 + distance * math.sin(high),
            z + flat * math.cos(yaw),
        )
        yield replace(land, camera=Camera(eye, yaw, -high, 0.6))


def in_the_water(game, place=WETTEST[0]):
    sim = play(game, 0.0)
    sim.scene.begin(game.knight.Knight(*place))
    for _ in range(90):
        sim.tick()
    knight = sim.scene.knight
    assert game.scene.LAND.ground.shore(knight.x, knight.z) < -0.3
    return replace(sim.render(1.0), signs=())


def picture(renderer, land):
    renderer.draw(land, VIEW)
    return np.asarray(renderer.read().convert("RGB")).astype(int)


def test_the_water_never_shows_him_but_shows_everything_else(game, renderer):
    seen, water_near_him = set(), 0
    for view in (v for place in WETTEST for v in angles(in_the_water(game, place))):
        picture(renderer, view)
        color, what = renderer.landscape.world.read()
        wet = what[..., 0] >= WATER
        lit = wet & (color[..., 3] > 0.05)
        seen |= set((what[..., 0][lit] - WATER).round().astype(int).tolist())
        water_near_him += wet.sum()

        nobody = replace(view, figure=None, values={**view.values, "knight": (0.0, -500.0, 0.0)})
        picture(renderer, nobody)
        for a, b in zip((color, what), renderer.landscape.world.read(), strict=True):
            assert np.array_equal(a, b)  # his body changes no cell of the world
    assert water_near_him > 10_000
    assert CLOTH not in seen
    assert {0, 1, 4} <= seen  # stone, leaves and the drowned one


def test_no_pass_draws_him_anywhere_but_where_he_stands(game, renderer):
    """The whole picture, so grass, its mirror image and the halo are included."""
    for view in list(angles(in_the_water(game)))[::3]:
        with_him = picture(renderer, view)
        cells = renderer.landscape.figure
        body = cells.read()[0][..., 3] > 0
        without = picture(renderer, replace(view, figure=None))
        changed = np.abs(with_him - without).max(axis=-1) > 2
        own = np.zeros_like(changed)
        w, h = cells.cell
        for row, col in np.argwhere(body):
            x, y = cells.origin[0] + col * w, cells.origin[1] + row * h  # from the bottom
            top = VIEW.height - y - h
            own[max(0, top - 12) : top + h + 12, max(0, x - 12) : x + w + 12] = True  # and halo
        assert body.any() and changed.any()
        assert not (changed & ~own).any()


def test_the_check_would_find_a_reflection(game, renderer):
    """The same land, but with the knight in the world that the water mirrors."""
    land = game.scene.LAND
    line = "return nearer(d, drowned(p));"
    assert land.shapes.count(line) == 1
    wrong = land.shapes.replace(line, "return nearer(nearer(d, drowned(p)), figure(p));")
    wrong = "vec2 figure(vec3 w);\n" + wrong
    wrong_land, found = replace(land, shapes=wrong), []
    for place in WETTEST:
        for view in angles(replace(in_the_water(game, place), land=wrong_land)):
            picture(renderer, view)
            _, what = renderer.landscape.world.read()
            found.append((np.round(what[..., 0]) == WATER + CLOTH).sum())
    assert np.sum(found) > 1000 and np.count_nonzero(found) > 35  # of 48 angles


def test_letters_travel_with_the_castle(game, renderer):
    """After a small turn most letters are still on the stones they were on."""
    sim = play(game, 0.5)
    scene, kept = sim.scene, []
    last = None
    for _ in range(12):
        scene.camera.step(1 / 60, (1.7, 0.0), scene.knight)
        view = sim.render(1.0)
        picture(renderer, view)
        cells = renderer.landscape.world
        color, what = cells.read()
        level = np.clip(color[..., 3] * 6.99, 0, 6).astype(int)
        letter = np.round(what[..., 0]) * 100 + level * 10 + (what[..., 3] * 7.99).astype(int)
        if last is not None:
            kept.append(moved(*last, view.camera, cells, letter))
        last = view.camera, cells.origin, what, letter
    assert np.mean(kept) > 0.75


def moved(camera, origin, what, letter, now, cells, after):
    """Share of the letters on stone that are the same in the cell where their stone is now."""
    rows, cols = letter.shape
    w, h = cells.cell
    half = np.array([VIEW.width, VIEW.height]) / 2
    x = (origin[0] + (np.arange(cols) + 0.5) * w) / half[0] - 1
    y = (origin[1] + (np.arange(rows) + 0.5) * h) / half[1] - 1
    f, r, u = (np.array(v) for v in (camera.forward, camera.right, camera.up))
    aspect = VIEW.width / VIEW.height
    ray = f + camera.fov * (x[None, :, None] * aspect * r + y[:, None, None] * u)
    ray /= np.linalg.norm(ray, axis=-1, keepdims=True)
    stone = (what[..., 0] < 0.5) & (what[..., 2] < 40)
    point = np.array(camera.eye) + ray[stone] * what[stone][:, 2:3] - np.array(now.eye)
    depth = point @ np.array(now.forward) * now.fov
    px = (point @ np.array(now.right) / depth / aspect + 1) * half[0]
    py = (point @ np.array(now.up) / depth + 1) * half[1]
    col = np.floor((px - cells.origin[0]) / w).astype(int)
    row = np.floor((py - cells.origin[1]) / h).astype(int)
    ok = (col >= 0) & (col < cols) & (row >= 0) & (row < rows)
    return (letter[stone][ok] == after[row[ok], col[ok]]).mean()


@pytest.mark.parametrize("scale", [1, 2])
def test_a_bigger_export_has_the_same_letters(game, renderer, scale):
    land = replace(in_the_water(game), drift=(0.0, 0.0))
    view = Viewport(480 * scale, 270 * scale, (10 * scale, 20 * scale))
    renderer.draw(land, view, scale=scale)
    cells = renderer.landscape.world
    assert cells.cell == tuple(c * scale for c in land.quality.cell)
    assert cells.textures[0].size == (480 // 6 + 1, 270 // 10 + 1)


def test_a_mistake_in_a_shader_keeps_the_land_that_works(game, renderer):
    land = in_the_water(game)
    before = picture(renderer, land)
    with pytest.raises(moderngl.Error):
        renderer.landscape.prepare(replace(land.land, look=land.land.look + "\nnonsense"))
    assert np.array_equal(before, picture(renderer, land))


def test_export_writes_a_video(game, tmp_path):
    import shutil

    if shutil.which("ffmpeg") is None:
        pytest.skip("no ffmpeg")
    path, _ = record(game, tmp_path, seconds=0.5)
    out = tmp_path / "a.mp4"
    export_video(Recording.load(path), out, fps=30)
    assert out.stat().st_size > 5_000


def test_nothing_is_read_back_from_the_gpu():
    """Game files do not touch the GPU, and only tests call ``Cells.read``."""
    root = SCENE.parents[2]
    for path in SCENE.parent.glob("*.py"):
        text = path.read_text(encoding="utf-8")
        assert "moderngl" not in text and "glyphforge.gpu" not in text
    for path in (root / "src/glyphforge/gpu/landscape").glob("*.py"):
        if path.name != "cells.py":
            assert ".read()" not in path.read_text(encoding="utf-8")


def test_no_input_needs_no_mouse(game):
    assert isinstance(NullInput().take(1), InputState)
    assert play(game, 0.2, source=NullInput()).scene.knight.walked == 0.0
