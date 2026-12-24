import math

import numpy as np
import pytest

from glyphforge.core.grid import Grid
from glyphforge.world import (
    Camera,
    Map,
    MapError,
    billboard,
    clear,
    lit,
    look,
    path,
    sees,
    slide,
    steps_to,
)

ROOM = Map.parse(
    """
#########
#...#...#
#...#...#
#.......#
#...#...#
#########
"""
)


def march(world, x, y, dx, dy, step=0.001):
    """The slow and simple way to find a wall."""
    depth = 0.0
    while not world.blocked(*world.tile(x + depth * dx, y + depth * dy)):
        depth += step
    return depth


def test_a_map_is_read_and_bad_ones_are_refused():
    world = Map.parse("####\n#P.X\n####", solid="#X", marks="P")
    assert world.shape == (3, 4)
    assert world.marks == {"P": [(1.5, 1.5)], "X": [(3.5, 1.5)]}
    assert world.blocked(1, 3) and world.blocked(-1, 0) and not world.blocked(1, 2)
    for text, why in (
        ("", "empty"),
        ("###\n#.#\n##", "line 3 has 2"),
        ("###\n#?#\n###", "unknown tile '?' in line 2, column 2"),
        ("###\n#..\n###", "open in line 2, column 3"),
    ):
        with pytest.raises(MapError, match=why.replace("?", r"\?")):
            Map.parse(text)


def test_nobody_gets_through_a_wall():
    rng = np.random.default_rng(1)
    for _ in range(300):
        x, y = 2.5, 2.5
        for _ in range(30):
            dx, dy = rng.uniform(-1.5, 1.5, 2)  # far more than any speed in a game
            x, y = slide(ROOM, x, y, dx, dy, 0.25)
            near = [(x + 0.24 * c, y + 0.24 * s) for c, s in ((1, 0), (-1, 0), (0, 1), (0, -1))]
            assert not any(ROOM.blocked(*ROOM.tile(*p)) for p in near)


def test_a_body_slides_along_a_wall_and_around_its_corner():
    x, y = 2.0, 1.3
    for _ in range(60):
        x, y = slide(ROOM, x, y, 0.0, -0.05, 0.25)
    assert (x, y) == pytest.approx((2.0, 1.25))
    x, y = slide(ROOM, x, y, 0.05, -0.05, 0.25)
    assert (x, y) == pytest.approx((2.05, 1.25))
    x, y = 3.6, 3.2  # a little too high for the door in the middle
    for _ in range(80):
        x, y = slide(ROOM, x, y, 0.04, 0.0, 0.25)
    assert x > 5.0 and y >= 3.25 - 1e-6


def test_walls_block_sight():
    assert sees(ROOM, (1.5, 3.5), (7.5, 3.5))  # through the door
    assert not sees(ROOM, (1.5, 1.5), (7.5, 1.5))
    assert sees(ROOM, (2.5, 2.5), (2.5, 2.5))
    rng = np.random.default_rng(2)
    for _ in range(400):
        a, b = rng.uniform((1.0, 1.0), (8.0, 5.0), (2, 2))
        ways = np.linspace(a, b, 4000)
        hit = ROOM.solid[ways[:, 1].astype(int), ways[:, 0].astype(int)]
        if 0 < hit.sum() < 8:
            continue  # only touches a corner; sampling is not a fair judge
        assert sees(ROOM, tuple(a), tuple(b)) == (not hit.any())
        assert sees(ROOM, tuple(b), tuple(a)) == (not hit.any())


def test_a_body_needs_more_room_than_a_look():
    assert clear(ROOM, (2.5, 3.5), (6.5, 3.5), 0.3)
    assert sees(ROOM, (2.5, 3.05), (6.5, 3.05)) and not clear(ROOM, (2.5, 3.05), (6.5, 3.05), 0.3)


def test_a_lamp_throws_shadows():
    x, y = np.array([[2.5, 7.5, 7.5]], np.float32), np.array([[1.5, 1.5, 3.5]], np.float32)
    np.testing.assert_array_equal(lit(ROOM, (1.5, 3.5), x, y), [[True, False, True]])


def test_paths_are_short_and_stay_on_the_floor():
    steps = steps_to(ROOM, (7.5, 1.5))
    assert steps[1, 7] == 0 and steps[1, 1] == 10 and steps[0, 0] == -1
    assert steps_to(ROOM, (7.2, 1.9)) is steps  # the same tile
    way = path(ROOM, (1.5, 1.5), (7.5, 1.5))
    assert len(way) == 11 and way[0] == (1.5, 1.5) and way[-1] == (7.5, 1.5)
    assert all(math.dist(a, b) == 1.0 for a, b in zip(way, way[1:], strict=False))
    assert not any(ROOM.blocked(*ROOM.tile(*p)) for p in way)
    apart = Map.parse("#####\n#.#.#\n#####")
    assert path(apart, (1.5, 1.5), (3.5, 1.5)) == []


@pytest.mark.parametrize("angle", [0.0, 0.3, 1.5707963, 2.5, -2.0, -0.7853981])
def test_rays_find_the_same_walls_as_walking_there(angle):
    grid = Grid.create(20, 60, (10, 17))
    view = look(ROOM, Camera(2.3, 2.6, angle), grid)
    slow = [march(ROOM, 2.3, 2.6, dx, dy) for dx, dy in zip(view.ray_x, view.ray_y, strict=True)]
    np.testing.assert_allclose(view.dist, slow, atol=0.003)
    for name in ("dist", "v", "depth", "u", "x", "y"):
        array = getattr(view, name)
        assert array.dtype == np.float32, name
        assert np.isfinite(array).all(), name
    # Every wall is as high as its distance says, and the floor starts right below it.
    assert (view.wall.sum(axis=0) > 0).all()
    assert not (view.wall & view.floor).any()
    assert view.floor[-1].any() and not view.floor[0].any()


def test_near_walls_are_taller():
    grid = Grid.create(52, 160, (10, 17))
    heights = [
        look(ROOM, Camera(x, 3.5, 0.0), grid).wall[:, 80].sum() for x in (1.5, 3.5, 5.5, 6.5)
    ]
    assert heights == sorted(heights) and heights[0] < heights[-1]


def test_a_billboard_is_where_it_belongs_and_hides_behind_walls():
    grid = Grid.create(52, 160, (10, 17))
    view = look(ROOM, Camera(1.5, 3.5, 0.0), grid)
    far, near = billboard(view, 7.0, 3.5, 0.5), billboard(view, 3.5, 3.5, 0.5)
    assert far.depth == pytest.approx(5.5) and near.scale > 2 * far.scale
    cols = far.window[1]
    assert (cols.start + cols.stop) / 2 == pytest.approx(80, abs=1)
    right = billboard(view, 3.0, 4.0, 0.5).window[1]  # map y grows to the right of a camera
    assert (right.start + right.stop) / 2 > 90
    assert billboard(view, 0.5, 3.5, 0.5) is None  # behind the camera
    assert billboard(view, 6.5, 1.5, 0.5) is None  # behind the wall
    assert np.abs(near.u).max() <= 1.0 and near.visible.all()
