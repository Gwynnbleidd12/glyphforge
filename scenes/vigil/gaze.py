"""Where the eye looks. It moves like a real one: it rests, then jumps, and never glides.

Knows nothing about drawing, so it can be tested alone. Directions are gaze units: (0, 0) is
straight ahead and length 1 is as far as the eye turns.
"""

import math

from glyphforge.react import After, Spring2

REACH = (1.05, 0.62)  # a cursor this far from the center (eye units) turns the eye by 76 %
JUMP_FREQ = 13.0  # Hz; how fast one jump is
JUMP_DAMPING = 0.78  # below 1 it lands with a tiny overshoot
REACTION = (0.08, 0.15)  # seconds from noticing to jumping
REST = 0.10  # seconds it stays put after a jump, at least
NOTICE = 0.06  # smaller differences are not worth a jump
UNDERSHOOT = 0.10  # long jumps fall short by up to this share, then correct themselves
TREMOR = 0.028  # size of the small jumps while it stares; one cell is about 0.025
TREMOR_EVERY = (0.35, 1.3)  # seconds
WANDER_EVERY = (0.9, 3.2)  # seconds between glances when nobody is there
WANDER = (0.75, 0.45)


def limit(point, longest=1.0):
    """The same direction, no longer than ``longest``."""
    size = math.hypot(*point)
    return point if size <= longest else (point[0] * longest / size, point[1] * longest / size)


class Gaze:
    """Follows a point with jumps, and looks around when there is none."""

    def __init__(self):
        self.spot = (0.0, 0.0)  # what it wants to see
        self.fixed = (0.0, 0.0)  # what it is looking at now
        self.eye = Spring2(JUMP_FREQ, JUMP_DAMPING)
        self.reaction = After(REACTION[0])
        self.wander = After(1.5)
        self.wander.start()
        self.tremor = After(0.6)
        self.tremor.start()
        self.rest = 0.0
        self.jumps = 0

    @property
    def value(self):
        """Current direction."""
        return self.eye.value

    def at(self, alpha):
        """Direction between two ticks, for rendering."""
        return self.eye.at(alpha)

    def recoil(self, away, size):
        """Turn away at once, without waiting for a reaction."""
        x, y = self.eye.value
        self._jump(limit((x + away[0] * size, y + away[1] * size)))
        self.reaction.cancel()
        self.rest = 0.12 + 0.35 * size

    def step(self, dt, cursor, rng):
        """Advance one tick. ``cursor`` is in eye units or None. Returns the jump size, or 0."""
        if cursor is not None:
            self.spot = limit((math.tanh(cursor[0] / REACH[0]), math.tanh(cursor[1] / REACH[1])))
            self.wander.start(rng.uniform(*WANDER_EVERY))
        elif self.wander.step(dt):
            self.spot = tuple(float(rng.uniform(-w, w)) for w in WANDER)
            self.wander.start(rng.uniform(*WANDER_EVERY))

        jumped = 0.0
        self.rest = max(0.0, self.rest - dt)
        away = math.dist(self.spot, self.fixed)
        if away > NOTICE and self.rest == 0.0 and not self.reaction.active:
            self.reaction.start(rng.uniform(*REACTION))
        if self.reaction.step(dt):  # it lands where the cursor is now, not where it was
            jumped = away
            short = 1.0 - (rng.uniform(0.0, UNDERSHOOT) if away > 0.3 else 0.0)
            (fx, fy), (sx, sy) = self.fixed, self.spot
            self._jump((fx + (sx - fx) * short, fy + (sy - fy) * short))
        elif self.tremor.step(dt):
            angle = rng.uniform(0.0, 2.0 * math.pi)
            fx, fy = self.fixed
            self.eye.target = fx + TREMOR * math.cos(angle), fy + TREMOR * math.sin(angle)
            self.tremor.start(rng.uniform(*TREMOR_EVERY))
        self.eye.step(dt)
        return jumped

    def _jump(self, to):
        self.fixed = self.eye.target = to
        self.rest = REST
        self.jumps += 1
