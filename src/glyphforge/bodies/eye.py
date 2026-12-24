"""A living eye: a ball with an iris and veins between two lids.

It works on any window of cells, so an eye can fill the screen or hang far away in a room.
Every brightness is 0..1 and drives both the character and its color. The look follows
docs/look.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from glyphforge import fields as F
from glyphforge.color import Palette

# --- shape, in eye units ---------------------------------------------------------------
HALF = 1.66  # half width of the eye; an eye that fills a 16:9 screen has scale 1
UPPER = 0.93  # height of the opening above the corners when wide open
LOWER = 0.68  # and below
SHUT_AT = 0.16  # where the lids meet
LID_FADE = 0.10  # the characters thin out over this distance
GAZE = (0.90, 0.42)  # how far the iris travels
IRIS = 0.57  # radius
GLINT = (0.085, 0.05)  # half size of the reflection inside a resting pupil

# --- brightness, 0..1 --------------------------------------------------------------------
SCLERA = 0.90
LID_SHADOW = 0.38  # how much the upper lid darkens the ball below it
IRIS_BODY = 0.50
IRIS_RING = 0.55  # added around the pupil
VEIN_COLOR = 0.85  # how red a vein gets
MARK_SIZE = (0.10, 0.52)  # radius of the veins around a hit: at once, and when grown
MARK_SPOT = 0.05  # radius of the sore spot itself
RIM = 0.74  # where the dark outer edge of the iris starts, 0 pupil .. 1 outside

IRISES = {"crimson": "#ff2121", "amber": "#ff9e1f"}
PALETTE = Palette(
    "eye",
    bg="#000000",
    stops=["#2f2321", "#9e756e", "#fff0e6"],
    colors={"bone": "#fff0e6", "skin": "#9e756e", "vein": "#ff1f24"} | IRISES,
)


@dataclass
class Pose:
    """Everything the body can show, for one moment."""

    gaze: tuple[float, float] = (0.0, 0.0)  # -1..1, where it looks
    pupil: float = 0.36  # radius as a share of the iris
    upper: float = 0.85  # 0 closed, 1 wide open
    lower: float = 0.85
    blood: float = 0.15  # 0 clear, 1 bloodshot
    pulse: float = 0.0  # 0..1, one heartbeat
    breath: float = 0.0  # -1..1
    tears: float = 0.0  # 0 dry, 1 streaming down
    flow: float = 0.0  # seconds, moves the drops
    prey: tuple[float, float] | None = None  # the cursor while it is hunted, eye units
    # (n, 4) float32 places that were hit: u, v on the ball, strength 0..1, growth 0..1
    marks: np.ndarray = field(default_factory=lambda: np.zeros((0, 4), np.float32))


class EyeBody:
    """Draws the ball and the lids. What is around them is up to the scene."""

    def __init__(self, seed: int = 0, iris: str = "crimson") -> None:
        self.seed = seed
        self.iris_color = PALETTE[iris]

    def noise(self, x, y, salt):
        """One octave of value noise, 0..1 float32."""
        return F.fbm(x, y, seed=self.seed + salt, octaves=1)

    def texture(self, x, y):
        """Fine uneven brightness of the ball; it does not move, so it can be kept."""
        return 0.86 + 0.24 * self.noise(x * 30, y * 24, 3)

    def opening(self, x, y, pose):
        """The eye without anything around it: brightness, color and how much of it shows.

        ``x`` and ``y`` are a ``(rows, cols) float32`` window of cell centers in eye units
        (0, 0 in the middle, corners at x = -HALF and HALF). Returns ``(rows, cols)``,
        ``(rows, cols, 3)`` and ``(rows, cols)`` float32; the last is 0 outside the lids.
        """
        upper, lower = self.lids(pose, np.maximum(1.0 - (x[0] / HALF) ** 2, 0.0))
        shows = F.smoothstep(0.0, LID_FADE, np.minimum(y - upper, lower - y))
        luma, color = self.eyeball(x, y, y - upper, pose, self.texture(x, y))
        return luma * shows, color, shows

    def lids_at(self, x, pose):
        """Height of the upper and the lower lid at one place, as floats."""
        arch = np.maximum(1.0 - (np.float32(x) / HALF) ** 2, 0.0)
        upper, lower = self.lids(pose, arch)
        return float(upper), float(lower)

    def lids(self, pose, arch):
        """(cols,) float32 y of the upper and lower lid.

        ``arch`` is 1 in the middle of the eye and 0 at its corners.
        """
        shut = SHUT_AT * arch
        upper = F.mix(shut, -UPPER * arch**0.80, float(pose.upper))
        lower = F.mix(shut, LOWER * arch**0.95, float(pose.lower))
        return upper, np.maximum(lower, upper)

    def eyeball(self, x, y, under, pose, texture):
        """Brightness and color of the ball, as if there were no lids.

        ``under`` is the distance below the upper lid, ``texture`` comes from :meth:`texture`.
        """
        cx, cy = GAZE[0] * pose.gaze[0], GAZE[1] * pose.gaze[1]
        # A ball in soft light, dimmer to the corners and in the shadow of the upper lid.
        luma = SCLERA * (1.0 - 0.30 * (x / HALF) ** 2 - 0.10 * y * y) * texture
        luma = luma * (1.0 - LID_SHADOW + LID_SHADOW * F.smoothstep(0.0, 0.26, under))

        u, v = x - 0.5 * cx, y - 0.5 * cy
        veins = self.veins(u, v, x, pose)
        if len(pose.marks):
            self.add_marks(veins, u, v, pose.marks)
        color = F.mix(PALETTE["bone"], PALETTE["vein"], veins[..., None])

        # Turned to the side, the iris looks narrower.
        dx = (x - cx) / math.sqrt(1.0 - (cx / 2.0) ** 2)
        dy = (y - cy) / math.sqrt(1.0 - (cy / 2.0) ** 2)
        r = F.length(dx, dy)
        on = F.smoothstep(IRIS + 0.015, IRIS - 0.015, r)
        pupil = IRIS * pose.pupil * (1.0 + 0.03 * pose.pulse)
        luma = F.mix(luma, self.iris(dx, dy, r, pupil), on)
        color = F.mix(color, self.iris_color, on[..., None])

        # A small reflection inside the pupil. It shrinks with it.
        size = min(1.0, pupil / 0.20)
        gx, gy = (dx + 0.03 * size) / (GLINT[0] * size), (dy - 0.02 * size) / (GLINT[1] * size)
        glint = np.exp(-((gx * gx + gy * gy) ** 2))
        return np.maximum(luma, glint), F.mix(color, 1.0, glint[..., None])

    def iris(self, dx, dy, r, pupil):
        """Brightness only: a hot ring around the pupil, a dim body, a thick dark rim."""
        q = np.clip((r - pupil) / (IRIS - pupil), 0.0, 1.0)  # 0 at the pupil, 1 outside
        away = np.maximum(r, 1e-4)
        c, s = dx / away, dy / away
        fibre = 0.6 * self.noise(c * 9 + 2 * r, s * 9, 11) + 0.4 * self.noise(c * 22, s * 22, 12)
        luma = (IRIS_BODY + IRIS_RING * F.bump(q, 0.16, 0.20)) * (0.62 + 0.70 * fibre)
        return luma * F.smoothstep(1.0, RIM, q) * F.smoothstep(pupil - 0.01, pupil + 0.03, r)

    def veins(self, u, v, x, pose):
        """0..1 thin ridges of warped noise near the corners. ``u, v`` move with the ball."""
        blood = pose.blood * (1.0 + 0.25 * pose.pulse)
        warp_x, warp_y = self.noise(u * 4, v * 4, 5), self.noise(u * 5, v * 5, 6)
        field = self.noise(u * 3.2 + 1.5 * warp_x, v * 7 + 1.5 * warp_y, 7) - 0.5
        # Distance to the ridge in cells, so a vein is one cell thin wherever it runs.
        down, right = np.gradient(field)
        ridge = np.abs(field) / np.maximum(F.length(right, down), 1e-3)
        # Broken into short pieces; more blood joins them.
        pieces = F.smoothstep(0.62 - 0.45 * blood, 0.80 - 0.45 * blood, self.noise(u * 9, v * 9, 8))
        start = 0.70 - 0.35 * blood
        reach = F.smoothstep(start, start + 0.60, np.abs(x))
        line = F.smoothstep(0.9 + 0.5 * blood, 0.2, ridge)
        return VEIN_COLOR * line * pieces * reach

    def add_marks(self, veins, u, v, marks):
        """Draw sore spots into ``veins``, with thin veins crawling away from each."""
        mu, mv, strength, growth = marks.T[:, :, None, None]  # (n, 1, 1) each
        small, big = MARK_SIZE
        radius = (small + (big - small) * growth) * (0.55 + 0.45 * strength)

        # One window of cells per mark, all of the same size, computed together.
        rows, cols = veins.shape
        du, dv = float(u[0, 1] - u[0, 0]), float(v[1, 0] - v[0, 0])
        high = min(int(2 * big / dv) + 2, rows)
        wide = min(int(2 * big / du) + 2, cols)
        top = np.clip(((marks[:, 1] - v[0, 0]) / dv).astype(int) - high // 2, 0, rows - high)
        left = np.clip(((marks[:, 0] - u[0, 0]) / du).astype(int) - wide // 2, 0, cols - wide)
        x = u[0][left[:, None] + np.arange(wide)][:, None, :] - mu  # (n, 1, wide)
        y = v[:, 0][top[:, None] + np.arange(high)][:, :, None] - mv  # (n, high, 1)
        x, y = np.broadcast_arrays(x, y)

        # Lines where noise over the angle crosses the middle; they bend with the distance.
        r = F.length(x, y)
        away = np.maximum(r, 1e-4)
        other = 5.0 * (mu * 7.0 + mv * 3.0)  # every mark gets its own pattern
        c, s = x / away * 2.6, y / away * 2.6
        line = self.noise(c + 2.2 * r + other, s - 1.7 * r, 31) - 0.5
        down, right = np.gradient(line, axis=(1, 2))
        ridge = np.abs(line) / np.maximum(F.length(right, down), 1e-3)
        crawl = F.smoothstep(0.9, 0.2, ridge) * F.smoothstep(1.0, 0.5, r / radius)
        spot = F.smoothstep(1.0, 0.0, r / (MARK_SPOT * (0.7 + strength)))
        red = np.maximum(crawl, spot) * (VEIN_COLOR * (0.35 + 0.65 * strength))
        # Every cell belongs to the nearest mark, so veins of two marks never cross and blur.
        windows = [np.s_[a : a + high, b : b + wide] for a, b in zip(top, left, strict=True)]
        share = r / radius
        nearest = np.full(veins.shape, np.inf, np.float32)
        for window, own in zip(windows, share, strict=True):  # only copies
            np.minimum(nearest[window], own, out=nearest[window])
        for window, own, color in zip(windows, share, red, strict=True):
            part = veins[window]
            np.maximum(part, np.where(own <= nearest[window], color, 0.0), out=part)
