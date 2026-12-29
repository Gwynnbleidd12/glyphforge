"""The parts of a landscape that live on the CPU."""

import math

import numpy as np
import pytest

from glyphforge.gpu.landscape.programs import source
from glyphforge.landscape import Camera, Ground, Land, Quality, Trail, fbm


def test_the_camera_projects_what_it_looks_at_to_the_middle():
    camera = Camera((1.0, 2.0, 3.0), yaw=0.4, pitch=-0.2)
    ahead = [e + 5.0 * f for e, f in zip(camera.eye, camera.forward, strict=True)]
    assert camera.project(tuple(ahead)) == pytest.approx((0.0, 0.0, 5.0), abs=1e-9)
    right = [a + r for a, r in zip(ahead, camera.right, strict=True)]
    above = [a + u for a, u in zip(ahead, camera.up, strict=True)]
    assert camera.project(tuple(right))[0] > 0.1
    assert camera.project(tuple(above))[1] < -0.1  # y goes down


def test_drift_follows_the_landscape():
    before, now = Camera((0, 2, 0), 0.0, 0.0), Camera((0, 2, 0), 0.01, 0.0)
    x, y = now.drift(before, 20.0)
    assert x == pytest.approx(-math.tan(0.01) / now.fov) and y == pytest.approx(0.0)


def test_ground_samples_between_its_points():
    data = np.zeros((5, 5, 4), np.float32)
    data[..., 0] = np.arange(5)  # height grows with x
    data[..., 1] = np.arange(5)[:, None]  # shore grows with z
    ground = Ground(data, (10.0, 20.0), (4.0, 4.0), water=0.0)
    assert ground.height(11.5, 22.0) == pytest.approx(1.5)
    assert ground.shore(11.5, 22.25) == pytest.approx(2.25)
    gx, gz = ground.shore_slope(12.0, 22.0)
    assert gx == pytest.approx(0.0, abs=1e-6) and gz == pytest.approx(1.0)


def test_noise_is_smooth_and_always_the_same():
    x = np.linspace(-5, 5, 200)
    a = fbm(x, x)
    assert a.shape == (200, 200) and a.dtype == np.float32
    assert 0.0 <= a.min() and a.max() <= 1.0 and a.std() > 0.05
    assert np.abs(np.diff(a, axis=0)).max() < 0.2
    assert np.array_equal(a, fbm(x, x))


def test_grass_bends_away_and_rises_again():
    trail = Trail((-5.0, -5.0), (10.0, 10.0), step=0.25, half_life=0.5)
    for _ in range(30):
        trail.press(0.0, 0.0, 1.0)
    push = trail.bend().push
    assert push[20, 22, 0] > 0.5 and push[20, 18, 0] < -0.5  # to both sides of the body
    assert push[22, 20, 1] > 0.5
    assert np.abs(push[:, :10]).max() == 0.0
    top = np.abs(push).max()
    for _ in range(60):
        trail.fade(1 / 60)
    assert np.abs(trail.push).max() == pytest.approx(top / 4, rel=1e-3)
    trail.press(100.0, 0.0, 1.0)  # outside of the rectangle: nothing happens


def test_a_land_checks_its_letters():
    data = np.zeros((4, 4, 4), np.float32)
    ground = Ground(data, (0.0, 0.0), (1.0, 1.0), 0.0)
    with pytest.raises(ValueError):
        Land(ground, (("too", "few"),), "", "", "", np.zeros((1, 4), np.float32))
    assert Quality().grass > 0


def test_shaders_are_part_of_the_package():
    for name in ("common.glsl", "march.glsl", "world.frag", "figure.frag", "letters.frag"):
        assert "void main" in source(name) or name.endswith(".glsl")
