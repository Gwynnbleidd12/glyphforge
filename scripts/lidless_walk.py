"""A player made of code: walks LIDLESS from start to exit. Used by tests and for videos.

It presses the same keys and moves the same mouse as a person. It knows the map, and it
looks at where the Eye is only to decide when to stand still in the dark.
"""

import math
import sys
from pathlib import Path

from glyphforge.fields import angle_between
from glyphforge.input.state import InputState
from glyphforge.world import path, steps_to

ROOT = Path(__file__).resolve().parents[1]
SCENE = ROOT / "games" / "lidless" / "scene.py"


class Walker:
    """An input source. Give it the scene with :meth:`play` before the first tick."""

    def __init__(self, careful=True, lantern=False, run=False):
        self.careful, self.lantern, self.run = careful, lantern, run

    def play(self, scene):
        """Which scene to look at."""
        self.scene = scene
        self.parts = sys.modules[type(scene).__module__]
        self.backing = 0

    @property
    def level(self):
        return self.scene.level

    def take(self, tick):
        scene = self.scene
        if scene.menu.screen != "play":
            return InputState(keys_pressed=frozenset({"enter"} if tick % 30 == 0 else ()))
        player, eye, world = scene.player, scene.eye, self.level.map
        here = (player.x, player.y)
        pressed = {"f"} if player.lit != self.lantern and tick % 2 else set()
        if scene.phase != "play":
            return InputState()
        left = [p for p, t in zip(self.level.seals, scene.taken, strict=True) if not t]
        steps = steps_to(world, here)
        goal = min(left, key=lambda p: steps[world.tile(*p)]) if left else self.level.doorstep
        away = math.dist(here, (eye.x, eye.y))
        keys = {"w"}
        if self.careful and away < 5.5:
            # Do not walk into it: if the way leads closer, wait for it to pass or go back.
            way = path(world, here, goal)[:4]
            if way and math.dist(way[-1], (eye.x, eye.y)) < away:
                self.backing = 30
        if self.backing > 0:
            self.backing -= 1
            keys = set()
            if away < 4.0:
                goal, keys = self.refuge(here, eye), {"w"}
        way = path(world, here, goal)
        aim = way[1] if len(way) > 1 else goal
        if goal == self.level.doorstep and not left and len(way) <= 1:
            aim = self.level.exit
        wanted = math.atan2(aim[1] - here[1], aim[0] - here[0])
        turn = float(angle_between(wanted, player.angle))
        if abs(turn) > 0.6:
            keys = set()
        if self.run and keys:
            keys.add("left_shift")
        motion = max(-90.0, min(90.0, 0.35 * turn / self.parts.T.SENSITIVITY))
        down = frozenset(keys | pressed)
        return InputState(look=(motion, 0.0), keys_down=down, keys_pressed=frozenset(pressed))

    def refuge(self, here, eye):
        """The tile a few steps away that is farthest from the Eye."""
        world = self.level.map
        row, col = world.tile(*here)
        best, place = -1.0, here
        for r in range(row - 4, row + 5):
            for c in range(col - 4, col + 5):
                spot = (c + 0.5, r + 0.5)
                if world.blocked(r, c) or not 0 < len(path(world, here, spot)) < 8:
                    continue
                if (far := math.dist(spot, (eye.x, eye.y))) > best:
                    best, place = far, spot
        return place
