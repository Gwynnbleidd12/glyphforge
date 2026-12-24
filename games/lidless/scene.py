"""LIDLESS, the first level: three seals, one gate, and the Eye.

W A S D walk, mouse turns, Shift runs, F lantern, Esc lets go of the mouse.
"""

import copy
import math
from dataclasses import asdict

import numpy as np

from glyphforge import RAMPS, Font, Scene
from glyphforge.audio import Level as Volume
from glyphforge.audio import sounds as snd
from glyphforge.bodies.eye import PALETTE
from glyphforge.fields import angle_between, mix, smoothstep
from glyphforge.react import Spring
from glyphforge.world import Camera, look

from . import sounds as own
from . import tuning as T
from .doors import Doors
from .eye import Eye
from .level import Level
from .look import PALE, RED, SEAL_GLOW, SEAL_RADIUS, Painter, finish, pose_of
from .player import Player

LEVEL = Level.load("level1.txt")  # read while loading; saving the map reloads the game

BLOOM, BLOOM_THRESHOLD, BLOOM_RADIUS = 0.15, 0.18, 1.1
CHROMA, CHROMA_HUNT = 0.05, 0.45
FILLS = 1.45  # the Eye over the whole screen when it has you
GRAB = 0.35  # seconds until it fills the screen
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
    cursor = "captured"

    sounds = {
        "beat": snd.heart(),
        "step": own.step(),
        "door": own.door(),
        "seal": own.seal(),
    }
    voices = {"room": snd.drone(), "hum": own.hum(), "stare": own.stare()}

    def setup(self, ctx):
        self.painter = Painter(LEVEL, self.seed)
        self.catches = 0
        self.sharp = Spring(2.5, 0.9)  # how bright and red the Eye is
        self.fx.bloom.amount = BLOOM
        self.fx.bloom.threshold = BLOOM_THRESHOLD
        self.fx.bloom.radius = BLOOM_RADIUS
        self.begin()

    def begin(self):
        """The level from the start."""
        self.player = Player(*LEVEL.player, LEVEL.start_angle)
        self.eye = Eye(*LEVEL.eye)
        self.eye.back_to_patrol(LEVEL)
        self.doors = Doors(LEVEL)
        self.taken = [False] * len(LEVEL.seals)
        self.told = 99.0  # seconds since the last seal was taken
        self.locks = [0.0] * len(LEVEL.seals)  # how bright each part of the gate shines
        self.phase = "play"  # "caught", "escaped"
        self.phase_time = 0.0
        self.clock = 0.0
        self.heart = 0.0
        self.sharp.snap(0.0)
        self.keep_last()

    def save_state(self):
        return {
            "player": asdict(self.player),
            "eye": asdict(self.eye),
            "taken": self.taken,
            "told": self.told,
            "locks": self.locks,
            "raised": self.doors.raised,
            "wait": self.doors.wait,
            "phase": self.phase,
            "phase_time": self.phase_time,
            "clock": self.clock,
            "heart": self.heart,
            "catches": self.catches,
        }

    def load_state(self, state):
        state = copy.deepcopy(state)
        player, eye = Player(**state.pop("player")), Eye(**state.pop("eye"))
        spots = [(player.x, player.y), (eye.x, eye.y)]
        if any(LEVEL.map.blocked(*LEVEL.map.tile(*p)) for p in spots):
            return  # the map changed under their feet: start over
        if len(state["taken"]) != len(LEVEL.seals) or len(state["raised"]) != len(LEVEL.doors):
            return
        self.player, self.eye = player, eye
        self.doors.raised, self.doors.wait = state.pop("raised"), state.pop("wait")
        self.doors.last = list(self.doors.raised)
        self.eye.waypoint %= len(LEVEL.waypoints)
        for name, value in state.items():
            setattr(self, name, value)
        self.sharp.snap(self.eye.focus)
        self.keep_last()

    # -- every tick --------------------------------------------------------------------

    def update(self, ctx):
        self.keep_last()
        self.phase_time += ctx.dt
        if self.phase == "play":
            self.play(ctx)
        elif self.phase_time >= (T.CAUGHT_TIME if self.phase == "caught" else T.ESCAPED_TIME):
            self.begin()
        self.sharp.target = self.eye.focus
        self.sharp.step(ctx.dt)
        self.fx.chroma.amount = CHROMA + CHROMA_HUNT * unit(self.sharp.value) * self.near()

    def play(self, ctx):
        player, eye = self.player, self.eye
        self.clock += ctx.dt
        if "f" in ctx.input.keys_pressed:
            player.lit = not player.lit
            ctx.emit("lantern", on=player.lit)
        noise = player.step(ctx.dt, ctx.input.keys_down, ctx.input.look, self.doors.bodies)
        if player.stepped:
            ctx.emit("step", strength=T.STEP_LOUD[player.running])
        spots = [(player.x, player.y), (eye.x, eye.y)]
        for place, opens in self.doors.step(ctx.dt, spots):
            self.hear(ctx, "door", place, 1.0 if opens else 0.7, T.DOOR_HEARD)
        before = eye.state
        eye.step(ctx.dt, LEVEL, self.doors, player, noise, ctx.rng)
        if eye.state != before:
            ctx.emit("eye", to=eye.state)

        here = (player.x, player.y)
        self.told += ctx.dt
        for i, place in enumerate(LEVEL.seals):
            if not self.taken[i] and math.dist(here, place) < T.REACH:
                self.taken[i], self.told = True, 0.0
                ctx.emit("seal", strength=0.8, left=self.taken.count(False))
        count = self.taken.count(True)
        for i, light in enumerate(self.locks):
            self.locks[i] += (float(i < count) - light) * min(1.0, 1.5 * ctx.dt)
        # The gate is part of the wall, so its tile starts half a tile before its middle.
        if all(self.taken) and math.dist(here, LEVEL.exit) < 0.5 + T.REACH:
            self.enter(ctx, "escaped")
        elif eye.state == "hunt" and eye.seeing and math.dist(here, (eye.x, eye.y)) < T.CATCH:
            self.catches += 1
            self.enter(ctx, "caught")
        self.beat(ctx)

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
        """0 the Eye is far away .. 1 it is right here. Walls do not matter to a heart."""
        away = math.dist((self.player.x, self.player.y), (self.eye.x, self.eye.y))
        return smoothstep(*T.HEAR_EYE, away)

    def voice_levels(self):
        if self.phase == "escaped" or self.blackout() > 0.0:
            return {}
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
        self.last = (player.x, player.y, player.angle, player.walked, eye.x, eye.y)

    def blackout(self):
        """0..1 at the end of being caught."""
        if self.phase != "caught":
            return 0.0
        return unit((self.phase_time - (T.CAUGHT_TIME - 2.0 * BLINK_OUT)) / BLINK_OUT)

    def render(self, ctx):
        player, eye, grid = self.player, self.eye, ctx.grid
        now = (player.x, player.y, player.angle, player.walked, eye.x, eye.y)
        x, y, angle, walked, eye_x, eye_y = (
            mix(a, b, ctx.alpha) for a, b in zip(self.last, now, strict=True)
        )
        grabbed = smoothstep(0.0, GRAB, self.phase_time) if self.phase == "caught" else 0.0
        if grabbed:  # you are turned towards it
            angle += grabbed * float(angle_between(math.atan2(eye_y - y, eye_x - x), angle))
        sway = T.SWAY * player.pace * math.sin(2.0 * math.pi * walked / T.STRIDE)
        camera = Camera(x, y, angle, T.FOV, 0.5 + sway)
        raised = self.doors.at(ctx.alpha)
        # Behind a door that moves one can see the room; the slab is drawn over it later.
        view = look(self.doors.closed(tuple(r == 0.0 for r in raised)), camera, grid)
        moving = tuple(0.0 < r < 1.0 for r in raised)

        t, sharp = ctx.t, self.sharp.at(ctx.alpha)
        wave = math.sin(11.0 * t) * math.sin(7.3 * t + 1.0) + 0.5 * math.sin(23.0 * t)
        lantern = float(player.lit) * (1.0 + T.FLICKER * wave)
        lights = [(eye_x, eye_y, mix(T.GLOW, T.GLOW_SHARP, sharp), T.GLOW_RADIUS, RED)]
        seals = [p for p, taken in zip(LEVEL.seals, self.taken, strict=True) if not taken]
        lights += [(*p, SEAL_GLOW, SEAL_RADIUS, PALE) for p in seals]
        shine = sum(self.locks) / len(self.locks)
        if shine > 0.01:
            lights.append((*LEVEL.doorstep, 0.6 * shine, 3.0, PALE))
        self.painter.shadows = self.doors.sight
        pose = pose_of(eye, (x, y), 0.8, t)
        things = [(p, "seal", None) for p in seals]
        if not grabbed:
            things.append(((eye_x, eye_y), "eye", pose))
        if grabbed == 1.0:  # nothing of the world is left to see
            luma, color = np.zeros(grid.shape, np.float32), np.zeros((*grid.shape, 3), np.float32)
        else:
            solid, shown = view, []
            self.painter.edge = None
            if any(moving):
                slabs = look(self.doors.closed(tuple(r < 1.0 for r in raised)), camera, grid)
                doors = [
                    (p, r) for p, r, moves in zip(LEVEL.doors, raised, moving, strict=True) if moves
                ]
                solid, shown = self.painter.hang(view, slabs, doors)
            luma, color = self.painter.world(solid, lantern, lights)
            things += [(p, "door", (at, luma[at], color[at])) for p, at in shown]
            self.painter.gate(view, luma, color, lantern, self.locks)

        for place, kind, more in sorted(things, key=lambda i: -math.dist((x, y), i[0])):
            if kind == "seal":
                self.painter.seal(view, luma, color, place, t)
            elif kind == "eye":
                self.painter.creature(view, luma, color, place, more, t)
            else:  # the door again, over everything that is farther away
                at, luma[at], color[at] = more

        if grabbed:
            luma *= 1.0 - grabbed
            pose.gaze = (0.03 * math.sin(31.0 * t), 0.03 * math.sin(37.0 * t))
            pose.pupil = mix(T.PUPIL_NARROW, 0.55, smoothstep(0.4, 1.2, self.phase_time))
            scale = mix(0.5, FILLS, grabbed) * max(1.0, grid.aspect / 1.78)
            luma, color = self.painter.swallow(grid, luma, color, pose, scale)
        if self.phase == "escaped":
            gone = smoothstep(0.0, 1.2, self.phase_time)
            seconds = int(self.clock)
            text = f"{seconds // 60}:{seconds % 60:02d}" if gone == 1.0 else ""
            return finish(luma, color, 1.0 - gone, text)
        text = ""
        if self.phase == "play" and self.told < T.TOLD:
            text = "  ".join("(o)" if taken else "(-)" for taken in sorted(self.taken)[::-1])
        return finish(luma, color, 1.0 - self.blackout(), text, at=0.85)

    def debug(self):
        eye, player = self.eye, self.player
        return {
            "eye": eye.state,
            "sees you": eye.seeing,
            "focus": eye.focus,
            "distance": math.dist((player.x, player.y), (eye.x, eye.y)),
            "lantern": player.lit,
            "position": (player.x, player.y),
            "seals": self.taken.count(True),
            "caught": self.catches,
        }
