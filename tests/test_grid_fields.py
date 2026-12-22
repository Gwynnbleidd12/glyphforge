import numpy as np
import pytest

from glyphforge import fields as F
from glyphforge.core.config import parse_size
from glyphforge.core.grid import Viewport


@pytest.mark.parametrize("size", [(1600, 900), (600, 900), (1081, 777)])
@pytest.mark.parametrize("cell", [(8, 16), (10, 20), (9, 15)])
def test_circles_are_round_in_pixels(size, cell):
    grid = Viewport(*size, cell).grid()
    inside = F.length(grid.x, grid.y) < 0.6
    width = inside.any(axis=0).sum() * cell[0]
    height = inside.any(axis=1).sum() * cell[1]
    assert abs(width - height) <= 2 * max(cell)


def test_grid_is_centered_and_float32():
    grid = Viewport(1600, 900, (8, 16)).grid()
    assert grid.shape == (56, 200)
    assert grid.x.dtype == grid.y.dtype == np.float32
    np.testing.assert_allclose(grid.x, -grid.x[:, ::-1], atol=1e-6)
    assert grid.y[0, 0] < 0 < grid.y[-1, 0]  # y points down


def test_pixel_to_scene_matches_cell_centers():
    view = Viewport(1605, 907, (8, 16))
    grid = view.grid()
    ox, oy = view.origin
    x, y = view.to_scene(ox + 12.5 * 8, oy + 7.5 * 16)
    assert x == pytest.approx(grid.x[7, 12], abs=1e-6)
    assert y == pytest.approx(grid.y[7, 12], abs=1e-6)


def test_shaping_functions():
    x = np.linspace(-1, 2, 50, dtype=np.float32)
    s = F.smoothstep(0.0, 1.0, x)
    assert s[0] == 0 and s[-1] == 1 and np.all(np.diff(s) >= 0) and s.dtype == np.float32
    np.testing.assert_allclose(F.smoothstep(1.0, 0.0, x), 1 - s, atol=1e-6)
    assert F.bump(np.float32(0.3), 0.3, 0.1) == 1.0
    assert F.mix(2.0, 4.0, 0.25) == 2.5


def test_plain_numbers_do_not_turn_arrays_into_float64():
    x = np.ones(3, np.float32)
    for value in (F.bump(0.2, 0.0, 1.0), F.smoothstep(0, 1, 0.5), F.length(3.0, 4.0)):
        assert type(value) is float
        assert (x * value).dtype == np.float32


def test_fbm_is_seeded_bounded_and_smooth():
    grid = Viewport(1600, 900, (8, 16)).grid()
    a = F.fbm(grid.x * 3, grid.y * 3, seed=1)
    np.testing.assert_array_equal(a, F.fbm(grid.x * 3, grid.y * 3, seed=1))
    assert np.any(a != F.fbm(grid.x * 3, grid.y * 3, seed=2))
    assert a.dtype == np.float32 and a.min() >= 0 and a.max() <= 1 and a.std() > 0.05
    step = F.fbm(grid.x * 3 + 1e-3, grid.y * 3, seed=1)
    assert np.abs(step - a).max() < 0.02


def test_parse_size():
    assert parse_size("shorts") == (1080, 1920)
    assert parse_size("640x480") == (640, 480)
    for bad in ("640", "axb", "0x5"):
        with pytest.raises(ValueError):
            parse_size(bad)
