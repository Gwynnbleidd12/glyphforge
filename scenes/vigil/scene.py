"""Vigil: an eye hanging in the dark. It watches you, and it has feelings about you."""

import math

from glyphforge import RAMPS, Font, Scene
from glyphforge.audio import Cut, Level
from glyphforge.audio import sounds as snd
from glyphforge.react import After, Drive, Envelope, Spring

from .body import GAZE, PALETTE, Body, Pose
from .gaze import Gaze
from .hand import Hand
from .looks import LOOKS, Face
from .mind import Mind, Senses
from .reflexes import FLINCH_SHUT, OPEN_UP, RECOIL, SKIN, SQUINT, Reflexes

BEATS_PER_MINUTE = 58.0  # at rest; moods and pokes add to it
BEATS_UPSET = 45.0  # added right after a poke
BLINK_EVERY = (2.2, 7.0)  # seconds, uneven on purpose
DOUBLE_BLINK = 0.18  # chance that a second blink follows at once
GLANCE_BLINK = 0.35  # chance to blink during a long jump of the gaze
BLINK_CLOSE = 0.07  # seconds
BLINK_OPEN = 0.55
LID_FOLLOWS = (0.20, 0.14)  # how much the upper and lower lid go along when it looks down
TIRED_LID = 0.50  # how far a tired upper lid hangs
HEAVY_LID = 0.45  # how far it sinks under a gentle hand
SURPRISE_OPEN = 0.30  # how far surprise opens the lids after the first shock
SURPRISE_DELAY = 0.45  # seconds
ON_LID = 0.35  # a press on the lid itself hurts this much less
SNAP_FLINCH = 0.30  # of a lid that is let go after pulling it all the way
TREMBLE = 0.05  # of the lids, while a poke still hurts
TREMBLE_FREQ = 11.0  # Hz
SPIN = (0.50, 0.9)  # size and turns per second of a dizzy iris
TEARS_AT = 0.45  # strain
STARE_DRY = 0.05  # blood per second of staring
BLOOM = 0.15
BLOOM_THRESHOLD = 0.18  # keeps the skin and the pupil from glowing
BLOOM_RADIUS = 1.1  # cell heights
CHROMA = 0.1  # cell widths
CHROMA_FLINCH = 0.7  # added by the hardest poke
CHROMA_DIZZY = 0.35

DRONE = 0.55  # loudness at rest, 0..1
BREATH = (0.30, 0.75)  # loudness of the breath, calm and upset
HEART = (0.25, 0.75)  # strength of a beat, calm and upset
HUNT_RISES = 0.10  # pitch per second while it hunts the cursor


def unit(value):
    """Keep a number in 0..1."""
    return min(1.0, max(0.0, value))


class Vigil(Scene):
    """The scene connects body, mind and hand to the engine."""

    seed = 5
    palette = PALETTE
    ramp = RAMPS["symbols"]
    cell = (10, 17)
    font = Font(bold=True, wide=True)
    remembers = True  # trust, pokes and scars stay between sessions; --forget deletes them
    iris = "crimson"  # or "amber"; see IRISES in body.py

    sounds = {
        "flinch": snd.flesh(),
        "growl": snd.growl(),
        "gasp": snd.gasp(),
        "startle": snd.gasp(0.4),
        "snap": snd.flap(),
        "blink": snd.wet_tick(),
        "beat": snd.heart(),
        "swallow": Cut(0.04),
    }
    voices = {"drone": snd.drone(), "breath": snd.breath(), "fury": snd.fury()}

    def setup(self, ctx):
        self.body = Body(ctx.grid, self.seed, self.iris)
        self.pose = Pose()  # at rest; everything below moves away from it
        self.mind = Mind()
        self.face = Face()
        self.gaze = Gaze()
        self.hand = Hand()
        self.reflexes = Reflexes()
        self.surprise = Envelope(0.12, 2.2)
        self.surprise_later = After(SURPRISE_DELAY)
        self.tears = Drive(rise=0.35, decay=0.16)
        self.dark = Spring(1.6, 1.0)  # 1 is black
        self.blink = Envelope(BLINK_CLOSE, BLINK_OPEN)
        self.next_blink = After(1.5)
        self.next_blink.start()
        self.heart = 0.0  # phase of the current beat, 0..1
        self.beat = Envelope(0.05, 0.45)
        self.breath = 0.0  # breaths so far
        self.fx.bloom.amount = BLOOM
        self.fx.bloom.threshold = BLOOM_THRESHOLD
        self.fx.bloom.radius = BLOOM_RADIUS
        self.fx.chroma.amount = CHROMA

    def on_resize(self, grid):
        self.body.resize(grid)

    def save_state(self):
        return {"mind": self.mind.remember(), "scars": self.reflexes.scars()}

    def load_state(self, state):
        self.mind.recall(state.get("mind", {}))
        self.reflexes.recall(state.get("scars", []))

    # -- every tick --------------------------------------------------------------------

    def update(self, ctx):
        cursor = ctx.input.cursor and self.body.to_eye(ctx.input.cursor)
        for poke in ctx.gestures.pokes:
            self.poked(ctx, poke)
        self.touch(ctx, cursor)
        look = LOOKS[self.mind.mood]
        self.reflexes.step(ctx.dt, cursor, ctx.gestures.velocity, ctx.gestures.stillness)
        self.think(ctx, cursor)
        self.watch(ctx, cursor)
        self.hunt(ctx, cursor)
        self.live(ctx, look)

    def poked(self, ctx, poke):
        """React to a press: harder on the ball than on the skin around it."""
        x, y = self.body.to_eye(poke.pos)
        pose = self.pose_at(1.0, ctx.t)
        upper, lower = self.body.lids_at(x, pose)
        on_ball = upper < y < lower
        if poke.button == "left":
            self.hand.press(y, upper, lower)
        strength = poke.strength * (1.0 if on_ball else SKIN)
        if self.hand.grab == "lid":
            strength *= ON_LID
        feeling = self.mind.poke(strength)
        gx, gy = GAZE[0] * pose.gaze[0], GAZE[1] * pose.gaze[1]
        if on_ball and self.hand.grab != "lid":
            self.reflexes.bruise(x - 0.5 * gx, y - 0.5 * gy, strength)
        dx, dy = gx - x, gy - y
        size = math.hypot(dx, dy)
        away = (dx / size, dy / size) if size > 0.02 else (0.0, 1.0)
        # @mark growl
        if feeling == "anger":  # it no longer looks away, it looks at you
            away = (-away[0], -away[1])
        self.gaze.recoil(away, RECOIL * strength)
        self.reflexes.poke(strength * LOOKS[self.mind.mood].flinch * self.mind.numb)
        if feeling == "surprise" and strength > 0.15:
            self.surprise_later.start()
        if feeling == "anger":
            ctx.emit("growl", strength=strength, pos=poke.pos)
        ctx.emit("flinch", strength=strength, pos=poke.pos, on_ball=on_ball, feeling=feeling)

    def touch(self, ctx, cursor):
        """Lids that are pulled, propped open or stroked."""
        upper = self.body.lids_at(cursor[0] if cursor else 0.0, self.pose_at(1.0, ctx.t))[0]
        stubborn = 1.0 if self.mind.mood == "furious" else 0.0
        held = "left" in ctx.input.buttons
        pulled = self.hand.step(ctx.dt, cursor, held, ctx.gestures.speed, upper, stubborn)
        # @mark snap
        if pulled > 0.15:
            self.reflexes.arousal.add(0.3 * pulled)
            self.mind.anger.add(0.05 * pulled)
            self.mind.alarm.add(SNAP_FLINCH * pulled)
            ctx.emit("snap", strength=pulled)

    def think(self, ctx, cursor):
        """Tell the mind what is going on, and act on what it answers."""
        hands, mind = ctx.gestures, self.mind
        senses = Senses(
            present=cursor is not None,
            near=self.reflexes.near,
            speed=hands.speed,
            danger=self.reflexes.danger,
            invited=self.reflexes.invited,
            stroke=self.hand.stroke,
            propped=self.hand.propped,
            pressed=bool(ctx.input.buttons),
            shake=hands.shake,
            stillness=hands.stillness,
            idle=hands.idle,
        )
        for event in mind.step(ctx.dt, senses, ctx.rng):
            # @mark startle
            if event == "startle":
                self.face.startle()
                self.surprise.trigger()
                self.reflexes.arousal.add(0.8)
            # @mark stare_lost
            elif event == "stare_lost":  # it had to blink first
                self.blink_now(ctx, again=True)
                self.gaze.recoil((0.6, 0.8), 0.5)
            # @mark stare_won
            elif event == "stare_won":  # you moved first: a slow, pleased blink
                self.blink_now(ctx, slow=True)
            ctx.emit(event, **({"to": mind.mood} if event == "mood" else {}))
        self.face.step(ctx.dt, mind.mood)

    def watch(self, ctx, cursor):
        """Choose what to look at, depending on the mood."""
        mood, target = self.mind.mood, cursor
        if mood == "asleep":
            target = (0.0, 0.25)
        elif mood == "dizzy" or mood == "consuming":
            target = (0.0, 0.0)
        elif mood == "hurt" and cursor:  # it cannot look at you
            target = (-1.2 * math.copysign(1.0, cursor[0]), 0.25)
        elif self.mind.staring == 0.0 and ctx.gestures.idle > 9.0:
            target = None  # bored: it looks around
        jump = self.gaze.step(ctx.dt, target, ctx.rng)
        if jump > 0.6 and ctx.rng.random() < GLANCE_BLINK:
            self.next_blink.start(0.0)

    def hunt(self, ctx, cursor):
        """Pull the cursor in when it has had enough. Only the drawn one: never the real one."""
        hunting = self.mind.mood == "consuming"
        if hunting and not self.mind.swallowed:
            gx, gy = self.gaze.value
            if self.hand.hunt(ctx.dt, cursor, (GAZE[0] * gx, GAZE[1] * gy)):
                self.mind.swallow()
        elif not hunting:
            self.hand.release()
        self.cursor = "scene" if hunting else "system"
        self.dark.target = 1.0 if self.mind.swallowed else 0.0
        self.dark.step(ctx.dt)
        if self.mind.swallowed and self.dark.value > 0.98:
            self.face.blood.snap(0.0)  # it opens again calm, to the eye and to the ear
        self.fx.fade.amount = unit(self.dark.value)

    def live(self, ctx, look):
        """Blink, breathe, beat, cry."""
        dt, mind = ctx.dt, self.mind
        quiet = look.blinks == 0.0 or mind.staring > 0.0 or self.hand.propped
        if not quiet and self.next_blink.step(dt):
            self.blink_now(ctx, again=ctx.rng.random() < DOUBLE_BLINK)
        self.blink.step(dt)
        # @mark gasp
        if self.surprise_later.step(dt):
            self.surprise.trigger()
            ctx.emit("gasp")
        self.surprise.step(dt)

        rate = BEATS_PER_MINUTE + look.heart + BEATS_UPSET * self.reflexes.arousal.value
        # @mark beat quiet
        self.heart += rate / 60.0 * dt
        if self.heart >= 1.0:
            self.heart -= 1.0
            self.beat.trigger()
            if not mind.swallowed:  # nothing is heard in the dark
                ctx.emit("beat", strength=HEART[0] + (HEART[1] - HEART[0]) * self.upset())
        self.beat.step(dt)
        self.breath += look.breath / 60.0 * dt
        self.tears.step(dt, feed=1.0 if mind.strain.value > TEARS_AT else 0.0)
        self.fx.chroma.amount = (
            CHROMA + CHROMA_FLINCH * self.reflexes.flinch.value + CHROMA_DIZZY * self.spinning()
        )

    # @mark blink quiet
    def blink_now(self, ctx, again=False, slow=False):
        """Close and open once, and choose when to do it next."""
        self.blink.decay = BLINK_OPEN * (2.8 if slow else 1.0)
        self.blink.trigger()
        ctx.emit("blink", strength=0.5)
        pause = ctx.rng.uniform(*BLINK_EVERY) / max(LOOKS[self.mind.mood].blinks, 0.1)
        self.next_blink.start(0.32 if again else pause)

    # -- the sound ---------------------------------------------------------------------

    def upset(self):
        """0..1, how fast and hard the heart beats."""
        return unit(LOOKS[self.mind.mood].heart / 66.0 + self.reflexes.arousal.value)

    def voice_levels(self):
        if self.mind.swallowed:
            return {}
        phase = 2.0 * math.pi * self.breath
        inhaling = math.cos(phase) > 0.0  # the picture swells with sin(phase)
        air = BREATH[0] + (BREATH[1] - BREATH[0]) * self.upset()
        spin = 0.08 * self.spinning() * math.sin(phase * 3.0)
        rage = unit((self.face.blood.value - 0.4) / 0.4)
        return {
            "drone": Level(DRONE * (1.0 - 0.4 * self.mind.fatigue.value), 1.0 + spin),
            "breath": Level(air * math.cos(phase) ** 2, 1.12 if inhaling else 0.88),
            "fury": Level(rage, 1.0 + HUNT_RISES * self.hand.hunted_for),
        }

    # -- the picture -------------------------------------------------------------------

    def spinning(self):
        """0..1, how badly the iris runs in circles."""
        return self.mind.dizziness.value if self.mind.mood == "dizzy" else 0.0

    def pose_at(self, alpha, t):
        """The whole body at one moment. Only reads."""
        rest, reflexes, face, hand = self.pose, self.reflexes, self.face, self.hand
        mind, look = self.mind, LOOKS[self.mind.mood]
        gx, gy = self.gaze.at(alpha)
        size, turns = SPIN
        angle = 2.0 * math.pi * turns * t
        spin = size * self.spinning()
        gx, gy = gx + spin * math.cos(angle), gy + 1.3 * spin * math.sin(angle)

        flinch = reflexes.flinch.at(alpha)
        threat = SQUINT * look.squint * reflexes.threat.at(alpha)
        threat *= 1.15 - 0.5 * mind.trust.value
        shut = max(self.blink.at(alpha), threat, min(1.0, FLINCH_SHUT * flinch))
        prop = unit(hand.prop.at(alpha))
        shut *= 1.0 - prop
        tremble = TREMBLE * flinch * math.sin(2.0 * math.pi * TREMBLE_FREQ * t)
        wide = OPEN_UP * reflexes.interest.value + SURPRISE_OPEN * self.surprise.at(alpha)
        heavy = unit(hand.heavy.at(alpha))
        wide *= 1.0 - heavy
        droop = TIRED_LID * mind.fatigue.value**2 + HEAVY_LID * heavy
        upper = rest.upper + face.upper.at(alpha) + wide - droop - LID_FOLLOWS[0] * gy + tremble
        lower = rest.lower + face.lower.at(alpha) + wide + LID_FOLLOWS[1] * gy
        upper, lower = (unit(value + (1.0 - value) * prop) for value in (upper, lower))
        blood = rest.blood + face.blood.at(alpha) + reflexes.soreness.value
        blood += 0.8 * mind.strain.value + STARE_DRY * mind.staring
        pupil = rest.pupil + face.pupil.at(alpha) + reflexes.pupil.at(alpha)
        return Pose(
            gaze=(rest.gaze[0] + gx, rest.gaze[1] + gy),
            pupil=min(0.80, max(0.12, pupil)),
            upper=unit(upper * (1.0 - shut) * (1.0 - hand.pull.at(alpha))),
            lower=unit(lower * (1.0 - 0.45 * shut)),
            blood=unit(blood),
            pulse=self.beat.at(alpha),
            breath=math.sin(2.0 * math.pi * self.breath),
            marks=reflexes.marks_array(),
            tears=self.tears.value,
            flow=t,
            prey=None if mind.swallowed else hand.prey_at(alpha),
        )

    def render(self, ctx):
        return self.body.draw(self.pose_at(ctx.alpha, ctx.t))

    def debug(self):
        mind, reflexes = self.mind, self.reflexes
        return {
            "mood": mind.mood,
            "pain": mind.pain.value,
            "anger": mind.anger.value,
            "trust": mind.trust.value,
            "opinion": mind.trust.rest,
            "pokes": mind.pokes,
            "hardened": mind.hardened,
            "fatigue": mind.fatigue.value,
            "curiosity": mind.curiosity.value,
            "alarm": mind.alarm.value,
            "dizziness": mind.dizziness.value,
            "strain": mind.strain.value,
            "staring": mind.staring,
            "stroke": self.hand.stroke,
            "grab": self.hand.grab or "-",
            "flinch": reflexes.flinch.value,
            "marks": len(reflexes.marks),
        }
