"""The Still One. It looks like the wall because it is drawn as the wall.

It stands on one tile and is solid there, so the picture shows a block of the same bricks as
everywhere. Light freezes it. While no light is on it, it changes to the next tile, one step
at a time, and neither the tile it leaves nor the one it enters may be lit: nobody ever sees it
move. ``alarm`` is the warning: it grows while the player is near and the dark is around it.
"""

import math
from dataclasses import dataclass

from glyphforge.core.grid import Grid
from glyphforge.world import Camera, look, sees, steps_to

from . import tuning as T

RAYS = 224  # columns of the coarse picture that decides what the lantern shows
HALF_TILE = 0.5


@dataclass
class Still:
    """Everything about it. Plain numbers, so it can be saved."""

    x: float  # always the middle of a tile
    y: float
    waited: float = 0.0  # seconds without light since its last step
    alarm: float = 0.0  # 0..1; at 1 it takes the player
    warned: bool = False  # the warning was announced
    lit: bool = False

    def step(self, dt, level, doors, player, eyes, lamps, fov, aspect, other=None):
        """One tick. Returns "step", "warn", "take" or None.

        ``eyes`` are the (x, y, angle) from which the player looks in this tick and the one
        before, ``lamps`` are (x, y, radius) of lights that stay where they are.
        ``other`` is where the Eye is.
        """
        here, you = (self.x, self.y), (player.x, player.y)
        world = doors.sight
        doors.block = None
        free = doors.sight  # without its own body, for lines that end in it
        doors.block = here

        def shown(place):
            if any(math.dist(place, p[:2]) < p[2] and sees(free, p[:2], place) for p in lamps):
                return True
            if not player.lit or math.dist(place, you) > T.LIGHT_RADIUS + HALF_TILE:
                return False
            return any(in_picture(doors, place, eye, fov, aspect) for eye in eyes)

        self.lit = shown(here)
        doors.block = here
        if self.lit:
            self.waited = self.alarm = 0.0
            self.warned = False
            return None
        near = math.dist(here, you) < T.STILL_NEAR and sees(free, you, here)
        if near:
            self.alarm += dt / T.STILL_WARNING
            if self.alarm >= 1.0:
                return "take"
            if not self.warned:
                self.warned = True
                return "warn"
            return None  # it does not step while it reaches for you
        self.alarm = max(0.0, self.alarm - 2.0 * dt / T.STILL_WARNING)
        if self.alarm == 0.0:
            self.warned = False
        self.waited += dt
        if self.waited < T.STILL_STEP:
            return None
        goal = self.next_tile(level, world, you, shown, other)
        doors.block = here
        if goal is None:
            return None
        (self.x, self.y), self.waited = goal, 0.0
        doors.block = goal
        return "step"

    def next_tile(self, level, world, you, shown, other):
        """A neighbor that is closer to the player, free and dark, or None. It opens no doors
        and never stands on what the player needs."""
        steps = steps_to(level.map, you)
        row, col = level.map.tile(self.x, self.y)
        if not 0 < steps[row, col] <= T.STILL_SENSES:
            return None
        ways = []
        for r, c in ((row, col + 1), (row + 1, col), (row, col - 1), (row - 1, col)):
            place = (c + 0.5, r + 0.5)
            if world.blocked(r, c) or not 0 <= steps[r, c] < steps[row, col]:
                continue
            if max(abs(place[0] - you[0]), abs(place[1] - you[1])) < HALF_TILE + T.BODY + 0.05:
                continue  # it never closes around somebody
            if other and math.dist(place, other) < 1.2:
                continue
            if place != level.doorstep and place not in level.doors and place not in level.seals:
                ways.append((math.dist(place, you), place))
        for _, place in sorted(ways):
            if not shown(place):
                return place
        return None


def in_picture(doors, place, eye, fov, aspect):
    """True if a block at ``place`` would be on the screen, even a sliver of it."""
    doors.block = place
    world = doors.sight
    row, col = world.tile(*place)
    if world.blocked(*world.tile(*eye[:2])):
        return True  # somebody stands there
    grid = Grid(1, RAYS, aspect * 1.08, *coarse(aspect * 1.08))
    view = look(world, Camera(*eye, fov), grid)
    return bool(((view.row == row) & (view.col == col)).any())


_COARSE = {}


def coarse(aspect):
    """(1, RAYS) float32 x and y of a grid with one row; kept, windows seldom change."""
    if aspect not in _COARSE:
        _COARSE.clear()
        whole = Grid.create(1, RAYS, (1, 1))
        x = whole.x * (aspect / whole.aspect)
        _COARSE[aspect] = (x.astype(whole.x.dtype), whole.y)
    return _COARSE[aspect]
