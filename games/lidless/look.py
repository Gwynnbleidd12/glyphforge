"""How the world looks. It only reads the state it is given.

Warm light is the player, red is the Eye, pale is what the player wants. One brightness per
cell picks the character and dims the color; where no light falls the cell stays empty. The
look follows docs/look/dungeon_look.py.
"""

import math

import numpy as np

from glyphforge import RAMPS, Shading, encode
from glyphforge import fields as F
from glyphforge.bodies.eye import HALF, PALETTE, EyeBody, Pose
from glyphforge.world import billboard, lit

from . import tuning as T

BONE = np.array((0.80, 0.75, 0.72), np.float32)
WARM = np.array((1.00, 0.62, 0.30), np.float32)
WARM_REACH = 7.0  # tiles; beyond this walls look like cold bone
FLOOR = np.array((0.55, 0.22, 0.20), np.float32)
RED = np.array((1.00, 0.12, 0.14), np.float32)
PALE = np.array((0.72, 0.95, 0.92), np.float32)

RIM = 1.25  # outlines of the walls
SIDE = 0.62  # walls that face north or south are darker
BRICK_ROWS = 5
MORTAR = 0.45
FLOOR_LUMA = (0.20, 0.08)  # base and grain: sparse and dim, so that the walls stand out
TILE_LINE = 0.35
FINEST = (1.3, 2.6)  # a pattern finer than this many cells fades out instead of flickering
DIMMEST = 0.30
STEPS = len(RAMPS["symbols"].chars)
SEAL_SIZE = 0.62
SEAL_GLOW, SEAL_RADIUS = 0.45, 2.4
EYE_UNIT = 2.0 * HALF  # a sprite from corner to corner

_TABLE = np.random.default_rng(3).random((256, 256), dtype=np.float32)


def grain(u, v):
    """Hard-edged random texture, 0..1, one value per unit square."""
    return _TABLE[np.floor(v).astype(np.int32) & 255, np.floor(u).astype(np.int32) & 255]


class Painter:
    """Draws one frame from a view."""

    def __init__(self, level, seed):
        self.level = level
        self.eye = EyeBody(seed)

    def world(self, view, lantern, lights, gate):
        """Walls and floor. ``lights`` are (x, y, strength, radius, color); returns luma, color."""
        wall, depth = view.wall, view.depth
        surface = np.where(wall, self.walls(view), self.floor(view))
        shine, x = lantern * T.LIGHT, view.grid.x / (16.0 / 9.0)
        beam = np.exp(-((x * T.BEAM[0]) ** 2 + (view.grid.y * T.BEAM[1]) ** 2))
        light = shine * beam / (1.0 + T.FALLOFF * depth * depth)
        light *= F.smoothstep(T.LIGHT_RADIUS, 0.55 * T.LIGHT_RADIUS, depth)
        warm = np.clip(1.0 - depth / WARM_REACH, 0.0, 1.0)[..., None]
        color = np.where(wall[..., None], F.mix(BONE, WARM, warm), FLOOR)
        luma = surface * light
        for px, py, strength, radius, tint in lights:
            luma, color = self.shine(view, surface, luma, color, (px, py), strength, radius, tint)
        return self.gate(view, luma, color, lantern, gate)

    def walls(self, view):
        """(rows, cols) brightness of the bricks, before any light."""
        u, v, dist = view.u, view.v, view.dist
        tall = 1.0 / (BRICK_ROWS * view.grid.dy * view.camera.slope * dist)  # cells per brick
        fine = F.smoothstep(*FINEST, tall)
        row = np.floor(v * BRICK_ROWS)
        across = u * 2.0 + (row % 2.0) * 0.5
        mortar = (np.abs((v * BRICK_ROWS) % 1.0 - 0.5) > 0.40) | (np.abs(across % 1.0 - 0.5) > 0.45)
        stone = 0.85 + 0.15 * grain(across + 40.0, row + 9.0)
        rough = 0.92 + 0.16 * grain(u * 26.0, v * 40.0)
        bricks = stone * F.mix(
            0.88, rough * np.where(mortar, np.float32(MORTAR), np.float32(1.0)), fine
        )
        bricks = bricks * np.where(view.side, SIDE, 1.0).astype(np.float32)
        return np.where(view.rim() | view.corner, RIM, bricks)

    def floor(self, view):
        """(rows, cols) brightness of the floor; the ceiling is always empty."""
        x, y, depth = view.x, view.y, view.depth
        line = (np.abs(x * 2.0 % 1.0 - 0.5) > 0.45) | (np.abs(y * 2.0 % 1.0 - 0.5) > 0.45)
        fine = F.smoothstep(9.0, 4.0, depth)
        base, rough = FLOOR_LUMA
        luma = base + rough * grain(x * 14.0, y * 14.0)
        return luma * (1.0 - (1.0 - TILE_LINE) * fine * line) * view.floor

    def shine(self, view, surface, luma, color, place, strength, radius, tint):
        """Add a small lamp somewhere in the world. Walls throw shadows."""
        dx, dy = view.x - place[0], view.y - place[1]
        away = dx * dx + dy * dy
        near = (away < 0.85 * radius * radius) & (view.wall | view.floor)  # beyond: too weak
        at = np.nonzero(near)
        if len(at[0]) == 0:
            return luma, color
        reaches = lit(self.level.map, place, view.x[at], view.y[at], steps=10)
        fall = np.maximum(1.0 - away[at] / (radius * radius), 0.0) ** 2
        # Floors are dark by themselves; under a lamp they still show it.
        extra = strength * fall * reaches * (0.12 + 0.55 * surface[at])
        total = luma[at] + extra
        share = extra / np.maximum(total, 1e-4)
        luma[at] = total
        color[at] = F.mix(color[at], tint, np.minimum(1.6 * share, 1.0)[:, None])
        return luma, color

    def gate(self, view, luma, color, lantern, glow):
        """The exit: bars in the wall. ``glow`` 0 shut .. 1 open and shining."""
        row, col = self.level.map.tile(*self.level.exit)
        here = (view.row == row) & (view.col == col)
        if not here.any():
            return luma, color
        cols = np.nonzero(here)[0]
        window = np.s_[:, cols]
        wall = view.wall[window]
        bar = np.abs((view.u[cols] * 6.0) % 1.0 - 0.5) > 0.22
        rail = np.abs(view.v[window] - 0.5) < 0.04
        shape = np.where(bar | rail | view.rim()[window], 1.0, 0.0).astype(np.float32)
        shine = np.minimum(1.0, luma[window] * 1.5) if lantern else 0.0
        own = glow * (0.85 - 0.45 * view.v[window])
        value = np.where(shape > 0.0, np.maximum(shine, own), own * 0.45)
        luma[window] = np.where(wall, value, luma[window])
        color[window] = np.where(wall[..., None], F.mix(BONE, PALE, glow), color[window])
        return luma, color

    def seal(self, view, luma, color, place, t):
        """A pale ring around a shut eye, turning in the air."""
        height = 0.5 + 0.04 * math.sin(1.7 * t)
        sprite = billboard(view, *place, SEAL_SIZE, height)
        if sprite is None:
            return
        u, v, window = sprite.u, sprite.v, sprite.window
        soft = 1.2 * view.grid.dy / sprite.scale  # about one cell
        r = F.length(u, v)
        ring = F.smoothstep(0.10 + soft, 0.10, np.abs(r - 0.82))
        lid = F.smoothstep(0.07 + soft, 0.07, np.abs(v - 0.30 * (1.0 - (u / 0.5) ** 2)))
        shape = np.maximum(ring, lid * (np.abs(u) < 0.5)) * sprite.visible
        shape *= 0.85 + 0.15 * math.sin(3.1 * t)
        behind = luma[window] * (1.0 - 0.9 * (r < 0.9 + soft) * sprite.visible)
        luma[window] = np.maximum(behind, shape)
        color[window] = F.mix(color[window], PALE, np.minimum(shape * 2.0, 1.0)[..., None])

    def creature(self, view, luma, color, place, pose, t):
        """The Eye, hanging in the room."""
        height = 0.52 + 0.03 * math.sin(1.1 * t)
        sprite = billboard(view, *place, T.EYE_SIZE, height, stretch=0.62)
        if sprite is None:
            return
        unit = np.float32(0.5 * EYE_UNIT)
        ball, tint, shows = self.eye.opening(sprite.u * unit, sprite.v * unit, pose)
        shows = shows * sprite.visible
        window = sprite.window
        luma[window] = F.mix(luma[window], ball * sprite.visible, shows)
        color[window] = np.where(shows[..., None] > 0.0, tint, color[window])

    def swallow(self, grid, luma, color, pose, scale):
        """The Eye over everything, ``scale`` 1 fills a 16:9 picture."""
        ball, tint, shows = self.eye.opening(grid.x / scale, grid.y / scale, pose)
        return F.mix(luma, ball, shows), np.where(shows[..., None] > 0.0, tint, color)


def pose_of(eye, player, blood, t):
    """How the Eye looks from where the player stands.

    Its iris faces the player only while it looks there; when it looks away, only the white
    of the ball is left to see.
    """
    towards = math.atan2(player[1] - eye.y, player[0] - eye.x)
    off = float(F.angle_between(eye.gaze, towards)) / math.pi  # -1..1, 0 looks at you
    pupil = F.mix(T.PUPIL_WIDE, T.PUPIL_NARROW, eye.focus)
    return Pose(
        gaze=(-2.1 * off, 0.05 * math.sin(0.7 * t)),
        pupil=pupil,
        upper=0.80 + 0.20 * eye.focus,
        lower=0.80 + 0.20 * eye.focus,
        blood=0.15 + blood * eye.focus,
        breath=math.sin(1.1 * t),
    )


def finish(luma, color, bright=1.0, text=""):
    """Dim the colors, round to the nearest character, and write ``text`` in the middle."""
    luma = np.clip(luma, 0.0, 1.0) * np.float32(bright)
    level = DIMMEST + (1.0 - DIMMEST) * F.smoothstep(0.05, 0.75, luma)
    color = color * level[..., None]
    luma = (luma * (STEPS - 1) + 0.5) / STEPS
    override = None
    if text:
        rows, cols = luma.shape
        override = np.full(luma.shape, -1, np.int32)
        at = np.s_[rows // 2, (cols - len(text)) // 2 : (cols - len(text)) // 2 + len(text)]
        override[at], color[at] = encode(text), PALE
    return Shading(luma=luma, color=color, glyph_override=override, palette=PALETTE)
