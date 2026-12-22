import math

import numpy as np
import pytest

from glyphforge.core.config import DT
from glyphforge.core.grid import Grid
from glyphforge.react import CellBuffer, Spring, Spring2


@pytest.mark.parametrize("damping", [0.0, 0.2, 1.0, 3.0])
@pytest.mark.parametrize("freq", [0.5, 6.0, 500.0])
def test_springs_never_blow_up(freq, damping):
    spring = Spring(freq, damping)
    spring.target = 1.0
    for _ in range(5000):
        spring.step(DT)
        assert abs(spring.value) <= 2.0 + 1e-6
    if damping > 0:
        assert spring.value == pytest.approx(1.0, abs=1e-3)


def test_overshoot_depends_on_damping():
    def peak(damping):
        spring = Spring(3.0, damping)
        spring.target = 1.0
        best = 0.0
        for _ in range(120):
            spring.step(DT)
            best = max(best, spring.value)
        return best

    assert peak(0.2) > 1.3
    assert peak(1.0) <= 1.0 + 1e-9


@pytest.mark.parametrize("damping", [0.3, 1.0, 2.0])
def test_spring_result_does_not_depend_on_step_size(damping):
    coarse, fine = Spring(2.0, damping), Spring(2.0, damping)
    for spring, steps in ((coarse, 10), (fine, 1000)):
        spring.target = 1.0
        spring.kick(3.0)
        for _ in range(steps):
            spring.step(0.5 / steps)
    assert coarse.value == pytest.approx(fine.value, abs=1e-9)
    assert coarse.velocity == pytest.approx(fine.velocity, abs=1e-8)


def test_undamped_spring_has_the_requested_frequency():
    spring = Spring(2.0, 0.0, value=1.0)
    spring.target = 0.0
    spring.step(0.25)  # half a period
    assert spring.value == pytest.approx(-1.0)


def test_at_interpolates_between_ticks():
    spring = Spring2(2.0, 0.5)
    spring.target = (1.0, -1.0)
    spring.step(DT)
    before = spring.value
    spring.step(DT)
    after = spring.value
    assert spring.at(0.0) == before
    assert spring.at(1.0) == pytest.approx(after)
    assert spring.at(0.5)[0] == pytest.approx((before[0] + after[0]) / 2)


def test_buffer_splat_lands_in_place_and_halves():
    buffer = CellBuffer(Grid.create(56, 200), half_life=2.0)
    buffer.splat((0.5, -0.25), 0.1, 0.8)
    row, col = np.unravel_index(buffer.value.argmax(), buffer.value.shape)
    assert buffer.grid.x[row, col] == pytest.approx(0.5, abs=0.03)
    assert buffer.grid.y[row, col] == pytest.approx(-0.25, abs=0.03)
    peak = buffer.value.max()
    for _ in range(120):
        buffer.step(DT)
    assert buffer.value.max() == pytest.approx(peak / 2, rel=1e-3)
    assert buffer.value.dtype == np.float32


def test_buffer_is_limited_and_can_be_permanent():
    buffer = CellBuffer(Grid.create(20, 40))
    for _ in range(10):
        buffer.splat((0, 0), 0.3)
    buffer.step(100.0)
    assert 0.9 < buffer.value.max() <= 1.0
    assert buffer.sample((0.0, 0.0)) > 0.9
    assert buffer.sample((99.0, 0.0)) == 0.0


@pytest.mark.parametrize("shape", [(56, 200), (90, 60), (30, 300)])
def test_marks_keep_their_place_on_resize(shape):
    buffer = CellBuffer(Grid.create(50, 120))
    buffer.splat((-0.2, 0.4), 0.2)
    buffer.resize(Grid.create(*shape))
    assert buffer.value.shape == shape and buffer.value.dtype == np.float32
    row, col = np.unravel_index(buffer.value.argmax(), shape)
    where = math.hypot(buffer.grid.x[row, col] + 0.2, buffer.grid.y[row, col] - 0.4)
    assert where < 0.06
