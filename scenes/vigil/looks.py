"""The face of every mood: what is added to the resting pose, and how fast it gets there."""

from dataclasses import dataclass

from glyphforge.react import Spring

LID_FREQ = 1.3  # Hz
LID_DAMPING = 0.75
SLOW_FREQ = 0.5  # Hz, for blood and for falling asleep


@dataclass(frozen=True)
class Look:
    """Offsets from the resting pose."""

    upper: float = 0.0
    lower: float = 0.0
    pupil: float = 0.0
    blood: float = 0.0
    heart: float = 0.0  # added beats per minute
    breath: float = 11.0  # breaths per minute
    squint: float = 1.0  # how strongly it reacts to a fast hand
    flinch: float = 1.0  # how strongly it reacts to a poke
    blinks: float = 1.0  # how often, 0 never


LOOKS = {
    "asleep": Look(-1.0, -1.0, 0.05, -0.10, -16.0, 7.0, squint=0.0, flinch=1.0, blinks=0.0),
    "calm": Look(),
    "curious": Look(0.12, 0.10, 0.06, 0.0, 8.0, 12.0, squint=0.8, blinks=0.7),
    "wary": Look(-0.32, -0.30, -0.10, 0.10, 18.0, 15.0, squint=1.25, flinch=1.1, blinks=1.5),
    "hurt": Look(-0.42, -0.22, -0.13, 0.35, 34.0, 20.0, squint=1.3, flinch=1.2, blinks=2.6),
    "furious": Look(-0.14, -0.36, -0.20, 0.80, 52.0, 24.0, squint=0.2, flinch=0.35, blinks=0.3),
    "dizzy": Look(-0.12, -0.05, 0.14, 0.05, 16.0, 16.0, squint=0.6, blinks=1.8),
    "consuming": Look(0.15, 0.15, 0.34, 0.95, 66.0, 26.0, squint=0.0, flinch=0.15, blinks=0.0),
}


class Face:
    """Moves from the look of one mood to the next."""

    def __init__(self):
        self.upper = Spring(LID_FREQ, LID_DAMPING)
        self.lower = Spring(LID_FREQ, LID_DAMPING)
        self.pupil = Spring(LID_FREQ, LID_DAMPING)
        self.blood = Spring(SLOW_FREQ, 1.0)

    def step(self, dt, mood):
        """Advance one tick towards the look of ``mood``."""
        look = LOOKS[mood]
        for name in ("upper", "lower", "pupil", "blood"):
            spring = getattr(self, name)
            spring.target = getattr(look, name)
            if name in ("upper", "lower"):
                spring.freq = SLOW_FREQ if mood == "asleep" else LID_FREQ
            spring.step(dt)

    def startle(self):
        """Throw the lids open."""
        self.upper.kick(9.0)
        self.lower.kick(7.0)
