"""The Eye. It only knows what it saw or heard.

patrol      drifts from waypoint to waypoint and looks around
suspicious  stops and stares at where something was
hunt        goes for the player
search      looks around at the last place it knows, then at corners nearby
chase       the end of the last level: it always knows where the player is

``focus`` is the warning: it grows only while the Eye sees the player, the pupil and the light
show it, and no hunt starts before it is full.
"""

import math
from dataclasses import dataclass, field

from glyphforge.fields import angle_between
from glyphforge.world import clear, path, sees, slide, steps_to

from . import tuning as T

BODY = 0.30  # half width when it squeezes through doors
ARRIVED = 0.2
TURN = {
    "patrol": 2.2,
    "suspicious": 5.0,
    "hunt": 7.0,
    "search": 3.2,
    "chase": 7.0,
}  # radians per second
SWEEP = {"patrol": 0.85, "suspicious": 0.0, "hunt": 0.0, "search": 1.25, "chase": 0.0}  # radians
SWEEP_FREQ = 0.23  # Hz


@dataclass
class Eye:
    """Everything about the Eye. Plain numbers and lists, so it can be saved."""

    x: float
    y: float
    state: str = "patrol"
    time: float = 0.0  # seconds in this state
    heading: float = math.pi  # where it is going
    gaze: float = math.pi  # where it looks
    focus: float = 0.0  # 0..1, see above
    seeing: bool = False
    unseen: float = 99.0  # seconds since it saw the player
    known: list = field(default_factory=lambda: [0.0, 0.0])  # last place seen or heard
    source: str = "light"  # what made it suspicious: "light" or "noise"
    waypoint: int = 0
    rest: float = 0.0
    corners: list = field(default_factory=list)  # still to check
    looked: float = 0.0  # seconds of the search spent looking
    clock: float = 0.0

    # -- senses ------------------------------------------------------------------------

    def sees(self, world, player, lamplit=False, dark=None):
        """In reach, inside the cone of its gaze, and no wall in between."""
        dx, dy = player.x - self.x, player.y - self.y
        away = math.hypot(dx, dy)
        reach = T.NOTICE_LIT if player.lit else dark or T.NOTICE_DARK
        if away > (max(reach, T.NOTICE_LAMP) if lamplit else reach):
            return False
        off = abs(angle_between(math.atan2(dy, dx), self.gaze))
        if off > math.radians(T.VIEW_ANGLE) / 2.0 and away > T.TOUCH:
            return False
        return sees(world, (self.x, self.y), (player.x, player.y))

    def hears(self, world, place, reach):
        """Sound goes around corners: the way counts, not the straight line."""
        steps = steps_to(world, place)[world.tile(self.x, self.y)]
        return 0 <= steps <= reach

    # -- one tick ----------------------------------------------------------------------

    def step(self, dt, level, doors, player, noise, rng, lamplit=False, noise_at=None, dark=None):
        """Sense, decide, move. ``noise`` is how many tiles away one hears the player now;
        ``lamplit`` says that the light of a lamp falls on the player. A noise somewhere else
        has its place in ``noise_at``. ``dark`` replaces how far it sees without a lantern."""
        world, self.doors = level.map, doors
        place = (player.x, player.y)
        noise_at = noise_at or place
        self.clock += dt
        self.time += dt
        self.seeing = self.sees(doors.sight, player, lamplit, dark)
        heard = noise > 0.0 and self.hears(world, noise_at, noise)
        if self.state == "chase":
            self.known = list(place)
        elif self.seeing or heard:
            self.known = list(place if self.seeing else noise_at)
        self.unseen = 0.0 if self.seeing else self.unseen + dt
        change = 1.0 / max(T.WARNING, T.FAIR) if self.seeing else -1.0 / T.FORGETS
        if self.state not in ("hunt", "chase"):
            self.focus = min(1.0, max(0.0, self.focus + change * dt))
        getattr(self, self.state)(dt, level, heard, rng)
        self.look(dt)

    def go(self, state):
        """Change state."""
        self.state, self.time = state, 0.0

    def patrol(self, dt, level, heard, rng):
        if self.seeing or heard:
            self.source = "light" if self.seeing else "noise"
            self.go("suspicious")
            return
        if self.rest > 0.0:
            self.rest -= dt
            return
        if self.walk(dt, self.doors.ways, level.waypoints[self.waypoint], T.PATROL_SPEED):
            self.waypoint = (self.waypoint + 1) % len(level.waypoints)
            self.rest = T.REST

    def suspicious(self, dt, level, heard, rng):
        if self.focus >= 1.0:
            self.go("hunt")
        elif self.seeing:
            self.source, self.time = "light", 0.0
        elif heard and self.source == "light":
            self.source, self.time = "noise", 0.0
        elif self.source == "noise" and self.time >= T.LISTENS:
            self.begin_search(level, rng)
        elif self.source == "light" and self.time >= T.SUSPICIOUS:
            self.back_to_patrol(level)

    def hunt(self, dt, level, heard, rng):
        arrived = self.walk(dt, self.doors.ways, self.known, T.HUNT_SPEED)
        if self.unseen > T.LOSES or (arrived and not self.seeing):
            self.focus = 0.5
            self.begin_search(level, rng)

    def chase(self, dt, level, heard, rng):
        self.focus = 1.0
        if self.time > T.CHASE_WAIT:
            self.walk(dt, self.doors.ways, self.known, T.CHASE_SPEED)

    def search(self, dt, level, heard, rng):
        if self.focus >= 1.0:
            self.go("hunt")
            return
        if self.seeing:
            return  # it stops and stares: the warning
        if heard:
            self.begin_search(level, rng)
        target = self.corners[0] if self.corners else (self.x, self.y)
        if self.rest > 0.0:
            self.rest -= dt
            self.looked += dt
        elif self.walk(dt, self.doors.ways, target, T.SEARCH_SPEED):
            self.corners = self.corners[1:]
            self.rest = T.REST
        elif self.looked > 0.0:
            self.looked += dt  # the time runs from the moment it has reached the place
        if self.looked >= T.SEARCH:
            self.back_to_patrol(level)

    def begin_search(self, level, rng):
        """Go to the last known place first, then to hidden places close to it."""
        world, known = level.map, tuple(self.known)
        steps = steps_to(world, known)
        rows, cols = ((steps >= 2) & (steps <= 6)).nonzero()
        near = [(float(c) + 0.5, float(r) + 0.5) for r, c in zip(rows, cols, strict=True)]
        hidden = [p for p in near if not sees(world, known, p)] or near
        picked = rng.permutation(len(hidden))[: T.CORNERS]
        corners = sorted((hidden[i] for i in picked), key=lambda p: steps[world.tile(*p)])
        self.corners = [list(known), *map(list, corners)]
        self.looked = self.rest = 0.0
        self.go("search")

    def back_to_patrol(self, level):
        """Carry on with the nearest waypoint."""
        steps = steps_to(level.map, (self.x, self.y))
        near = [steps[level.map.tile(*p)] for p in level.waypoints]
        self.waypoint = near.index(min(near))
        self.rest = 0.0
        self.go("patrol")

    # -- moving ------------------------------------------------------------------------

    def walk(self, dt, world, goal, speed):
        """Drift towards a place around all walls. True when it is there."""
        here, goal = (self.x, self.y), tuple(goal)
        if math.dist(here, goal) < ARRIVED:
            return True
        aim = goal
        if not clear(world, here, goal, BODY):
            # Cut corners: aim for the farthest tile of the way that can be reached directly.
            way = path(world, here, goal)[1:9]
            if not way:
                return True
            aim = next((p for p in reversed(way) if clear(world, here, p, BODY)), way[0])
        dx, dy = aim[0] - self.x, aim[1] - self.y
        away = math.hypot(dx, dy)
        go = min(speed * dt, away) / max(away, 1e-6)
        x, y = slide(self.doors.bodies, self.x, self.y, dx * go, dy * go, BODY)
        stuck = math.hypot(x - self.x, y - self.y) < 0.05 * speed * dt
        self.x, self.y, self.heading = x, y, math.atan2(dy, dx)
        return stuck and math.dist((x, y), goal) < 2.0 * ARRIVED

    def look(self, dt):
        """Turn the gaze: to what it knows about, or from side to side along its way."""
        if self.seeing or self.state in ("suspicious", "hunt", "chase"):
            wanted = math.atan2(self.known[1] - self.y, self.known[0] - self.x)
        else:
            swing = math.sin(2.0 * math.pi * SWEEP_FREQ * self.clock)
            wanted = self.heading + SWEEP[self.state] * swing
        most = TURN[self.state] * dt
        self.gaze += min(most, max(-most, float(angle_between(wanted, self.gaze))))
