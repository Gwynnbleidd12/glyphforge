"""What a camera sees: one ray per column of cells, and a depth for every cell.

This module only says what is where. How it looks is up to the game.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from functools import cached_property

import numpy as np

from glyphforge.core.grid import Grid
from glyphforge.world.map import Map

WIDE = 16.0 / 9.0  # the field of view is given for a picture of this shape
NEAREST = 0.05  # no wall is ever closer than this
NEAREST_SPRITE = 0.25


@dataclass(frozen=True)
class Camera:
    """Where somebody stands and looks."""

    x: float
    y: float
    angle: float  # radians
    fov: float = 74.0  # degrees from side to side in a 16:9 picture; others keep the height
    height: float = 0.5  # of the eyes, 0 floor, 1 ceiling

    @property
    def slope(self) -> float:
        """How far a ray moves sideways per unit forward and per scene unit on the screen."""
        return math.tan(math.radians(self.fov) / 2.0) / WIDE


@dataclass(frozen=True, eq=False)
class View:
    """The world behind every cell. All per-cell arrays are (rows, cols)."""

    grid: Grid
    camera: Camera
    dist: np.ndarray  # (cols,) float32 depth of the wall in each column
    side: np.ndarray  # (cols,) bool, True for walls that face north or south
    row: np.ndarray  # (cols,) int32 tile of that wall
    col: np.ndarray  # (cols,) int32
    ray_x: np.ndarray  # (cols,) float32 step on the map per unit of depth
    ray_y: np.ndarray  # (cols,) float32
    corner: np.ndarray  # (cols,) bool, the first column of another wall face
    v: np.ndarray  # float32 height on the wall, 0 top, 1 bottom; beyond that no wall
    wall: np.ndarray  # bool
    floor: np.ndarray  # bool; a cell that is neither shows the ceiling
    depth: np.ndarray  # float32 distance along the view direction

    @cached_property
    def u(self) -> np.ndarray:
        """(cols,) float32 position along the wall, continuous from tile to tile."""
        along_y = self.camera.y + self.dist * self.ray_y
        return np.where(self.side, self.camera.x + self.dist * self.ray_x, along_y)

    @cached_property
    def x(self) -> np.ndarray:
        """float32 map position of what is seen in the cell."""
        return self.camera.x + self.depth * self.ray_x

    @cached_property
    def y(self) -> np.ndarray:
        """float32, see :attr:`x`."""
        return self.camera.y + self.depth * self.ray_y

    def rim(self, cells: float = 1.1) -> np.ndarray:
        """bool: the top and bottom ``cells`` of every wall, whatever its distance."""
        edge = cells * self.grid.dy * self.camera.slope * self.dist
        return self.wall & ((self.v < edge) | (self.v > 1.0 - edge))


def look(world: Map, camera: Camera, grid: Grid) -> View:
    """Cast one ray per column. ``camera`` must stand on a free tile."""
    slope = camera.slope
    forward_x, forward_y = math.cos(camera.angle), math.sin(camera.angle)
    across = grid.x[0].astype(np.float64) * slope
    ray_x = forward_x - forward_y * across
    ray_y = forward_y + forward_x * across
    rows, cols = world.shape
    to_x, tile_x = _crossings(world.solid, camera.x, camera.y, ray_x, ray_y, cols)
    to_y, tile_y = _crossings(world.solid.T, camera.y, camera.x, ray_y, ray_x, rows)
    side = to_y < to_x
    dist = np.maximum(np.where(side, to_y, to_x), NEAREST)
    col = np.where(side, tile_y[1], tile_x[0])
    row = np.where(side, tile_y[0], tile_x[1])

    # Two columns show the same face if it is the same plane, seen from the same side.
    plane = np.where(side, 2 * tile_y[0] + (ray_y > 0), 2 * tile_x[0] + (ray_x > 0))
    changes = (side[1:] != side[:-1]) | (plane[1:] != plane[:-1])
    nearer = dist[1:] <= dist[:-1]
    corner = np.zeros(grid.cols, bool)
    corner[1:] |= changes & nearer
    corner[:-1] |= changes & ~nearer

    dist = dist.astype(np.float32)
    y = grid.y[:, :1]
    v = y * (dist * np.float32(slope)) + np.float32(1.0 - camera.height)
    wall = (v >= 0.0) & (v <= 1.0)
    # The floor and the ceiling of a row are equally far away in every column.
    drop = np.where(y > 0.0, camera.height, 1.0 - camera.height).astype(np.float32)
    flat = drop / (np.maximum(np.abs(y), 1e-4) * np.float32(slope))
    return View(
        grid=grid,
        camera=camera,
        dist=dist,
        side=side,
        row=row,
        col=col,
        ray_x=ray_x.astype(np.float32),
        ray_y=ray_y.astype(np.float32),
        corner=corner,
        v=v,
        wall=wall,
        floor=v > 1.0,
        depth=np.where(wall, dist, flat),
    )


def _crossings(
    solid: np.ndarray, x: float, y: float, ray_x: np.ndarray, ray_y: np.ndarray, width: int
) -> tuple[np.ndarray, tuple[np.ndarray, np.ndarray]]:
    """Depth of the first solid tile entered through a border x = 0, 1, 2..., per ray.

    Tries every border of the map for every ray at once; a map has few.
    """
    ray_x = np.where(np.abs(ray_x) < 1e-9, 1e-9, ray_x)
    lines = np.arange(width + 1, dtype=np.float64)[:, None]
    depth = (lines - x) / ray_x  # (lines, cols)
    cross = np.floor(y + depth * ray_y).astype(np.int32)
    tile = np.arange(width + 1)[:, None] - (ray_x < 0.0)
    inside = (depth > 0.0) & (tile >= 0) & (tile < width) & (cross >= 0)
    inside &= cross < solid.shape[0]
    hit = np.zeros(depth.shape, bool)
    at = np.nonzero(inside)
    hit[at] = solid[cross[at], tile[at]]
    depth = np.where(hit, depth, np.inf)
    first = depth.argmin(axis=0)
    every = np.arange(len(ray_x))
    return depth[first, every], (tile[first, every], cross[first, every])


@dataclass(frozen=True, eq=False)
class Sprite:
    """A flat thing that always faces the camera, cut to the window of cells it covers."""

    window: tuple[slice, slice]  # rows, cols of the grid
    u: np.ndarray  # (h, w) float32, -1 left .. 1 right
    v: np.ndarray  # (h, w) float32, -1 top .. 1 bottom
    visible: np.ndarray  # (h, w) bool, False behind walls
    depth: float
    scale: float  # half size on the screen, scene units


def billboard(
    view: View, x: float, y: float, size: float, height: float = 0.5, stretch: float = 1.0
) -> Sprite | None:
    """Place a square of ``size`` tiles at (x, y), its middle ``height`` above the floor.

    ``stretch`` makes its window (not its scale) that much higher than wide. None if no cell
    shows it.
    """
    camera, grid = view.camera, view.grid
    c, s = math.cos(camera.angle), math.sin(camera.angle)
    dx, dy = x - camera.x, y - camera.y
    depth = dx * c + dy * s
    if depth <= 0.0:
        return None
    depth = max(depth, NEAREST_SPRITE)
    k = depth * camera.slope
    middle, center = (dy * c - dx * s) / k, (camera.height - height) / k
    scale = 0.5 * size / k
    left = max(0, math.ceil((middle - scale + grid.aspect) / grid.dx - 0.5))
    right = min(grid.cols, math.floor((middle + scale + grid.aspect) / grid.dx - 0.5) + 1)
    top = max(0, math.ceil((center - stretch * scale + 1.0) / grid.dy - 0.5))
    bottom = min(grid.rows, math.floor((center + stretch * scale + 1.0) / grid.dy - 0.5) + 1)
    if left >= right or top >= bottom:
        return None
    window = np.s_[top:bottom, left:right]
    shown = np.broadcast_to(view.dist[left:right] > depth, (bottom - top, right - left))
    if not shown.any():
        return None
    u, v = (grid.x[window] - middle) / scale, (grid.y[window] - center) / scale
    return Sprite(window, u.astype(np.float32), v.astype(np.float32), shown, depth, scale)
