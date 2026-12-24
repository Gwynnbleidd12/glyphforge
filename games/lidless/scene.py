"""LIDLESS: eight levels, a gate at the end of each, and the Eye.

W A S D walk, mouse turns, Shift runs, F lantern, Esc opens the menu.
"""

import copy
import math
from dataclasses import asdict

import numpy as np

from glyphforge import RAMPS, Font, Scene
from glyphforge.audio import Level as Volume
from glyphforge.audio import sounds as snd
from glyphforge.bodies.eye import PALETTE, Pose
from glyphforge.fields import angle_between, mix, smoothstep
from glyphforge.react import Spring
from glyphforge.world import Camera, look, sees

from . import sounds as own
from . import tuning as T
from .doors import Doors
from .eye import Eye
from .level import Level
from .look import (
    BONE,
    PALE,
    RED,
    SEAL_GLOW,
    SEAL_RADIUS,
    Painter,
    finish,
    pose_of,
    title,
    tremble,
)
from .menu import NUMERALS, Menu, Settings
from .player import Player
from .still import Still
from .stones import Stone

# Read while loading; saving a map reloads the game. I is about light, II about noise,
# III about both, IV about lamps, V about stones,
# VI about the Still One, VII about both at once,
# VIII about the light of the Eye.
LEVELS = [Level.load(f"level{n}.txt") for n in range(1, 9)]

BLOOM, BLOOM_THRESHOLD, BLOOM_RADIUS = 0.15, 0.18, 1.1
CHROMA, CHROMA_HUNT = 0.05, 0.45
FILLS = 1.45  # the Eye over the whole screen when it has you
GRAB = 0.35  # seconds until it fills the screen
PEEK = 0.1  # tiles; less than the body, so it never looks out of a wall
GATE_FREEZES = 2.6  # tiles; the light of an open gate holds the Still One, too
BLINK_OUT = 0.35  # seconds of black at the end of being caught


def unit(value):
    """Keep a number in 0..1."""
    return min(1.0, max(0.0, value))


class Lidless(Scene):
    """Connects player, Eye and level to the engine."""

    seed = 7
    palette = PALETTE
    ramp = RAMPS["symbols"]
    cell = (10, 17)
    font = Font(bold=True, wide=True)
    cursor = "system"  # "captured" while one plays
    levels = None  # other levels than LEVELS, for rooms to try things in
    has_menu = True
    remembers = True

    sounds = {
        "beat": snd.heart(),
        "step": own.step(),
        "door": own.door(),
        "seal": own.seal(),
        "douse": own.douse(),
        "clack": own.clack(),
        "menu": snd.wet_tick(0.12),
        "scrape": own.scrape(),
        "rattle": own.rattle(),
        "slam": own.door(),
    }
    voices = {"room": snd.drone(), "hum": own.hum(), "stare": own.stare()}

    def setup(self, ctx):
        self.painters = [Painter(level, self.seed) for level in self.all_levels]
        self.menu, self.settings = Menu(), Settings()
        self.reached = 0  # the level to continue with
        self.number = 0  # the level that is played
        self.catches = 0
        self.total = 0.0  # seconds in all finished levels
        self.intro = 0.0  # seconds until a new level is fully lit
        self.saved = None  # what a level with "saves: yes" starts from after a seal
        self.breaks = 0.0  # seconds the lantern still has where it breaks
        self.stare = [0.0, 0.0]  # where the Eye of the title looks
        self.sharp = Spring(2.5, 0.9)  # how bright and red the Eye is
        self.fx.bloom.amount = BLOOM
        self.fx.bloom.threshold = BLOOM_THRESHOLD
        self.fx.bloom.radius = BLOOM_RADIUS
        self.begin()

    @property
    def level(self):
        """The map that is played."""
        return self.all_levels[self.number]

    @property
    def all_levels(self):
        return self.levels or LEVELS

    @property
    def painter(self):
        return self.painters[self.number]

    def show(self, screen, at=None):
        """Change between the menu screens and "play". The mouse belongs to the game only there."""
        self.menu.open(screen, self.reached, at)
        self.cursor = "captured" if screen == "play" else "system"

    def enter_level(self, number):
        """Play a level from the start."""
        self.number, self.intro = number, T.INTRO
        self.reached = max(self.reached, number)
        self.saved, self.breaks = None, T.LANTERN_LASTS
        self.begin()
        self.show("play")

    def begin(self):
        """The level from the start, or from the last seal if the level saves."""
        self.player = Player(*self.level.player, self.level.start_angle)
        self.eye = None
        if self.level.eye and not self.level.late:
            self.wake_eye()
        self.still = Still(*self.level.still) if self.level.still else None
        self.doors = Doors(self.level)
        self.doors.block = self.level.still
        self.taken = [False] * len(self.level.seals)
        self.burning = [True] * len(self.level.lamps)
        self.flames = [1.0] * len(self.level.lamps)  # how bright, 0 a while after it went out
        self.stones = [Stone(*p) for p in self.level.stones]  # all that are not carried
        self.pocket = 0  # how many are carried
        self.told = 99.0  # seconds since the last seal was taken
        self.counted = 99.0  # and since a stone was picked up or thrown
        # How bright each part of the gate shines. Without seals it is open from the start.
        self.locks = [0.0] * len(self.level.seals) or [1.0]
        self.taker = "eye"  # or "still": who caught the player
        self.phase = "play"  # "caught", "escaped"
        self.phase_time = 0.0
        self.clock = 0.0
        self.heart = 0.0
        self.sharp.snap(0.0)
        if self.saved:
            self.taken = list(self.saved["taken"])
            self.player = Player(*self.saved["place"], self.saved["angle"])
            self.clock = self.saved["clock"]
            self.locks = [float(i < sum(self.taken)) for i in range(len(self.taken))]
            if self.level.chase and all(self.taken):
                self.eye.go("chase")
        self.player.lit = not self.broken
        self.keep_last()

    @property
    def broken(self):
        """True when the lantern is gone for good."""
        return not self.level.lantern and self.breaks <= 0.0

    def wake_eye(self):
        """The Eye begins its patrol."""
        self.eye = Eye(*self.level.eye)
        self.eye.back_to_patrol(self.level)

    def save_state(self):
        return {
            "screen": self.menu.screen,
            "before": self.menu.before,
            "settings": asdict(self.settings),
            "reached": self.reached,
            "number": self.number,
            "total": self.total,
            "intro": self.intro,
            "stare": list(self.stare),
            "player": asdict(self.player),
            "eye": asdict(self.eye) if self.eye else None,
            "still": asdict(self.still) if self.still else None,
            "taker": self.taker,
            "taken": self.taken,
            "burning": self.burning,
            "flames": self.flames,
            "stones": [asdict(stone) for stone in self.stones],
            "pocket": self.pocket,
            "counted": self.counted,
            "told": self.told,
            "locks": self.locks,
            "raised": self.doors.raised,
            "wait": self.doors.wait,
            "phase": self.phase,
            "phase_time": self.phase_time,
            "clock": self.clock,
            "heart": self.heart,
            "saved": self.saved,
            "breaks": self.breaks,
            "catches": self.catches,
        }

    def load_state(self, state):
        state = copy.deepcopy(state)
        self.settings = Settings.of(state.pop("settings", {}))
        self.reached = min(state.pop("reached", 0), len(self.all_levels) - 1)
        number, screen = state.pop("number", 0), state.pop("screen", "title")
        before = state.pop("before", "title")
        if number >= len(self.all_levels):
            return
        self.number = number
        self.begin()
        self.show(screen)
        self.menu.before = before
        player, eye, still = (
            Player(**state.pop("player")),
            state.pop("eye"),
            state.pop("still", None),
        )
        awake = self.level.eye and (not self.level.late or any(state["taken"]))
        if (eye is None, still is None) != (not awake, self.still is None):
            return  # the level has other creatures now
        eye, still = eye and Eye(**eye), still and Still(**still)
        spots = [(who.x, who.y) for who in (player, eye, still) if who]
        if any(self.level.map.blocked(*self.level.map.tile(*p)) for p in spots):
            return  # the map changed under their feet: start over
        if len(state["taken"]) != len(self.level.seals) or len(state["raised"]) != len(
            self.level.doors
        ):
            return
        lamps = len(self.level.lamps)
        if any(len(state.get(k, ())) != lamps for k in ("burning", "flames")):
            return
        stones = [Stone(**stone) for stone in state.pop("stones", ())]
        if len(stones) + state.get("pocket", 0) != len(self.level.stones):
            return
        saved = state.get("saved")
        if saved and self.level.map.blocked(*self.level.map.tile(*saved["place"])):
            return
        self.player, self.eye, self.still, self.stones = player, eye, still, stones
        self.doors.block = (still.x, still.y) if still else None
        self.doors.raised, self.doors.wait = state.pop("raised"), state.pop("wait")
        self.doors.last = list(self.doors.raised)
        if eye:
            eye.waypoint %= len(self.level.waypoints)
        for name, value in state.items():
            setattr(self, name, value)
        self.sharp.snap(eye.focus if eye else 0.0)
        self.keep_last()

    # -- every tick --------------------------------------------------------------------

    def update(self, ctx):
        self.keep_last()
        if self.menu.screen != "play":
            self.choose(ctx)
            return
        if "escape" in ctx.input.keys_pressed:
            self.show("pause")
            self.fx.chroma.amount = 0.0
            return
        self.phase_time += ctx.dt
        self.intro = max(0.0, self.intro - ctx.dt)
        if self.phase == "play":
            self.play(ctx)
        elif self.phase == "caught":
            if self.phase_time >= T.CAUGHT_TIME:
                self.begin()
        elif self.phase_time >= (T.END_TIME if self.level.chase else T.ESCAPED_TIME):
            self.finish_level()
        self.sharp.target = self.eye.focus if self.eye else 0.0
        self.sharp.step(ctx.dt)
        shift = CHROMA + CHROMA_HUNT * unit(self.sharp.value) * self.near()
        self.fx.chroma.amount = 0.0 if self.settings.calm else shift

    def finish_level(self):
        """On to the next one, or back to the title after the last."""
        self.total += self.clock
        if self.number + 1 < len(self.all_levels):
            self.enter_level(self.number + 1)
        else:
            self.reached = 0
            self.show("title")

    def choose(self, ctx):
        """One tick of a menu."""
        x, y = ctx.input.cursor or (0.0, 0.0)
        k = min(1.0, 5.0 * ctx.dt)
        self.stare[0] += (unit(0.5 + 0.35 * x) * 2.0 - 1.0 - self.stare[0]) * k
        self.stare[1] += (unit(0.5 + 0.35 * y) * 2.0 - 1.0 - self.stare[1]) * k
        chosen = self.menu.chosen
        name = self.menu.step(ctx.input, ctx.grid, self.settings, self.reached)
        if name is not None or self.menu.chosen != chosen:
            ctx.emit("menu", strength=0.2 if name is None else 0.6)
        if name in ("new", "continue"):
            self.catches, self.total = 0, 0.0
            self.reached = self.reached if name == "continue" else 0
            self.enter_level(self.reached)
        elif name == "resume":
            self.show("play")
        elif name == "restart":
            self.enter_level(self.number)
        elif name == "settings":
            self.show("settings")
        elif name == "back":
            self.show(self.menu.before, at="settings")
        elif name == "title":
            self.show("title")
        elif name == "quit":
            self.done = True

    def play(self, ctx):
        player, eye = self.player, self.eye
        self.clock += ctx.dt
        if "f" in ctx.input.keys_pressed:
            if self.broken:
                ctx.emit("menu", strength=0.4)  # a dry click
            else:
                player.lit = not player.lit
                ctx.emit("lantern", on=player.lit)
        if not self.level.lantern and self.breaks > 0.0:
            self.breaks -= ctx.dt
            if self.broken:
                player.lit = False
                ctx.emit("douse", strength=1.0)
        turn = (ctx.input.look[0] * self.settings.speed, 0.0)
        noise = player.step(ctx.dt, ctx.input.keys_down, turn, self.doors.bodies)
        if player.stepped:
            ctx.emit("step", strength=T.STEP_LOUD[player.running])
        spots = [(player.x, player.y), *([(eye.x, eye.y)] if eye else [])]
        for place, opens in self.doors.step(ctx.dt, spots):
            self.hear(ctx, "door", place, 1.0 if opens else 0.7, T.DOOR_HEARD)
        loud, noise_at = T.NOISE_REACH if noise else 0.0, None
        if self.tend_lamps(ctx):
            loud = max(loud, T.LAMP_NOISE)
        fell = self.tend_stones(ctx)
        if fell:
            loud, noise_at = T.STONE_NOISE, fell
        if eye:
            before = eye.state
            lamplit = self.lamplit((player.x, player.y))
            dark = None if self.level.lantern else T.NOTICE_GLOW
            eye.step(ctx.dt, self.level, self.doors, player, loud, ctx.rng, lamplit, noise_at, dark)
            if eye.state != before:
                ctx.emit("eye", to=eye.state)
        taken = self.still is not None and self.step_still(ctx)

        here = (player.x, player.y)
        self.told += ctx.dt
        for i, place in enumerate(self.level.seals):
            if not self.taken[i] and math.dist(here, place) < T.REACH:
                self.taken[i], self.told = True, 0.0
                ctx.emit("seal", strength=0.8, left=self.taken.count(False))
                if self.level.late and self.eye is None:
                    self.wake_eye()
                    self.last = (*self.last[:4], self.eye.x, self.eye.y)
                    ctx.emit("eye", to="patrol")
                if self.level.chase and all(self.taken):
                    self.eye.go("chase")
                    ctx.emit("eye", to="chase")
                if self.level.saves:
                    self.saved = {
                        "taken": list(self.taken),
                        "place": list(place),
                        "angle": player.angle + math.pi,  # towards the way out
                        "clock": self.clock,
                    }
        count = self.taken.count(True)
        for i, light in enumerate(self.locks):
            self.locks[i] += (float(i < count or not self.taken) - light) * min(1.0, 1.5 * ctx.dt)
        # The gate is part of the wall, so its tile starts half a tile before its middle.
        if all(self.taken) and math.dist(here, self.level.exit) < 0.5 + T.REACH:
            self.enter(ctx, "escaped")
            if self.level.chase:
                ctx.emit("slam", strength=1.0)  # the gate, behind you
        elif taken:
            self.catches += 1
            self.taker = "still"
            self.enter(ctx, "caught")
            ctx.emit("slam", strength=1.0)
        elif (
            eye
            and eye.state in ("hunt", "chase")
            and eye.seeing
            and math.dist(here, (eye.x, eye.y)) < T.CATCH
        ):
            self.catches += 1
            self.taker = "eye"
            self.enter(ctx, "caught")
        self.beat(ctx)

    def tend_stones(self, ctx):
        """Pick up, throw and fly. Returns the place where a stone came down in this tick."""
        player, fell = self.player, None
        here = (player.x, player.y)
        self.counted += ctx.dt
        for stone in list(self.stones):
            near = not stone.flies and math.dist(here, (stone.x, stone.y)) < T.STONE_REACH
            if near and self.pocket < T.STONES:
                self.stones.remove(stone)
                self.pocket, self.counted = self.pocket + 1, 0.0
                ctx.emit("menu", strength=0.5)
        if self.pocket and any(button == "right" for button, _, _ in ctx.input.pressed):
            self.pocket, self.counted = self.pocket - 1, 0.0
            stone = Stone(*here)
            stone.throw(*here, player.angle)
            self.stones.append(stone)
            ctx.emit("throw")
        for stone in self.stones:
            what = stone.step(ctx.dt, self.doors.bodies)
            place = (stone.x, stone.y)
            if what:
                strength = 1.0 if what == "land" else 0.5
                self.hear(ctx, "clack", place, strength, T.STONE_HEARD)
            if what == "land":
                fell = place
            if stone.flies and not stone.landed:
                for i, lamp in enumerate(self.level.lamps):
                    if self.burning[i] and math.dist(lamp, place) < T.STONE_HITS:
                        self.burning[i] = False
                        self.hear(ctx, "douse", lamp, 1.0, T.STONE_HEARD)
        return fell

    def tend_lamps(self, ctx):
        """Put out the lamp in reach when E is pressed. True if one went out in this tick."""
        for i, burns in enumerate(self.burning):
            if not burns:
                self.flames[i] = max(0.0, self.flames[i] - ctx.dt / T.LAMP_OUT)
        i = self.lamp_in_reach((self.player.x, self.player.y))
        if i is None or "e" not in ctx.input.keys_pressed:
            return False
        self.burning[i] = False
        self.hear(ctx, "douse", self.level.lamps[i], 0.9, T.LAMP_RADIUS)
        return True

    def lamp_in_reach(self, here):
        """The number of the nearest burning lamp that can be put out from ``here``, or None."""
        lamps = zip(self.level.lamps, self.burning, strict=True)
        near = [(math.dist(here, p), i) for i, (p, burns) in enumerate(lamps) if burns]
        near = [n for n in near if n[0] < T.LAMP_REACH]
        near = [n for n in near if sees(self.doors.sight, here, self.level.lamps[n[1]])]
        return min(near)[1] if near else None

    def lamplit(self, place):
        """True if the light of a burning lamp falls on a place."""
        return any(
            burns and math.dist(place, p) < T.LAMP_RADIUS and sees(self.doors.sight, p, place)
            for p, burns in zip(self.level.lamps, self.burning, strict=True)
        )

    def step_still(self, ctx):
        """One tick of the Still One. True when it takes the player."""
        player, still = self.player, self.still
        # The picture between two ticks starts from the last one, so both views count. A look
        # from a little to the left and right finds what is about to show behind a corner.
        x, y, angle = player.x, player.y, player.angle
        dx, dy = -PEEK * math.sin(angle), PEEK * math.cos(angle)
        eyes = [(x + dx, y + dy, angle), (x - dx, y - dy, angle), self.last[:3]]
        lamps = [(*self.level.doorstep, GATE_FREEZES)] if min(self.locks) > 0.5 else []
        burning = zip(self.level.lamps, self.burning, strict=True)
        lamps += [(*p, T.LAMP_RADIUS) for p, burns in burning if burns]
        fov = T.FOV + self.settings.fov
        other = (self.eye.x, self.eye.y) if self.eye else None
        what = still.step(
            ctx.dt, self.level, self.doors, player, eyes, lamps, fov, ctx.grid.aspect, other
        )
        place = (still.x, still.y)
        if what == "step":
            self.hear(ctx, "scrape", place, T.STILL_LOUD, T.STILL_HEARD)
        elif what == "warn":
            self.hear(ctx, "rattle", place, 1.0, T.STILL_HEARD)
        return what == "take"

    def enter(self, ctx, phase):
        self.phase, self.phase_time = phase, 0.0
        ctx.emit(phase, seconds=round(self.clock, 1))

    def side(self, place):
        """(angle, distance) of a place as seen by the player; positive is to the right."""
        dx, dy = place[0] - self.player.x, place[1] - self.player.y
        return math.atan2(dy, dx) - self.player.angle, math.hypot(dx, dy)

    def hear(self, ctx, name, place, strength, reach):
        """Announce something that sounds from a place in the world."""
        side, away = self.side(place)
        near = unit(1.0 - away / reach)
        if near > 0.0:
            pan = math.sin(side) * unit(away) * ctx.grid.aspect / 0.7
            ctx.emit(name, strength=strength * near**1.5, pos=(pan, 0.0))

    def beat(self, ctx):
        low, high = T.HEART
        self.heart += mix(low, high, self.near()) / 60.0 * ctx.dt
        if self.heart >= 1.0:
            self.heart -= 1.0
            ctx.emit("beat", strength=mix(*T.HEART_LOUD, self.near()))

    def near(self):
        """0 the Eye is far away .. 1 it is right here. Walls do not matter to a heart.

        The heart says nothing about the Still One, except when it reaches for you.
        """
        alarm = self.still.alarm if self.still else 0.0
        if self.eye is None:
            return alarm
        away = math.dist((self.player.x, self.player.y), (self.eye.x, self.eye.y))
        return max(alarm, smoothstep(*T.HEAR_EYE, away))

    def voice_levels(self):
        if self.menu.screen != "play":
            return {"room": Volume(T.ROOM)}
        if self.phase == "escaped" or self.blackout() > 0.0:
            return {}
        if self.eye is None:
            return {"room": Volume(T.ROOM)}
        side, away = self.side((self.eye.x, self.eye.y))
        behind = mix(T.HUM_BEHIND, 1.0, 0.5 + 0.5 * math.cos(side))
        loud = mix(*T.HUM, self.near()) * behind
        sharp = unit(self.sharp.value)
        pan = math.sin(side) * unit(away / 0.5)  # no side when it is on top of you
        return {
            "room": Volume(T.ROOM),
            "hum": Volume(loud, 1.0 + 0.35 * sharp, pan),
            "stare": Volume(sharp * mix(0.35, 1.0, self.near()), 1.0 + 0.2 * sharp, pan),
        }

    # -- the picture -------------------------------------------------------------------

    def keep_last(self):
        """What the frames between two ticks start from."""
        player, eye = self.player, self.eye
        spot = (eye.x, eye.y) if eye else (0.0, 0.0)
        self.last = (player.x, player.y, player.angle, player.walked, *spot)
        self.doors.last = list(self.doors.raised)

    def blackout(self):
        """0..1 at the end of being caught."""
        if self.phase != "caught":
            return 0.0
        return unit((self.phase_time - (T.CAUGHT_TIME - 2.0 * BLINK_OUT)) / BLINK_OUT)

    def lids(self, alpha=1.0):
        """How far the Eye is open, 0..1. Only in the last level it blinks, until the chase."""
        if not self.level.chase or self.eye.state == "chase":
            return 1.0
        time = (self.eye.clock + (alpha - 1.0) / 60.0) % T.BLINKS_EVERY
        return abs(1.0 - 2.0 * time / T.BLINK) if time < T.BLINK else 1.0

    def ending(self, grid):
        """After the last gate: darkness, and in it one blink."""
        luma, color = np.zeros(grid.shape, np.float32), np.zeros((*grid.shape, 3), np.float32)
        part = (self.phase_time - T.END_DARK) / T.END_BLINK
        if 0.0 < part < 1.0:
            lids = smoothstep(0.0, 0.35, part) * smoothstep(1.0, 0.75, part)
            pose = Pose((0.0, 0.0), 0.30, lids, lids, 0.6, 0.0)
            luma, color = self.painter.swallow(grid, luma, color, pose, 0.6)
        return finish(luma, color)

    def render(self, ctx):
        menu, words = self.menu, []
        if menu.screen == "play":
            return self.render_world(ctx)
        names = menu.lines(self.reached)
        for i, (name, row) in enumerate(zip(names, menu.rows(len(names), ctx.grid), strict=True)):
            text = menu.text(name, self.settings, self.reached)
            mark = "  " if i != menu.chosen else "> "
            text = f"{mark}{text}{mark[::-1].replace('>', '<')}"
            if menu.screen == "settings":  # its lines have arrows of their own
                text = f"{mark}{text[2:-2]}  "
            words.append((row, text, PALE if i == menu.chosen else 0.55 * BONE))
        if "title" in (menu.screen, menu.before if menu.screen == "settings" else ""):
            return title(ctx, self.painter.eye, self.stare, menu.screen == "title", words)
        return self.render_world(ctx, words)

    def render_world(self, ctx, menu=()):
        """What the player sees; dark behind the lines of a menu."""
        player, eye, grid = self.player, self.eye, ctx.grid
        if self.phase == "escaped" and self.level.chase and self.phase_time > 0.6 and not menu:
            return self.ending(grid)
        spot = (eye.x, eye.y) if eye else (0.0, 0.0)
        now = (player.x, player.y, player.angle, player.walked, *spot)
        x, y, angle, walked, eye_x, eye_y = (
            mix(a, b, ctx.alpha) for a, b in zip(self.last, now, strict=True)
        )
        grabbed = smoothstep(0.0, GRAB, self.phase_time) if self.phase == "caught" else 0.0
        walled = bool(grabbed) and self.taker == "still"
        if walled:  # you are turned to the wall, and it comes closer until it is all there is
            still = self.still
            side = math.atan2(still.y - y, still.x - x)
            angle += grabbed * float(angle_between(side, angle))
            gap = math.dist((x, y), (still.x, still.y)) - 0.5 * math.sqrt(2.0) - 0.12
            close = smoothstep(0.1, 0.9, self.phase_time) * max(0.0, gap)
            x, y = x + close * math.cos(side), y + close * math.sin(side)
        elif grabbed:  # you are turned towards it
            angle += grabbed * float(angle_between(math.atan2(eye_y - y, eye_x - x), angle))
        sway = (
            self.settings.sway * T.SWAY * player.pace * math.sin(2.0 * math.pi * walked / T.STRIDE)
        )
        camera = Camera(x, y, angle, T.FOV + self.settings.fov, 0.5 + sway)
        raised = self.doors.at(ctx.alpha)
        # Behind a door that moves one can see the room; the slab is drawn over it later.
        view = look(self.doors.closed(tuple(r == 0.0 for r in raised)), camera, grid)
        moving = tuple(0.0 < r < 1.0 for r in raised)

        t, sharp = ctx.t, self.sharp.at(ctx.alpha)
        wave = math.sin(11.0 * t) * math.sin(7.3 * t + 1.0) + 0.5 * math.sin(23.0 * t)
        flicker = 0.0 if self.settings.calm else T.FLICKER
        lantern = float(player.lit) * (1.0 + flicker * wave)
        if not self.level.lantern:  # it stutters more and more before it breaks
            left = unit(self.breaks / T.LANTERN_LASTS)
            stutter = 0.0 if self.settings.calm else unit(1.5 * wave - 1.6 * left)
            lantern *= math.sqrt(left) * (1.0 - 0.8 * stutter)
        if walled:
            lantern = max(lantern, (0.6 if self.settings.calm else 1.4) * grabbed)
        lights = []
        if eye:
            lids = self.lids(ctx.alpha)
            glow = mix(T.GLOW, T.GLOW_SHARP, sharp) * (0.15 + 0.85 * lids)
            radius = T.CHASE_RADIUS if eye.state == "chase" else T.GLOW_RADIUS
            lights.append((eye_x, eye_y, glow, radius, RED))
        seals = [p for p, taken in zip(self.level.seals, self.taken, strict=True) if not taken]
        lights += [(*p, SEAL_GLOW, SEAL_RADIUS, PALE) for p in seals]
        ducks = self.lamp_in_reach((player.x, player.y))
        steady = 0.0 if self.settings.calm else 0.04
        lamps = [
            T.LAMP
            * burns
            * (0.7 if i == ducks else 1.0)
            * (1.0 + steady * math.sin(13.0 * t + 5.0 * i) * math.sin(7.7 * t + 2.0))
            for i, burns in enumerate(self.flames)
        ]
        shine = sum(self.locks) / len(self.locks)
        if shine > 0.01:
            lights.append((*self.level.doorstep, 0.6 * shine, 3.0, PALE))
        self.painter.shadows = self.doors.sight
        pose = pose_of(eye, (x, y), 0.8, t, lids) if eye else None
        things = [(p, "seal", None) for p in seals]
        for i, (place, burns) in enumerate(zip(self.level.lamps, self.flames, strict=True)):
            things.append((place, "lamp", (burns, float(i == ducks))))
        for s in self.stones:
            light = lantern / (1.0 + T.FALLOFF * math.dist((x, y), (s.x, s.y)) ** 2)
            light = max(light, 0.6 * self.lamplit((s.x, s.y)))
            things.append(((s.x, s.y), "stone", (s.z, light)))
        if eye and (walled or not grabbed):
            things.append(((eye_x, eye_y), "eye", pose))
        if grabbed == 1.0 and not walled:  # nothing of the world is left to see
            luma, color = np.zeros(grid.shape, np.float32), np.zeros((*grid.shape, 3), np.float32)
        else:
            solid, shown = view, []
            self.painter.edge = None
            if any(moving):
                slabs = look(self.doors.closed(tuple(r < 1.0 for r in raised)), camera, grid)
                doors = [
                    (p, r)
                    for p, r, moves in zip(self.level.doors, raised, moving, strict=True)
                    if moves
                ]
                solid, shown = self.painter.hang(view, slabs, doors)
            luma, color = self.painter.world(solid, lantern, lights, lamps)
            things += [(p, "door", (at, luma[at], color[at])) for p, at in shown]
            self.painter.gate(view, luma, color, lantern, self.locks)

        for place, kind, more in sorted(things, key=lambda i: -math.dist((x, y), i[0])):
            if kind == "seal":
                self.painter.seal(view, luma, color, place, t)
            elif kind == "stone":
                self.painter.stone_at(view, luma, color, place, *more)
            elif kind == "lamp":
                self.painter.lamp(view, luma, color, place, *more, t)
            elif kind == "eye":
                self.painter.creature(view, luma, color, place, more, t)
            else:  # the door again, over everything that is farther away
                at, luma[at], color[at] = more

        if self.still and self.still.alarm > 0.0 and self.phase == "play":
            side, away = self.side((self.still.x, self.still.y))
            strength = math.sin(math.pi * min(1.0, 0.15 + 0.85 * self.still.alarm))
            tremble(
                view, luma, color, side, away, strength * (0.6 if self.settings.calm else 1.0), t
            )
        if grabbed and not walled:
            luma *= 1.0 - grabbed
            if not self.settings.calm:
                pose.gaze = (0.03 * math.sin(31.0 * t), 0.03 * math.sin(37.0 * t))
            pose.pupil = mix(T.PUPIL_NARROW, 0.55, smoothstep(0.4, 1.2, self.phase_time))
            scale = mix(0.5, FILLS, grabbed) * max(1.0, grid.aspect / 1.78)
            luma, color = self.painter.swallow(grid, luma, color, pose, scale)
            if self.settings.calm:
                luma *= 0.5
        if menu:
            return finish(luma, color, 0.22, menu)
        if self.phase == "escaped":
            gone = smoothstep(0.0, 0.5 if self.level.chase else 1.2, self.phase_time)
            seconds = int(self.clock)
            if self.number + 1 == len(self.all_levels):  # the end: all levels together
                seconds = int(self.total + self.clock)
            text = f"{seconds // 60}:{seconds % 60:02d}"
            words = [(grid.rows // 2, text, PALE)] if gone == 1.0 else []
            return finish(luma, color, 1.0 - gone, words)
        words = []
        if self.phase == "play" and self.told < T.TOLD:
            text = "  ".join("(o)" if taken else "(-)" for taken in sorted(self.taken)[::-1])
            words = [(int(0.85 * grid.rows), text, PALE)]
        elif self.phase == "play" and self.counted < T.TOLD:
            text = " ".join("o" if i < self.pocket else "." for i in range(T.STONES))
            words = [(int(0.85 * grid.rows), text, BONE)]
        if self.intro > 0.0 and self.levels is None:
            words = [(grid.rows // 2, NUMERALS[self.number], PALE)]
        bright = smoothstep(0.5 * T.INTRO, 0.0, self.intro) * (1.0 - self.blackout())
        return finish(luma, color, bright, words)

    def debug(self):
        eye, still, player = self.eye, self.still, self.player
        here = (player.x, player.y)
        out = {
            "screen": self.menu.screen,
            "level": self.number + 1,
            "lantern": player.lit,
            "in lamplight": self.lamplit(here),
            "position": here,
            "stones": self.pocket,
            "seals": self.taken.count(True),
            "caught": self.catches,
        }
        if eye:
            out |= {
                "eye": eye.state,
                "sees you": eye.seeing,
                "focus": eye.focus,
                "distance": math.dist(here, (eye.x, eye.y)),
            }
        if still:
            out |= {
                "still one": (still.x, still.y),
                "still lit": still.lit,
                "still alarm": still.alarm,
                "still distance": math.dist(here, (still.x, still.y)),
            }
        return out
