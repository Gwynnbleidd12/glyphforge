"""Reads a level and refuses one that cannot be finished."""

from pathlib import Path

import numpy as np

from glyphforge.world import Map, MapError, steps_to

DIGITS = "0123456789"


class Level:
    """A map with one player, one Eye, one exit, at least one seal and two waypoints.

    ``map`` has every door open; see doors.py for the rest.
    """

    def __init__(self, text):
        self.map = world = Map.parse(text, solid="#X", marks="PESD" + DIGITS)
        for char, name in (("P", "player"), ("E", "Eye"), ("X", "exit")):
            if len(world.marks.get(char, ())) != 1:
                raise MapError(f"the level needs exactly one {char} ({name})")
        self.player, self.eye, self.exit = (world.marks[c][0] for c in "PEX")
        self.seals = world.marks.get("S", [])
        self.doors = world.marks.get("D", [])
        if not self.seals:
            raise MapError("the level needs at least one S (seal)")
        self.waypoints = []
        for digit in DIGITS:
            places = world.marks.get(digit, ())
            if len(places) > 1:
                raise MapError(f"waypoint {digit} is there twice")
            self.waypoints += places
        if len(self.waypoints) < 2:
            raise MapError("the Eye needs at least two waypoints (digits)")
        self.steps = steps_to(world, self.player)
        self.doorstep = self._doorstep()
        places = [("seal", place) for place in self.seals]
        places += [("exit", self.doorstep), ("Eye", self.eye)]
        for name, place in places:
            if place is None or self.steps[world.tile(*place)] < 0:
                raise MapError(f"the {name} cannot be reached")
        if any(self.steps[world.tile(*place)] < 0 for place in self.waypoints):
            raise MapError("a waypoint cannot be reached")
        self.start_angle = self._open_side()

    @classmethod
    def load(cls, name):
        """Read a level next to this file. Only while the game is loading."""
        return cls(Path(__file__).with_name(name).read_text(encoding="utf-8"))

    def _beside(self, x, y):
        return [(x + 1, y), (x, y + 1), (x - 1, y), (x, y - 1)]

    def _doorstep(self):
        """The free tile in front of the exit; the exit itself is part of the wall."""
        free = [p for p in self._beside(*self.exit) if not self.map.blocked(*self.map.tile(*p))]
        return free[0] if free else None

    def _open_side(self):
        """The direction with the longest free view, so nobody starts facing a wall."""
        x, y = self.player
        best, angle = -1, 0.0
        for i, (dx, dy) in enumerate(((1, 0), (0, 1), (-1, 0), (0, -1))):
            far = 0
            while not self.map.blocked(*self.map.tile(x + far * dx, y + far * dy)):
                far += 1
            if far > best:
                best, angle = far, i * np.pi / 2.0
        return float(angle)
