"""UNMIRRORED, first milestone: the shore.

    glyphforge play games/unmirrored/scene.py

W A S D walk, mouse turns the camera, 1 2 3 quality, R back to the start.
"""

import math

import numpy as np

from glyphforge import Scene
from glyphforge.landscape import Landscape, Quality, Sign, Trail

from . import tuning as T
from .follow import Follow
from .knight import Knight, turn_to
from .shore import make_land, toward_castle

LAND = make_land()  # once per load of the file; shared by every start

QUALITIES = {
    "low": Quality(
        cell=(8, 14), figure_cell=(5, 9), grass=28_000, mirror=1, mirror_grass=False, samples=2
    ),
    "medium": Quality(cell=(7, 12), figure_cell=(5, 8), grass=50_000, mirror=2, samples=2),
    "high": Quality(cell=(6, 10), figure_cell=(4, 7), grass=75_000, mirror=2, samples=2),
}
NAMES = {"low": "düşük", "medium": "orta", "high": "yüksek"}
KEYS = {"1": "low", "2": "medium", "3": "high"}

# The moon stands where the study puts its image: on the lake, right of the knight.
_MOON = np.array([0.5189, 0.3998, -0.7556])
MOON = tuple((_MOON / np.linalg.norm(_MOON)).tolist())
RED = (1.0, 0.24, 0.18)
PALE = (0.62, 0.68, 0.86)
HINT = ("W A S D yürü    fare kamera", "1 2 3 kalite    R başa dön")


class Unmirrored(Scene):
    """The lake shows everything except the knight."""

    seed = 11
    cursor = "captured"
    land = LAND
    remembers = True

    def setup(self, ctx):
        self.quality = "high"
        self.said = -10.0  # when the quality was changed
        self.t = 0.0
        self.begin(Knight())

    def begin(self, knight, yaw=T.START_YAW, height=T.START_HEIGHT):
        """Start with this knight, everything else at rest."""
        self.knight = knight
        knight.place(LAND.ground)
        self.camera = Follow(knight.x, knight.y, knight.z, yaw, height)
        self.trail = Trail((-13.0, -9.0), (28.0, 22.0), half_life=T.GRASS_BACK)

    def update(self, ctx):
        self.t = ctx.t
        keys = ctx.input.keys_down
        for key, name in KEYS.items():
            if key in ctx.input.keys_pressed:
                self.quality, self.said = name, ctx.t
        if "r" in ctx.input.keys_pressed:
            self.begin(Knight())
        ahead, right = self.camera.heading()
        a = ("w" in keys) - ("s" in keys)
        b = ("d" in keys) - ("a" in keys)
        size = math.hypot(a, b) or 1.0
        wish = tuple((a * ahead[i] + b * right[i]) / size for i in range(2))
        knight = self.knight
        knight.step(ctx.dt, ctx.t, wish, LAND.ground)
        if knight.splashed:
            ctx.emit("splash", strength=0.5)
        self.trail.fade(ctx.dt)
        push = (0.35 * knight.vx / T.WALK, 0.35 * knight.vz / T.WALK)
        self.trail.press(knight.x, knight.z, T.GRASS_RADIUS, push)
        self.camera.step(ctx.dt, ctx.input.look, knight)

    def render(self, ctx):
        camera, drift = self.camera.at(ctx.alpha)
        pose = self.knight.pose(ctx.alpha)
        x, y, z = pose["knight"]
        return Landscape(
            land=LAND,
            camera=camera,
            t=ctx.t,
            figure=(x, y + 1.4, z),
            drift=drift,
            bend=self.trail.bend(),
            values={
                **pose,
                "rings": self.knight.ripples(ctx.t),
                "ring_speed": T.RING_SPEED,
                "ring_life": T.RING_LIFE,
                "moon": MOON,
            },
            signs=self.signs(ctx, camera),
            quality=QUALITIES[self.quality],
        )

    def signs(self, ctx, camera):
        """The way to the castle when it is out of sight, and what the keys do."""
        out = []
        edge = ctx.grid.aspect
        yaw, wide = toward_castle(camera.eye[0], camera.eye[2])
        off = turn_to(camera.yaw, yaw)
        hidden = abs(off) - math.atan(camera.fov * edge) - 0.5 * wide
        shown = min(max(hidden / 0.15 + 0.5, 0.0), 1.0)
        if shown > 0.0:
            glow = shown * (0.80 + 0.20 * math.sin(2.0 * ctx.t))
            side = math.copysign(1.0, off)
            out.append(Sign(">" if side > 0 else "<", side * (edge - 0.07), -0.05, RED, glow))
        fresh = min(max(7.0 - ctx.t, 0.0), 1.0) if self.knight.walked < 1.5 else 0.0
        for row, text in enumerate(HINT):
            out.append(Sign(text, 0.0, 0.84 + 0.07 * row, PALE, 0.9 * fresh))
        said = min(max(self.said + 2.0 - ctx.t, 0.0), 1.0)
        out.append(Sign(f"kalite: {NAMES[self.quality]}", 0.0, -0.9, PALE, said))
        return out

    def save_state(self):
        k, c = self.knight, self.camera
        return {
            "quality": self.quality,
            "knight": [float(k.x), float(k.z), float(k.turn)],
            "camera": [float(c.yaw), float(c.height)],
        }

    def load_state(self, state):
        self.quality = state["quality"] if state.get("quality") in QUALITIES else "high"
        self.begin(Knight(*state["knight"]), *state["camera"])

    def debug(self):
        k = self.knight
        return {
            "quality": self.quality,
            "knight": (float(k.x), float(k.y), float(k.z)),
            "speed": math.hypot(k.vx, k.vz),
            "shore": LAND.ground.shore(k.x, k.z),
        }
