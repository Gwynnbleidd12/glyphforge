"""What the eye does before it can think: squint, open up in interest, flinch, bruise.

Knows nothing about drawing. Moods will later change how strong these are.
"""

import math
from dataclasses import dataclass

import numpy as np

from glyphforge import fields as F
from glyphforge.react import Drive, Envelope, Spring

NEAR = 1.7  # eye units; closer than this the cursor matters
FAST = (2.0, 6.0)  # approach speed where it starts to squint, and where it squints fully
SLOW = (1.6, 0.5)  # speed where interest starts, and where it is full
SQUINT = 0.62  # how far a fast approach closes the lids
OPEN_UP = 0.16  # how far interest opens them

PUPIL_FREQ = 1.5  # Hz
PUPIL_DAMPING = 0.6
PUPIL_INTEREST = 0.22  # wider when curious
PUPIL_THREAT = 0.12  # narrower when something comes fast
PUPIL_KICK = 3.0  # per second, how hard a poke snaps it shut
PUPIL_RANGE = (-0.22, 0.26)  # around the resting size

FLINCH_SHUT = 1.35  # above 1 a hard poke keeps the lids closed for a moment
FLINCH_LASTS = (0.5, 1.1)  # seconds for the softest and the hardest poke
RECOIL = 0.55  # gaze units, how far a hard poke turns it away
SKIN = 0.6  # a poke beside the eye hurts this much less

MARKS = 8  # the eye remembers this many places
MARK_MERGE = 0.12  # eye units; a poke this close makes the old mark worse
MARK_GROWS = 1.6  # seconds until the veins reach out to 63 %
MARK_HEALS = 45.0  # seconds
MARK_STAYS = 0.4  # share that does not heal


@dataclass
class Mark:
    """A place that was hit, in ball units (it turns with the eye)."""

    u: float
    v: float
    strength: float  # 0..1
    scar: float  # what strength heals down to
    age: float = 0.0


class Reflexes:
    """Quick reactions and the traces they leave."""

    def __init__(self):
        self.interest = Drive(rise=0.8, decay=0.35)
        self.soreness = Drive(decay=0.03)
        self.arousal = Drive(decay=0.10)  # drives the heart
        self.threat = Envelope(0.04, 1.1)
        self.flinch = Envelope(0.03, FLINCH_LASTS[0])
        self.pupil = Spring(PUPIL_FREQ, PUPIL_DAMPING)  # offset from the resting size
        self.marks = []
        self.near = self.danger = self.invited = 0.0  # what was sensed in this tick

    def step(self, dt, cursor, velocity, stillness):
        """Advance one tick. ``cursor`` in eye units or None, ``velocity`` in units/s."""
        near = closing = 0.0
        speed = math.hypot(*velocity)
        if cursor is not None:
            distance = math.hypot(*cursor)
            near = max(0.0, 1.0 - distance / NEAR) ** 0.5
            if distance > 1e-6:
                closing = -(velocity[0] * cursor[0] + velocity[1] * cursor[1]) / distance
        danger = near * float(F.smoothstep(*FAST, closing))
        if danger > self.threat.value:
            self.threat.trigger(danger)
            self.arousal.add(0.8 * dt)
        calm = near * float(F.smoothstep(*SLOW, speed)) * float(F.smoothstep(6.0, 2.0, stillness))
        if max(self.threat.value, self.flinch.value) > 0.1:
            calm = 0.0
            self.interest.add(-2.0 * dt)
        self.near, self.danger, self.invited = near, danger, calm
        self.interest.step(dt, feed=calm)
        self.soreness.step(dt)
        self.arousal.step(dt)
        self.threat.step(dt)
        self.flinch.step(dt)

        offset = PUPIL_INTEREST * self.interest.value - PUPIL_THREAT * self.threat.value
        self.pupil.target = min(PUPIL_RANGE[1], max(PUPIL_RANGE[0], offset))
        self.pupil.step(dt)

        for mark in self.marks:
            mark.age += dt
            mark.strength += (mark.scar - mark.strength) * dt / MARK_HEALS

    # @mark flinch
    def poke(self, strength):
        """Flinch. ``strength`` 0..1."""
        soft, hard = FLINCH_LASTS
        self.flinch.decay = soft + (hard - soft) * strength
        self.flinch.trigger(strength)
        self.pupil.kick(-PUPIL_KICK * strength)
        self.interest.add(-strength)
        self.soreness.add(0.12 * strength)
        self.arousal.add(0.5 * strength)

    def bruise(self, u, v, strength):
        """Leave a mark at a place on the ball, or make the one that is there worse."""
        for mark in self.marks:
            if math.hypot(mark.u - u, mark.v - v) < MARK_MERGE:
                mark.strength = min(1.0, mark.strength + strength)
                mark.scar = min(1.0, mark.scar + MARK_STAYS * strength)
                return
        self.marks.append(Mark(u, v, strength, MARK_STAYS * strength))
        if len(self.marks) > MARKS:
            self.marks.remove(min(self.marks, key=lambda mark: mark.strength))

    def scars(self):
        """What is left when every mark has healed: [[u, v, strength], ...]."""
        return [[round(m.u, 4), round(m.v, 4), round(m.scar, 4)] for m in self.marks]

    def recall(self, scars):
        """Bring old scars back, healed and fully grown."""
        for u, v, strength in scars[:MARKS]:
            strength = min(1.0, max(0.0, float(strength)))
            self.marks.append(Mark(float(u), float(v), strength, strength, age=60.0))

    def marks_array(self):
        """(n, 4) float32: u, v, strength, growth 0..1."""
        rows = [(m.u, m.v, m.strength, 1.0 - math.exp(-m.age / MARK_GROWS)) for m in self.marks]
        return np.array(rows, np.float32).reshape(-1, 4)
