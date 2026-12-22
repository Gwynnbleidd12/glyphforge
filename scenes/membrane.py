"""A living skin: it leans toward the cursor, rings when poked, and keeps the scars."""

import math

import numpy as np

from glyphforge import RAMPS, Scene, Shading, palettes
from glyphforge import fields as F
from glyphforge.react import CellBuffer, Spring, Spring2

# --- feel: change a number and save, the window updates --------------------------------
FOLLOW_FREQ = 1.6  # Hz; higher = the skin follows the cursor faster
FOLLOW_DAMPING = 0.45  # below 1 it overshoots, 1 = no overshoot
LEAN = 0.34  # how far the skin is dragged toward the cursor
REACH = 0.62  # size of the area that leans
BULGE = 0.30  # height of the swelling under the cursor

PRESS_FREQ = 5.0  # Hz; how fast it dents while a button is held
PRESS_DAMPING = 0.5
PRESS_DEPTH = 0.42

SHOCK_FREQ = 4.0  # Hz; ringing of the whole skin after a poke
SHOCK_DAMPING = 0.12  # lower = rings longer
SHOCK_KICK = 11.0

WAVE_SPEED = 1.3  # units per second
WAVE_FADE = 0.75  # seconds
WAVE_WIDTH = 0.13
WAVE_HEIGHT = 0.16

SCAR_HALF_LIFE = 20.0  # seconds
SCAR_RADIUS = 0.09
SORENESS = 1.2  # how much harder it reacts where it is already scarred

BREATH_RATE = 0.18  # breaths per second
BREATH_DEPTH = 0.025

# --- look ------------------------------------------------------------------------------
RADIUS = 0.80
SKIN_SCALE = 5.0
RELIEF = 0.9  # strength of the light on slopes
MAX_WAVES = 8


class Membrane(Scene):
    """Move slowly, move fast, click softly, click hard, hold, and come back to a scar."""

    seed = 7
    palette = palettes.CRIMSON
    ramp = RAMPS["dense"]

    def setup(self, ctx):
        self.focus = Spring2(FOLLOW_FREQ, FOLLOW_DAMPING)
        self.presence = Spring(1.2, 1.0)  # 0 = nobody there, 1 = cursor over the window
        self.press = Spring(PRESS_FREQ, PRESS_DAMPING)
        self.shock = Spring(SHOCK_FREQ, SHOCK_DAMPING)
        self.scars = CellBuffer(ctx.grid, SCAR_HALF_LIFE)
        self.waves = np.zeros((MAX_WAVES, 4), np.float32)  # x, y, birth time, strength
        self.pokes = 0

    def update(self, ctx):
        cursor = ctx.input.cursor
        self.focus.target = cursor or (0.0, 0.0)
        self.presence.target = 1.0 if cursor else 0.0
        self.press.target = 1.0 if ctx.input.buttons else 0.0

        for poke in ctx.gestures.pokes:
            strength = poke.strength * (1.0 + SORENESS * self.scars.sample(poke.pos))
            self.shock.kick(SHOCK_KICK * strength)
            self.waves[self.pokes % MAX_WAVES] = (*poke.pos, ctx.t, strength)
            self.scars.splat(poke.pos, SCAR_RADIUS * (0.7 + 0.6 * poke.strength), poke.strength)
            self.pokes += 1
            ctx.emit("poke", strength=strength, pos=poke.pos)

        for part in (self.focus, self.presence, self.press, self.shock, self.scars):
            part.step(ctx.dt)

    def render(self, ctx):
        g = ctx.grid
        fx, fy = self.focus.at(ctx.alpha)
        presence = self.presence.at(ctx.alpha)
        shock = self.shock.at(ctx.alpha)
        breath = BREATH_DEPTH * math.sin(2 * math.pi * BREATH_RATE * ctx.t)

        # Where did the bit of skin now at (x, y) come from? This drags texture and rim.
        dx, dy = g.x - fx, g.y - fy
        near = np.exp(-(dx * dx + dy * dy) / (REACH * REACH))
        x, y = g.x - LEAN * fx * near, g.y - LEAN * fy * near
        r = F.length(x, y) / (RADIUS * min(1.0, g.aspect) + breath)

        # Height of the skin: swelling, dent while held, travelling waves.
        height = BULGE * presence * near * (1.0 + shock)
        height -= (
            PRESS_DEPTH * self.press.at(ctx.alpha) * np.exp(-(dx * dx + dy * dy) / (0.22 * 0.22))
        )
        height += self.wave_height(g, ctx.t)
        slope_y, slope_x = np.gradient(height, g.dy, g.dx)
        light = RELIEF * (0.5 * slope_x + 0.85 * slope_y)  # lamp up and to the left

        skin = F.fbm(x * SKIN_SCALE, y * SKIN_SCALE + 0.12 * ctx.t, seed=self.seed)
        veins = 1.0 - np.abs(2.0 * skin - 1.0) * 5.0
        body = 0.14 + 0.42 * F.smoothstep(0.3, 0.75, skin) + 0.14 * np.clip(veins, 0.0, 1.0)
        body = body + 0.5 * height + 0.32 * np.clip(light, -0.7, 1.6)

        inside = F.smoothstep(1.0, 0.94, r)
        rim = F.bump(r, 0.985, 0.03 + 0.012 * abs(shock))
        scars = self.scars.value
        luma = np.clip(inside * (body + 0.6 * scars) + 0.75 * rim, 0.0, 1.0)

        color = self.palette.ramp(luma)
        wound = np.clip(2.2 * scars * inside, 0.0, 1.0)[..., None]
        color = F.mix(color, self.palette["blood"] * (0.6 + 0.8 * luma[..., None]), wound)
        return Shading(luma=luma, color=color)

    def wave_height(self, g, t):
        """(rows, cols) float32 sum of the rings that are still travelling."""
        x, y, birth, strength = self.waves.T
        age = t - birth
        alive = (strength > 0.0) & (age >= 0.0) & (age < 5.0 * WAVE_FADE)
        if not alive.any():
            return np.float32(0.0)
        x, y, age, strength = (v[alive][:, None, None] for v in (x, y, age, strength))
        d = (F.length(g.x - x, g.y - y) - WAVE_SPEED * age) / WAVE_WIDTH
        size = WAVE_HEIGHT * strength * np.exp(-age / WAVE_FADE)
        return (size * np.exp(-d * d) * np.cos(2.5 * d)).sum(axis=0)

    def save_state(self):
        return {"focus": self.focus.value, "scars": self.scars.save(), "pokes": self.pokes}

    def load_state(self, state):
        self.focus.snap(state["focus"])
        self.scars.load(state["scars"])
        self.pokes = state["pokes"]

    def debug(self):
        return {
            "focus": self.focus.value,
            "shock": self.shock.value,
            "scarred": float(self.scars.value.mean()),
            "pokes": self.pokes,
        }
