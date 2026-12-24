"""How the world looks. It only reads the state it is given.

Warm light is the player, red is the Eye, yellow a lamp, pale is what the player wants. One
brightness per cell picks the character and dims the color; where no light falls the cell stays
empty. The look follows docs/look/dungeon_look.py.
"""

import math
from dataclasses import replace

import numpy as np

from glyphforge import RAMPS, Shading, encode
from glyphforge import fields as F
from glyphforge.bodies.eye import HALF, PALETTE, EyeBody, Pose
from glyphforge.world import billboard, lit

from . import tuning as T
from .lamplight import LampLight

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
FLAME = np.array((1.00, 0.84, 0.36), np.float32)  # lamps: yellower than your lantern
STONE_SIZE = 0.17
LAMP_SIZE, LAMP_HEIGHT = 0.46, 0.66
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
        self.shadows = level.map  # what stops lamps
        self.eye = EyeBody(seed)
        self.cone = None  # (grid, brightness), see beam
        self.edge = None  # (rows, cols) bool, the lower ends of moving doors
        self.lamplight = LampLight(level.lamps)
        self.door_tiles = [level.map.tile(*p) for p in level.doors]

    def world(self, view, lantern, lights, lamps=()):
        """Walls and floor. ``lights`` are (x, y, strength, radius, color), ``lamps``
        has the brightness of every lamp of the level. Returns luma, color."""
        wall, depth = view.wall, view.depth
        surface = np.where(wall, self.walls(view), self.floor(view))
        if lantern > 0.0 or self.level.lantern:
            warm = np.clip(1.0 - depth / WARM_REACH, 0.0, 1.0)[..., None]
            color = np.where(wall[..., None], F.mix(BONE, WARM, warm), FLOOR)
        else:  # broken for good: each light brings its own color
            color = np.zeros((*surface.shape, 3), np.float32)
        if lantern > 0.0:
            light = lantern * T.LIGHT * self.beam(view.grid) / (1.0 + T.FALLOFF * depth * depth)
            light *= F.smoothstep(T.LIGHT_RADIUS, 0.55 * T.LIGHT_RADIUS, depth)
            luma = surface * light
        else:
            luma = np.zeros_like(surface)
        for px, py, strength, radius, tint in lights:
            luma, color = self.shine(view, surface, luma, color, (px, py), strength, radius, tint)
        found = self.lamplight.on(view, self.shadows, lamps)
        if found is not None:
            self.add(surface, luma, color, *found, FLAME)
        return luma, color

    def beam(self, grid):
        """(rows, cols) shape of the lantern's light on the screen, kept for the next frame."""
        if self.cone is None or self.cone[0] is not grid:
            x = grid.x / (16.0 / 9.0)
            shape = np.exp(-((x * T.BEAM[0]) ** 2 + (grid.y * T.BEAM[1]) ** 2))
            self.cone = (grid, shape)
        return self.cone[1]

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
        for row, col in self.door_tiles:
            here = (view.row == row) & (view.col == col)
            if here.any():
                here = np.broadcast_to(here, v.shape)
                bricks[here] = self.stone(np.broadcast_to(u, v.shape)[here], v[here])
        rim = view.rim() | view.corner
        return np.where(rim if self.edge is None else rim | self.edge, np.float32(RIM), bricks)

    def stone(self, u, v):
        """The surface of a door: smooth, with upright grooves, unlike any brick."""
        groove = np.abs((u * 4.0) % 1.0 - 0.5) > 0.36
        smooth = 0.62 + 0.08 * grain(u * 9.0, v * 30.0)
        return np.where(groove, np.float32(0.16), smooth)

    def hang(self, view, slabs, doors):
        """Put doors on their way up or down into the view, in front of what is behind them.

        ``slabs`` is the view with these doors shut, ``doors`` has (place, raised 0..1).
        Returns the view for :meth:`world`, whose walls now differ from cell to cell, and for
        every door its place and the (rows, cols) bool cells that show it.
        """
        self.edge = np.zeros(view.wall.shape, bool)
        shown, every = [], np.zeros(view.wall.shape, bool)
        thick = 1.3 * view.grid.dy * view.camera.slope * slabs.dist
        for place, raised in doors:
            row, col = self.level.map.tile(*place)
            here = (slabs.row == row) & (slabs.col == col)
            shows = here & slabs.wall & (slabs.v < 1.0 - raised)
            if shows.any():
                shown.append((place, shows))
                every |= shows
                self.edge |= shows & (slabs.v > 1.0 - raised - thick)
        names = ("dist", "side", "row", "col", "corner", "v", "wall", "floor", "depth")
        mixed = {k: np.where(every, getattr(slabs, k), getattr(view, k)) for k in names}
        return replace(view, **mixed), shown

    def floor(self, view):
        """(rows, cols) brightness of the floor; the ceiling is always empty."""
        below = np.s_[view.grid.rows // 2 :]  # the horizon never leaves the middle
        x, y, depth = view.x[below], view.y[below], view.depth[below]
        line = (np.abs(x * 2.0 % 1.0 - 0.5) > 0.45) | (np.abs(y * 2.0 % 1.0 - 0.5) > 0.45)
        fine = F.smoothstep(9.0, 4.0, depth)
        base, rough = FLOOR_LUMA
        luma = base + rough * grain(x * 14.0, y * 14.0)
        out = np.zeros(view.floor.shape, np.float32)
        out[below] = luma * (1.0 - (1.0 - TILE_LINE) * fine * line) * view.floor[below]
        return out

    def shine(self, view, surface, luma, color, place, strength, radius, tint):
        """Add a small lamp somewhere in the world. Walls throw shadows."""
        if not self.in_view(view, place, radius):
            return luma, color
        dx, dy = view.x - place[0], view.y - place[1]
        away = dx * dx + dy * dy
        near = (away < 0.85 * radius * radius) & (view.wall | view.floor)  # beyond: too weak
        at = np.nonzero(near)
        if len(at[0]) == 0:
            return luma, color
        at = self.reached(view, place, at)
        fall = np.maximum(1.0 - away[at] / (radius * radius), 0.0) ** 2
        self.add(surface, luma, color, at, strength * fall, tint)
        return luma, color

    def add(self, surface, luma, color, at, light, tint):
        """Let light fall on the cells ``at``. Changes luma and color."""
        # Floors are dark by themselves; under a lamp they still show it.
        extra = light * (0.12 + 0.55 * surface[at])
        total = luma[at] + extra
        share = extra / np.maximum(total, 1e-4)
        luma[at] = total
        color[at] = F.mix(color[at], tint, np.minimum(1.6 * share, 1.0)[:, None])

    def reached(self, view, place, at):
        """The cells of ``at`` (rows, cols) that no wall hides from a lamp."""
        x, y = view.x, view.y
        if view.dist.ndim > 1:  # with moving doors a column shows more than one wall
            keep = lit(self.shadows, place, x[at], y[at], steps=10)
            return at[0][keep], at[1][keep]
        # All cells of a wall column show the same place on the map: one line is enough.
        wall = view.wall[at]
        keep = np.empty(len(wall), bool)
        columns, first, which = np.unique(at[1][wall], return_index=True, return_inverse=True)
        if len(columns):
            one = at[0][wall][first], columns
            keep[wall] = lit(self.shadows, place, x[one], y[one], steps=10)[which]
        floor = at[0][~wall], at[1][~wall]
        keep[~wall] = lit(self.shadows, place, x[floor], y[floor], steps=10)
        return at[0][keep], at[1][keep]

    def in_view(self, view, place, radius):
        """False if a lamp surely lights nothing on the screen: behind, beside or too far."""
        camera = view.camera
        c, s = math.cos(camera.angle), math.sin(camera.angle)
        dx, dy = place[0] - camera.x, place[1] - camera.y
        ahead, aside = dx * c + dy * s, abs(dy * c - dx * s)
        wide = camera.slope * view.grid.aspect  # half the picture at depth 1
        if ahead < -radius or ahead - radius > float(view.dist.max()):
            return False
        return aside - wide * ahead < radius * math.hypot(1.0, wide)

    def gate(self, view, luma, color, lantern, glow):
        """The exit: bars in the wall. ``glow`` has one value per seal, 0 locked .. 1 shining;
        each seal lights its share of the bars, from one side to the other."""
        row, col = self.level.map.tile(*self.level.exit)
        here = (view.row == row) & (view.col == col)
        if not here.any():
            return luma, color
        cols = np.nonzero(here)[0]
        window = np.s_[:, cols]
        wall = view.wall[window]
        along = np.clip(view.u[cols] - np.floor(view.u[cols]), 0.0, 0.999)
        glow = np.array(glow, np.float32)[(along * len(glow)).astype(np.int32)]  # (cols,)
        bar = np.abs((view.u[cols] * 6.0) % 1.0 - 0.5) > 0.22
        rail = np.abs(view.v[window] - 0.5) < 0.04
        shape = np.where(bar | rail | view.rim()[window], 1.0, 0.0).astype(np.float32)
        shine = np.minimum(1.0, luma[window] * 1.5) if lantern else 0.0
        own = glow * (0.85 - 0.45 * view.v[window])
        value = np.where(shape > 0.0, np.maximum(shine, own), own * 0.45)
        luma[window] = np.where(wall, value, luma[window])
        color[window] = np.where(wall[..., None], F.mix(BONE, PALE, glow[:, None]), color[window])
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

    def stone_at(self, view, luma, color, place, height, light):
        """A stone on the floor or in the air, with this much ``light`` on it, 0..1."""
        sprite = billboard(view, *place, STONE_SIZE, 0.45 * STONE_SIZE + height)
        if sprite is None:
            return
        u, v, window = sprite.u, sprite.v, sprite.window
        body = (u * u + (1.25 * v) ** 2 < 1.0) & (sprite.visible > 0.0)
        # Red light of the Eye is not in ``light``, but it shows on the floor around it.
        light = min(1.0, max(light, 5.0 * float(luma[window].mean())))
        shade = np.clip(0.75 - 0.35 * v - 0.25 * u, 0.0, 1.0) * light
        luma[window] = np.where(body, shade, luma[window])
        color[window] = np.where(body[..., None], BONE, color[window])

    def lamp(self, view, luma, color, place, burns, ducks, t):
        """An iron cage with a flame. ``burns`` 1 .. 0 out; ``ducks`` 0..1, the flame shrinks
        away from somebody who could put it out."""
        sprite = billboard(view, *place, LAMP_SIZE, LAMP_HEIGHT)
        if sprite is None:
            return
        u, v, window = sprite.u, sprite.v, sprite.window
        soft = 1.2 * view.grid.dy / sprite.scale  # about one cell
        body = (np.abs(u) < 0.62) & (np.abs(v) < 0.95) & (sprite.visible > 0.0)
        cage = body & ((np.abs(v) > 0.95 - soft) | (np.abs(u) > 0.62 - soft))
        behind = luma[window]
        iron = np.where(body, np.where(cage, np.minimum(1.3 * behind, 0.7), 0.3 * behind), behind)
        shiver = (0.10 + 0.25 * ducks) * math.sin(13.0 * t) * math.sin(7.7 * t + 2.0)
        tall = (0.72 - 0.38 * ducks + shiver * 0.5) * burns
        high = (0.62 - v) / max(1.2 * tall, 1e-3)  # 0 at the foot of the flame, 1 at its tip
        wide = 0.40 * np.sqrt(np.clip(high * 3.0, 0.0, 1.0)) * np.clip(1.0 - high, 0.0, 1.0)
        fire = F.smoothstep(soft, 0.0, np.abs(u - 0.15 * shiver * high) - wide) * (high > 0.0)
        fire = fire * (high < 1.0) * body * burns
        luma[window] = np.maximum(iron, np.maximum(fire, 0.8 * cage * burns))
        color[window] = F.mix(color[window], FLAME, np.where(body, burns, 0.0)[..., None])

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


def tremble(view, luma, color, side, away, strength, t):
    """The warning of the Still One: characters around it shiver, even in the dark.

    ``side`` is its direction, 0 straight ahead; behind you it shows at the edge of the picture.
    """
    grid, camera = view.grid, view.camera
    ahead = max(away * math.cos(side), 0.05)
    across = away * math.sin(side) / (ahead * camera.slope)
    if math.cos(side) <= 0.0:
        across = math.copysign(9.0, math.sin(side))
    wide = min(0.6 / (max(away, 0.7) * camera.slope), 0.8)
    middle = max(-grid.aspect, min(grid.aspect, across))
    tall = min(0.62 / (max(away, 0.7) * camera.slope), 1.0)
    near = np.exp(-(((grid.x - middle) / wide) ** 4) - (grid.y / tall) ** 6)
    beat = int(t * 24.0)
    cols, rows = np.meshgrid(np.arange(grid.cols), np.arange(grid.rows))
    pick = grain(cols + 31 * beat, rows + 17 * beat)
    on = pick < 0.34 * strength * near
    luma[on] = np.maximum(luma[on], 0.16 + 0.9 * pick[on])
    color[on] = BONE


def pose_of(eye, player, blood, t, lids=1.0):
    """How the Eye looks from where the player stands.

    Its iris faces the player only while it looks there; when it looks away, only the white
    of the ball is left to see. ``lids`` 0 is shut.
    """
    towards = math.atan2(player[1] - eye.y, player[0] - eye.x)
    off = float(F.angle_between(eye.gaze, towards)) / math.pi  # -1..1, 0 looks at you
    pupil = F.mix(T.PUPIL_WIDE, T.PUPIL_NARROW, eye.focus)
    return Pose(
        gaze=(-2.1 * off, 0.05 * math.sin(0.7 * t)),
        pupil=pupil,
        upper=(0.80 + 0.20 * eye.focus) * lids,
        lower=(0.80 + 0.20 * eye.focus) * lids,
        blood=0.15 + blood * eye.focus,
        breath=math.sin(1.1 * t),
    )


def finish(luma, color, bright=1.0, words=()):
    """Dim the colors, round to the nearest character, and write ``words`` in the middle.

    ``words`` are (row, text, color).
    """
    luma = np.clip(luma, 0.0, 1.0) * np.float32(bright)
    level = DIMMEST + (1.0 - DIMMEST) * F.smoothstep(0.05, 0.75, luma)
    color = color * level[..., None]
    luma = (luma * (STEPS - 1) + 0.5) / STEPS
    override = None
    if words:
        rows, cols = luma.shape
        override = np.full(luma.shape, -1, np.int32)
        for row, text, tint in words:
            text = f" {text} "[:cols]
            left = (cols - len(text)) // 2
            at = np.s_[max(0, min(rows - 1, row)), left : left + len(text)]
            override[at], color[at] = encode(text), tint
    return Shading(luma=luma, color=color, glyph_override=override, palette=PALETTE)


LETTERS = {  # five by five
    "L": "#....#....#....#....#####",
    "I": "#####..#....#....#..#####",
    "D": "####.#...##...##...#####.",
    "E": "######....####.#....#####",
    "S": ".#####.....###.....#####.",
}
NAME = "LIDLESS"


def title(ctx, body, stare, lit, words):
    """The Eye over the name of the game. It follows ``stare``; dark while not ``lit``."""
    grid, t = ctx.grid, ctx.t
    blink = F.smoothstep(0.10, 0.0, abs((t + 1.0) % 7.0 - 6.8))
    lids = 0.92 * (1.0 - float(blink))
    pose = Pose(tuple(stare), 0.34 + 0.02 * math.sin(0.9 * t), lids, lids, 0.45, 0.0)
    scale = 0.60 * min(1.0, grid.aspect / 1.78)
    luma, color, _ = body.opening(grid.x / scale, (grid.y + 0.36) / scale, pose)
    wide = 3 if grid.cols >= 150 else 2 if grid.cols >= 100 else 1  # cells per dot
    dots = np.array([[c == "#" for c in LETTERS[k]] for k in NAME]).reshape(len(NAME), 5, 5)
    dots = np.pad(dots, ((0, 0), (0, 0), (0, 1)))  # a gap after every letter
    name = np.concatenate(list(dots), axis=1)[:, :-1].repeat(wide, axis=1)
    top, left = int(0.60 * grid.rows), (grid.cols - name.shape[1]) // 2
    if left >= 0 and top + 5 <= grid.rows:
        at = np.s_[top : top + 5, left : left + name.shape[1]]
        luma[at] = np.where(name, np.float32(0.95), np.float32(0.0))
        color[at] = BONE
    return finish(luma, color, 1.0 if lit else 0.22, words)
