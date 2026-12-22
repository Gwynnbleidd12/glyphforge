import math

import numpy as np
import pytest

from glyphforge import encode
from glyphforge import fields as F
from glyphforge.core.config import DT
from glyphforge.core.grid import Grid
from glyphforge.glyphs import EdgeMapper, GlyphAtlas, LumaMapper
from glyphforge.react import (
    After,
    CellBuffer,
    Cooldown,
    Drive,
    Envelope,
    Particles,
    Ripples,
    StateMachine,
)

GRID = Grid.create(56, 200)


# -- timers and drives ----------------------------------------------------------------------


def test_envelope_rises_then_dies():
    env = Envelope(attack=0.1, decay=0.5)
    env.trigger(0.8)
    values = []
    for _ in range(60):
        env.step(DT)
        values.append(env.value)
    top = int(np.argmax(values))
    assert values[top] == pytest.approx(0.8) and top == pytest.approx(5, abs=1)
    assert values[top + 30] == pytest.approx(0.008, rel=0.2)
    assert values[-1] < 0.01


def test_cooldown_and_after_fire_on_the_exact_tick():
    cooldown, after = Cooldown(0.5), After(0.5)
    assert cooldown.trigger() and not cooldown.trigger()
    after.start()
    fired = []
    for tick in range(1, 100):
        cooldown.step(DT)
        if after.step(DT):
            fired.append(tick)
        assert cooldown.ready == (tick >= 30)
    assert fired == [30]
    after.start()
    after.cancel()
    assert not after.active and not after.step(10.0)


def test_drive_stays_in_range_and_returns_to_rest():
    drive = Drive(rise=1.0, decay=0.5, rest=0.2)
    for _ in range(200):
        drive.step(DT, feed=1.0)
    assert drive.value == 1.0
    for _ in range(200):
        drive.step(DT)
    assert drive.value == pytest.approx(0.2)
    drive.add(-5.0)
    assert drive.value == 0.0
    drive.step(0.1)
    assert drive.value == pytest.approx(0.05)


# -- state machine --------------------------------------------------------------------------


def test_state_machine_runs_hooks_in_order_and_respects_min_time():
    log, angry = [], [False]
    m = StateMachine("calm")
    m.add("calm", enter=lambda: log.append("+calm"), exit=lambda: log.append("-calm"))
    m.add("angry", enter=lambda: log.append("+angry"), min_time=0.5)
    m.when("calm", "angry", lambda: angry[0])
    m.when("angry", "calm", lambda: not angry[0])
    m.step(DT)
    assert m.state == "calm"
    angry[0] = True
    m.step(DT)
    assert (m.state, m.previous, m.time) == ("angry", "calm", 0.0)
    angry[0] = False
    ticks = 0
    while m.state == "angry":
        m.step(DT)
        ticks += 1
    assert ticks == 30
    assert log == ["+calm", "-calm", "+angry", "+calm"]


def test_state_machine_wildcard_order_and_errors():
    m = StateMachine("a")
    for name in "abc":
        m.add(name)
    m.when("*", "b", lambda: True)
    m.when("a", "c", lambda: True)
    m.step(DT)
    assert m.state == "b"  # first rule wins
    m.step(DT)
    assert m.state == "b"  # "*" does not re-enter the same state
    m.go("c")
    assert m.state == "c"
    with pytest.raises(ValueError, match="unknown state"):
        m.when("a", "nope", lambda: True)
    with pytest.raises(ValueError, match="unknown state"):
        m.go("nope")


# -- fields on the grid ---------------------------------------------------------------------


@pytest.mark.parametrize("shape", [(56, 200), (120, 135), (20, 400)])
def test_ripples_never_blow_up(shape):
    rng = np.random.default_rng(0)
    water = Ripples(Grid.create(*shape), speed=2.0, damping=0.0, limit=50.0)
    for tick in range(3600):  # a minute
        if tick < 600 and tick % 10 == 0:
            water.splash(tuple(rng.uniform(-1, 1, 2)), 0.08, 20.0)
        water.step(DT)
        if tick == 700:
            early = np.abs(water.value).max()
    assert np.isfinite(water.value).all()
    assert np.abs(water.value).max() < 3.0 * early < 50.0
    assert water.value.dtype == np.float32


def test_ripples_travel_at_their_speed_and_calm_down():
    water = Ripples(GRID, speed=1.0, damping=1.5)
    water.splash((0.0, 0.0), 0.05, 20.0)
    for _ in range(30):
        water.step(DT)
    row = np.abs(water.value[28, 100:])
    assert GRID.x[0, 100 + int(row.argmax())] == pytest.approx(0.5, abs=0.12)
    for _ in range(600):
        water.step(DT)
    assert np.abs(water.value).max() < 1e-3


def test_diffusion_keeps_the_total_and_flattens():
    heat = CellBuffer(GRID, limit=10.0)
    heat.splat((0.2, 0.1), 0.1)
    total, top = heat.value.sum(), heat.value.max()
    for _ in range(60):
        heat.diffuse(0.05, DT)  # strong enough to need substeps
    assert heat.value.sum() == pytest.approx(total, rel=1e-3)
    assert 0 <= heat.value.min() and heat.value.max() < 0.5 * top


def test_advect_moves_content():
    heat = CellBuffer(GRID)
    heat.splat((-0.5, 0.0), 0.15)
    for _ in range(60):
        heat.advect(0.8, np.full(GRID.shape, -0.4, np.float32), DT)
    row, col = np.unravel_index(heat.value.argmax(), GRID.shape)
    assert GRID.x[row, col] == pytest.approx(0.3, abs=0.04)
    assert GRID.y[row, col] == pytest.approx(-0.4, abs=0.05)
    assert heat.value.dtype == np.float32


def test_line_has_no_gaps():
    buffer = CellBuffer(GRID)
    buffer.line((-1.0, 0.0), (1.0, 0.0), 0.05)
    middle = buffer.value[27:29, np.abs(GRID.x[0]) < 1.0]
    assert middle.max(axis=0).min() > 0.8
    assert buffer.value[0].max() < 1e-6


# -- particles ------------------------------------------------------------------------------


def test_particles_live_move_and_free_their_slots():
    p = Particles(10)
    assert len(p.spawn(np.zeros((6, 2)), vel=(1.0, 0.0), life=0.5)) == 6
    assert len(p.spawn(np.ones((6, 2)))) == 4  # full
    for _ in range(29):
        p.step(DT)
    assert p.alive.sum() == 10
    assert p.pos[0, 0] == pytest.approx(29 / 60, rel=1e-4)
    p.step(DT)
    p.step(DT)
    assert p.alive.sum() == 4
    assert p.pos.dtype == np.float32


def test_particles_draw_into_the_right_cells():
    p = Particles(3)
    p.spawn([[0.5, -0.5], [0.5, -0.5], [99.0, 0.0]])
    density = p.density(GRID)
    row, col = np.unravel_index(density.argmax(), GRID.shape)
    assert density.sum() == 2 and density.max() == 2
    assert abs(GRID.x[row, col] - 0.5) <= GRID.dx and abs(GRID.y[row, col] + 0.5) <= GRID.dy
    override = np.full(GRID.shape, -1, np.int32)
    p.stamp(override, encode("abc"), GRID)
    assert (override >= 0).sum() == 1 and override[row, col] in encode("ab")


# -- shapes, noise, edges -------------------------------------------------------------------


def test_distances():
    x, y = np.float32(3.0), np.float32(4.0)
    assert F.circle(x, y, (0, 0), 2.0) == pytest.approx(3.0)
    assert F.box(x, y, (0, 0), (1.0, 4.0)) == pytest.approx(2.0)
    assert F.box(np.float32(0), np.float32(0), (0, 0), (1.0, 4.0)) == pytest.approx(-1.0)
    assert F.segment(x, y, (0, 0), (3, 0), 0.5) == pytest.approx(3.5)
    assert F.ellipse(np.float32(2), np.float32(0), (0, 0), (2, 1)) == pytest.approx(0, abs=1e-6)
    assert F.ellipse(np.float32(0), np.float32(0), (0, 0), (2, 1)) < 0
    a, b = np.float32(0.1), np.float32(0.1)
    assert F.smooth_union(a, b, 0.4) < 0.1
    assert F.smooth_union(np.float32(0.1), np.float32(5.0), 0.4) == pytest.approx(0.1)


def test_shapes_keep_float32():
    g = GRID
    for d in (
        F.circle(g.x, g.y, (0.1, 0.2), 0.3),
        F.ellipse(g.x, g.y, (0.1, 0.2), (0.3, 0.5)),
        F.box(g.x, g.y, (0.1, 0.2), (0.3, 0.5), 0.1),
        F.segment(g.x, g.y, (0, 0), (1, 1), 0.1),
        F.smooth_union(g.x, g.y, 0.2),
        F.gradient_noise(g.x, g.y),
        *F.polar(g.x, g.y, (0.1, 0.0)),
    ):
        assert d.dtype == np.float32 and d.shape == g.shape


def test_angles():
    r, angle = F.polar(np.float32(0), np.float32(2))
    assert r == 2 and angle == pytest.approx(math.pi / 2)
    assert F.angle_between(3.0, -3.0) == pytest.approx(6.0 - 2 * math.pi)


def test_gradient_noise_is_seeded_and_centered():
    a = F.gradient_noise(GRID.x * 8, GRID.y * 8, seed=1)
    np.testing.assert_array_equal(a, F.gradient_noise(GRID.x * 8, GRID.y * 8, seed=1))
    assert np.any(a != F.gradient_noise(GRID.x * 8, GRID.y * 8, seed=2))
    assert abs(a.mean()) < 0.08 and 0.15 < a.std() < 0.5 and np.abs(a).max() <= 1.01


def test_edge_mapper_follows_the_outline():
    atlas = GlyphAtlas((8, 16))
    mapper = EdgeMapper(LumaMapper(), threshold=0.2)

    def middle(inside):
        glyphs = mapper.map(inside.astype(np.float32), atlas)
        found = {atlas.chars[i] for i in glyphs[20:36, 90:110].ravel()}
        return found - {" ", "@"}

    assert middle(GRID.x > 0) == {"|"}
    assert middle(GRID.y > 0) == {"-"}
    assert "/" in middle(GRID.x + GRID.y > 0) and "\\" not in middle(GRID.x + GRID.y > 0)
    assert "\\" in middle(GRID.x - GRID.y > 0) and "/" not in middle(GRID.x - GRID.y > 0)
    assert middle(np.zeros(GRID.shape)) == set()
