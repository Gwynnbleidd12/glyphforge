"""What the eye feels, and the mood that follows. No drawing, no engine: easy to test.

The scene tells it what it senses; it answers with a mood, slow quantities and events.
"""

import math
from dataclasses import dataclass

from glyphforge.react import Drive, StateMachine

# --- what one poke does, times its strength ------------------------------------------------
POKE_PAIN = 0.34
POKE_ANGER = 0.075  # more when it already hurts, less when it trusts you
POKE_TRUST = 0.10  # lost

# --- slow changes, per second --------------------------------------------------------------
STROKE_TRUST = 0.10
OPINION_FOLLOWS = 0.008  # how fast the lasting opinion of you follows the trust of the moment
OPINION_POKE = 0.020  # lost for good with a hard poke
OPINION = (0.14, 0.65)  # never worse than this, never better
STROKE_SOOTHES = 0.10  # pain and anger
STROKE_TIRES = 0.07
STRAIN_TIME = 6.0  # seconds of forcing the lids open until the eye is fully bloodshot
STRAIN_HURTS = 0.12
BORED_AFTER = 8.0  # seconds without input
TIRED_IN = 38.0  # seconds from bored to asleep
SLEEP_LASTS = 80.0  # it wakes by itself after about this long

# --- moods ---------------------------------------------------------------------------------
HURT_AT, HURT_OVER = 0.45, 0.15  # pain
FURIOUS_AT, FURIOUS_OVER = 0.70, 0.35  # anger
CONSUME_AT = 0.95  # anger
WARY_TRUST = 0.12  # with less trust than this it is always wary
WARY_LASTS = 2.5  # seconds, at least
CURIOUS_AT, CURIOUS_OVER = 0.50, 0.20
DIZZY_AT, DIZZY_OVER = 0.80, 0.15
STARTLE_SPEED = 2.5  # a hand this fast wakes it with a jump
SURPRISE_PAIN = 0.12  # a poke is a surprise only while it hurts less than this

STARE_AFTER = 3.0  # seconds of stillness near the eye
STARE_LIMIT = (9.0, 17.0)  # seconds until the eye gives up
BLACKOUT = 2.2  # seconds of darkness after swallowing the cursor
GIVE_UP = 2.0  # seconds without a cursor until it stops hunting
HARDENS = 150.0  # pokes in its whole life until it is 63 % hardened
HARD_TEMPER = 0.5  # how much faster a hardened eye gets angry
HARD_NUMB = 0.35  # how much less it flinches
GRUDGE = 0.24  # an opinion below this greets you warily
FOND = 0.42  # and above this gladly
REBIRTH = ("calm", "curious", "wary")

MOODS = ("asleep", "calm", "curious", "wary", "hurt", "furious", "dizzy", "consuming")


@dataclass
class Senses:
    """What reaches the eye in one tick."""

    present: bool = False  # the cursor is in the window
    near: float = 0.0  # 0..1
    speed: float = 0.0  # of the hand, units per second
    danger: float = 0.0  # 0..1, something comes fast
    invited: float = 0.0  # 0..1, a slow hand close by
    stroke: float = 0.0  # 0..1, a gentle hand on the lid
    propped: bool = False  # the lids are forced open
    pressed: bool = False
    shake: float = 0.0  # 0..1
    stillness: float = 0.0  # seconds
    idle: float = 0.0  # seconds


class Mind:
    """Drives and the mood machine."""

    def __init__(self):
        self.pain = Drive(decay=0.10)
        self.anger = Drive(decay=0.03)
        self.trust = Drive(rise=STROKE_TRUST, decay=0.01, rest=0.30)
        self.fatigue = Drive(rise=1.0 / TIRED_IN, decay=0.25)
        self.curiosity = Drive(rise=0.45, decay=0.12)
        self.alarm = Drive(rise=0.8, decay=0.12)  # memory of things that came fast
        self.dizziness = Drive(rise=1.0, decay=0.22)
        self.strain = Drive(rise=1.0 / STRAIN_TIME, decay=0.12)
        self.senses = Senses()
        self.pokes = 0  # in its whole life
        self.staring = 0.0  # seconds of the staring contest, 0 when there is none
        self.swallowed = False
        self._limit = STARE_LIMIT[0]
        self._stare_done = False  # one contest per rest of the hand
        self._alone = 0.0
        self._startled = False
        self._events = []
        self.machine = self._build()

    @property
    def mood(self):
        """Name of the current mood."""
        return self.machine.state

    def _build(self):
        m = StateMachine("calm")
        m.add("asleep", min_time=1.0)
        m.add("calm", min_time=0.6)
        m.add("curious", min_time=1.5)
        m.add("wary")
        m.add("hurt", min_time=1.2)
        m.add("furious", min_time=3.0)
        m.add("dizzy", min_time=2.0)
        m.add("consuming", enter=self._hunt)

        def awake():
            return m.state not in ("asleep", "consuming")

        # @mark mood
        m.when("consuming", "wary", lambda: self._alone > GIVE_UP and not self.swallowed)
        m.when("asleep", "wary", lambda: self._startled)
        m.when("asleep", "calm", lambda: self.fatigue.value < 0.10)
        m.when(
            "furious", "consuming", lambda: self.anger.value >= CONSUME_AT and self.senses.present
        )
        m.when("*", "dizzy", lambda: awake() and m.state != "furious" and self._dizzy() >= DIZZY_AT)
        m.when("*", "furious", lambda: awake() and self.anger.value >= FURIOUS_AT)
        m.when("furious", "wary", lambda: self.anger.value < FURIOUS_OVER)
        m.when(
            "*",
            "hurt",
            lambda: awake() and m.state != "furious" and self.pain.value >= HURT_AT,
        )
        m.when("hurt", "wary", lambda: self.pain.value < HURT_OVER)
        m.when("dizzy", "wary", lambda: self._dizzy() < DIZZY_OVER)
        for mood in ("calm", "curious"):
            m.when(mood, "wary", self._uneasy)
        for mood in ("calm", "curious", "wary"):
            m.when(mood, "asleep", lambda: self.fatigue.value > 0.9)
        m.when("wary", "calm", self._relaxed)
        m.when("calm", "curious", lambda: self.curiosity.value > CURIOUS_AT)
        m.when("curious", "calm", lambda: self.curiosity.value < CURIOUS_OVER)
        return m

    def _dizzy(self):
        return self.dizziness.value

    def _uneasy(self):
        return self.pain.value > 0.2 or self.alarm.value > 0.6 or self.trust.value < WARY_TRUST

    def _relaxed(self):
        settled = self.machine.time > WARY_LASTS and self.alarm.value < 0.25
        return settled and not self._uneasy()

    def _hunt(self):
        self._alone = 0.0
        self.swallowed = False

    @property
    def hardened(self):
        """0..1, what a life full of pokes has made of it. Never goes away."""
        return 1.0 - math.exp(-self.pokes / HARDENS)

    @property
    def numb(self):
        """Factor for how strongly it still flinches."""
        return 1.0 - HARD_NUMB * self.hardened

    def _think_of_you(self, change):
        """The opinion is where trust comes to rest. It changes slowly and is remembered."""
        low, high = OPINION
        self.trust.rest = min(high, max(low, self.trust.rest + change))

    def remember(self):
        """What survives closing the window, as plain JSON."""
        return {
            "opinion": round(self.trust.rest, 4),
            "trust": round(self.trust.value, 4),
            "pokes": self.pokes,
        }

    def recall(self, memory):
        """Meet somebody again: warily after a bad time, gladly after a good one."""
        low, high = OPINION
        self.trust.rest = min(high, max(low, float(memory.get("opinion", self.trust.rest))))
        self.trust.value = min(1.0, max(0.0, float(memory.get("trust", self.trust.rest))))
        self.pokes = max(0, int(memory.get("pokes", 0)))
        if self.trust.rest < GRUDGE:
            self.trust.value = min(self.trust.value, 0.05)
            self.alarm.value = 1.0
            self.machine.go("wary")
        elif self.trust.rest > FOND:
            self.curiosity.value = 1.0
            self.machine.go("curious")

    def poke(self, strength):
        """Something hit it. Returns how it takes this: surprise, pain or anger."""
        if self.mood == "asleep":
            self._startled = True
        kind = "pain"
        if self.mood in ("furious", "consuming"):
            kind = "anger"
        elif self.pain.value < SURPRISE_PAIN and self.anger.value < 0.2 and self.hardened < 0.5:
            kind = "surprise"
        temper = (0.6 + self.pain.value) * (1.2 - 0.6 * self.trust.value)
        temper *= 1.0 + HARD_TEMPER * self.hardened
        self.anger.add(POKE_ANGER * strength * temper)
        self.pain.add(POKE_PAIN * strength)
        self.trust.add(-POKE_TRUST * strength)
        self._think_of_you(-OPINION_POKE * strength)
        self.pokes += 1
        self.fatigue.add(-1.0)
        self.end_stare(broken=True)
        return kind

    # @mark swallow
    def swallow(self):
        """The cursor reached the pupil."""
        if self.mood == "consuming" and not self.swallowed:
            self.swallowed = True
            self.machine.time = 0.0
            self._events.append("swallow")

    def end_stare(self, broken):
        """Finish the contest. ``broken``: the hand moved first, so the eye wins."""
        if self.staring > 0.0:
            self._events.append("stare_won" if broken else "stare_lost")
            self.trust.add(0.04 if broken else 0.10)
            self.staring = 0.0
        self._stare_done = True

    def step(self, dt, senses, rng):
        """Advance one tick. Returns the names of the events that happened."""
        self.senses = s = senses
        before = self.mood
        asleep, hunting = before == "asleep", before == "consuming"

        if s.propped and self.strain.value > 0.5:
            self.pain.add(STRAIN_HURTS * dt)
            self.trust.add(-0.05 * dt)
            self.anger.add(0.05 * dt)
        elif not hunting:
            self.pain.step(dt)
            self.anger.step(dt)
        self.trust.step(dt, feed=s.stroke)
        self._think_of_you((self.trust.value - self.trust.rest) * OPINION_FOLLOWS * dt)
        self.curiosity.step(dt, feed=s.invited * (0.4 + self.trust.value))
        self.alarm.step(dt, feed=s.danger * (1.2 - 0.6 * self.trust.value))
        self.dizziness.step(dt, feed=s.shake if s.shake > 0.3 else 0.0)
        self.strain.step(dt, feed=1.0 if s.propped else 0.0)
        if s.stroke > 0.0:
            self.pain.add(-STROKE_SOOTHES * s.stroke * dt)
            self.anger.add(-STROKE_SOOTHES * s.stroke * dt)

        self._stare(dt, s, rng)
        self._tire(dt, s, asleep)
        if asleep and (s.speed > STARTLE_SPEED or s.pressed):
            self._startled = True
        self._alone = 0.0 if s.present else self._alone + dt

        self.machine.step(dt)
        reborn = self.swallowed and self.machine.time >= BLACKOUT
        if reborn:
            self._reborn(rng)
        if self.mood != before:
            self._events.append("mood")
            if self._startled:
                self._events.append("startle")
                self.fatigue.value = 0.0
                self.alarm.add(0.7)
            elif before == "consuming" and not reborn:
                self.anger.value = 0.5
        self._startled = self._startled and self.mood == "asleep"  # waits for min_time
        events, self._events = self._events, []
        return events

    def _tire(self, dt, s, asleep):
        if asleep:
            self.fatigue.add(-dt / SLEEP_LASTS)
            if s.invited > 0.3 and s.stroke == 0.0:
                self.fatigue.add(-0.25 * dt)  # a slow hand wakes it gently
        elif s.stroke > 0.0:
            self.fatigue.add(STROKE_TIRES * s.stroke * dt)
        elif s.idle > BORED_AFTER and self.staring == 0.0:
            self.fatigue.step(dt, feed=1.0)
        elif s.idle < 0.5:
            self.fatigue.step(dt)

    def _stare(self, dt, s, rng):
        if s.stillness < 0.1:
            self.end_stare(broken=True)
            self._stare_done = False
        willing = self.mood in ("calm", "curious") and s.present and not s.pressed
        if self.staring > 0.0:
            self.staring += dt
            if not willing or self.staring > self._limit:
                self.end_stare(broken=not willing)
        elif willing and s.near > 0.2 and s.stillness > STARE_AFTER and not self._stare_done:
            self.staring = dt
            self._limit = rng.uniform(*STARE_LIMIT)

    def _reborn(self, rng):
        """It opens again as if somebody else had been there."""
        self.swallowed = False
        self.pain.value = self.anger.value = self.alarm.value = 0.0
        self.trust.value = max(self.trust.value, 0.2)
        mood = REBIRTH[int(rng.integers(len(REBIRTH)))]
        self.curiosity.value = 0.8 if mood == "curious" else 0.0
        if mood == "wary":
            self.alarm.value = 0.7
        self.machine.go(mood)
        self.swallowed = False
