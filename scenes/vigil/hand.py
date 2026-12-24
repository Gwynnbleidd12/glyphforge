"""What the hand is doing to the eye: stroking or pulling a lid, propping it open, being eaten.

All positions are in eye units.
"""

import math

from glyphforge import fields as F
from glyphforge.react import Spring

LID_GRAB = 0.20  # a press this far below the edge of the upper lid still grabs the lid
LID_WEIGHT = 0.55  # how far to drag for 63 % closed; bigger is heavier
LID_LIFT = 0.25  # how much it can be pushed further open
PULL_FREQ = 9.0  # Hz, while it is held
SNAP_FREQ, SNAP_DAMPING = 3.4, 0.30  # when it is let go; low damping makes it flap
PROP_AFTER = 0.2  # seconds of pressing on the ball until the lids are forced open
PROP_FREQ = 4.0

STROKE_SPEED = (0.08, 0.25, 1.2, 2.0)  # starts, full, still full, too rough
STROKE_FREQ = 0.7  # Hz, how fast the lids get heavy under a gentle hand

PULL = (0.02, 0.24)  # units/s towards the pupil at first, and added every second
HAND_COUNTS = 0.8  # how much of the real movement still moves the hunted cursor
SWALLOW_AT = 0.10  # distance from the pupil


class Hand:
    """Turns input into things that happen to the lids."""

    def __init__(self):
        self.grab = None  # "lid", "ball" or None
        self.pressed_for = 0.0
        self.pull = Spring(PULL_FREQ, 1.0)  # share the upper lid is closed by; negative lifts
        self.prop = Spring(PROP_FREQ, 0.7)  # 1 while the lids are forced open
        self.heavy = Spring(STROKE_FREQ, 1.0)  # 1 after stroking for a while
        self.stroke = 0.0
        self.prey = None  # the hunted cursor
        self._start = 0.0
        self._last = None
        self._prey_before = None
        self.hunted_for = 0.0

    @property
    def propped(self):
        """True while the lids are forced open."""
        return self.grab == "ball" and self.pressed_for >= PROP_AFTER

    def press(self, y, upper, lower):
        """A button went down at height ``y``; the lids are at ``upper`` and ``lower``."""
        if y < upper + LID_GRAB and y > upper - 0.5:
            self.grab = "lid"
        elif y < lower:
            self.grab = "ball"
        self.pressed_for = 0.0
        self._start = y

    def step(self, dt, cursor, held, speed, upper, stubborn):
        """Advance one tick. ``upper`` is the lid's height under the cursor.

        Returns how far the lid was pulled when it was let go in this tick, else 0.
        """
        snapped = 0.0
        if self.grab and not held:
            if self.grab == "lid":
                snapped = max(0.0, self.pull.value)
                self.pull.freq, self.pull.damping = SNAP_FREQ, SNAP_DAMPING
                self.pull.target = 0.0
            self.grab = None
        if self.grab:
            self.pressed_for += dt
        if self.grab == "lid" and cursor:
            way = (cursor[1] - self._start) / (LID_WEIGHT * (1.0 + stubborn))
            self.pull.freq, self.pull.damping = PULL_FREQ, 1.0
            self.pull.target = 1.0 - math.exp(-way) if way > 0.0 else LID_LIFT * math.tanh(way)
        self.pull.step(dt)
        self.prop.target = 1.0 if self.propped else 0.0
        self.prop.step(dt)

        self.stroke = 0.0
        if cursor and not held and cursor[1] < upper + LID_GRAB and abs(cursor[0]) < 1.4:
            a, b, c, d = STROKE_SPEED
            self.stroke = float(F.smoothstep(a, b, speed)) * float(F.smoothstep(d, c, speed))
        self.heavy.target = 1.0 if self.stroke > 0.0 else 0.0
        self.heavy.step(dt)
        return snapped

    def hunt(self, dt, cursor, mouth):
        """Drag the drawn cursor towards ``mouth``. Returns True when it is swallowed."""
        if self.prey is None:
            if cursor is None:
                return False
            self.prey, self._last, self.hunted_for = cursor, cursor, 0.0
        self._prey_before = self.prey
        x, y = self.prey
        if cursor and self._last:
            x += HAND_COUNTS * (cursor[0] - self._last[0])
            y += HAND_COUNTS * (cursor[1] - self._last[1])
        self._last = cursor
        self.hunted_for += dt
        dx, dy = mouth[0] - x, mouth[1] - y
        way = math.hypot(dx, dy)
        step = (PULL[0] + PULL[1] * self.hunted_for) * dt
        if way <= max(SWALLOW_AT, step):
            self.prey = mouth
            return True
        self.prey = (
            min(1.75, max(-1.75, x + dx / way * step)),
            min(1.0, max(-1.0, y + dy / way * step)),
        )
        return False

    def release(self):
        """The hunt is over."""
        self.prey = self._prey_before = None
        self.hunted_for = 0.0

    def prey_at(self, alpha):
        """The hunted cursor between two ticks, or None."""
        if self.prey is None or self._prey_before is None:
            return self.prey
        (ax, ay), (bx, by) = self._prey_before, self.prey
        return ax + (bx - ax) * alpha, ay + (by - ay) * alpha
