"""Reads a level and refuses one that cannot be finished."""

from pathlib import Path

import numpy as np

from glyphforge.world import Map, MapError, steps_to

DIGITS = "0123456789"
HANGS = 0.36  # tiles from the middle of its tile to a lamp
FLAGS = {  # what a level has unless its header says something else
    "eye": "yes",  # "later": it wakes up when the first seal is taken
    "seal": "yes",
    "lantern": "yes",  # "no": it breaks right after the start, only the Eye gives light
    "saves": "no",  # "yes": whoever is caught starts again at the last seal
    "chase": "no",  # "yes": after the last seal the Eye hunts to the gate; the game ends there
}
VALUES = {name: ("yes", "no") for name in FLAGS} | {"eye": ("yes", "no", "later")}


def read_header(text):
    """Split ``name: yes`` lines from the map below them. Returns the flags and the map."""
    flags, lines = dict(FLAGS), text.strip("\n").splitlines()
    while lines and (":" in lines[0] or not lines[0].strip()):
        name, _, value = (part.strip() for part in lines.pop(0).partition(":"))
        if name and (name not in FLAGS or value not in VALUES[name]):
            raise MapError(f"unknown header line {name}: {value}")
        if name:
            flags[name] = value
    flags = {name: value != "no" for name, value in flags.items()} | {
        "late": flags["eye"] == "later"
    }
    return flags, "\n".join(lines)


class Level:
    """A map with one player, one Eye, one exit, at least one seal and two waypoints.

    ``map`` has every door open; see doors.py for the rest. Lines like ``eye: no`` above the
    map change what the level needs, see FLAGS. ``W`` is where the Still One stands at first,
    ``L`` a floor tile with a lamp on the wall next to it, ``O`` a stone.
    """

    def __init__(self, text):
        flags, text = read_header(text)
        self.map = world = Map.parse(text, solid="#X", marks="PESDWLO" + DIGITS)
        needed = [("P", "player"), ("E", "Eye"), ("X", "exit")]
        if not flags["eye"]:
            needed.remove(("E", "Eye"))
            if "E" in world.marks or any(d in world.marks for d in DIGITS):
                raise MapError("the level says eye: no, but has an Eye or waypoints")
        for char, name in needed:
            if len(world.marks.get(char, ())) != 1:
                raise MapError(f"the level needs exactly one {char} ({name})")
        self.player, self.exit = world.marks["P"][0], world.marks["X"][0]
        self.eye = world.marks["E"][0] if flags["eye"] else None
        self.lantern, self.saves = flags["lantern"], flags["saves"]
        self.chase = flags["chase"]
        self.late = flags["late"]  # the Eye wakes up when the first seal is taken
        stills = world.marks.get("W", [])
        if len(stills) > 1:
            raise MapError("the level has more than one W (Still One)")
        self.still = stills[0] if stills else None
        self.seals = world.marks.get("S", [])
        self.doors = world.marks.get("D", [])
        self.stones = world.marks.get("O", [])
        self.lamps = [self._hang(p) for p in world.marks.get("L", [])]
        if flags["seal"] != bool(self.seals):
            if self.seals:
                raise MapError("the level says seal: no, but has one")
            raise MapError("the level needs at least one S (seal)")
        self.waypoints = []
        for digit in DIGITS:
            places = world.marks.get(digit, ())
            if len(places) > 1:
                raise MapError(f"waypoint {digit} is there twice")
            self.waypoints += places
        if flags["eye"] and len(self.waypoints) < 2:
            raise MapError("the Eye needs at least two waypoints (digits)")
        self.steps = steps_to(world, self.player)
        self.doorstep = self._doorstep()
        places = [("seal", place) for place in self.seals]
        places += [("stone", place) for place in self.stones]
        places += [("lamp", place) for place in self.lamps]
        places += [("exit", self.doorstep)]
        places += [("Eye", self.eye)] if self.eye else []
        places += [("Still One", self.still)] if self.still else []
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

    def _hang(self, place):
        """Where a lamp is: in its tile, close to the wall."""
        for x, y in self._beside(*place):
            if self.map.blocked(*self.map.tile(x, y)):
                return place[0] + HANGS * (x - place[0]), place[1] + HANGS * (y - place[1])
        raise MapError("a lamp (L) needs a wall next to it")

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
