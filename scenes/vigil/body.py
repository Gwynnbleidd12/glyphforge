"""What the eye looks like. It draws a Pose and knows nothing about moods or input.

One brightness per cell drives everything: it picks the character and dims the color. There
are no outlines; the shape comes from characters that thin out towards the lids. The look
follows docs/look.
"""

import math
from dataclasses import dataclass, field

import numpy as np

from glyphforge import RAMPS, Palette, Shading
from glyphforge import fields as F

# --- shape, in scene units ---------------------------------------------------------------
HALF = 1.66  # half width of the eye; the screen is 1.78 at 16:9
UPPER = 0.93  # height of the opening above the corners when wide open
LOWER = 0.68  # and below
SHUT_AT = 0.16  # where the lids meet
LID_FADE = 0.10  # the characters thin out over this distance
SEAM = 0.034  # half thickness of the arc that is left when the eye is shut
SEAM_LIGHT = 0.52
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
TEARS = ((-0.62, 0.0), (0.08, 0.45), (0.70, 0.8))  # x and head start of every stream
TEAR_WIDTH = 0.022
TEAR_FALLS = 0.55  # units per second
PREY = (0.055, 0.125)  # radius of the hunted cursor and of the dark around it
RIM = 0.74  # where the dark outer edge of the iris starts, 0 pupil .. 1 outside
SKIN = (0.05, 0.20, 0.14)  # base, clouds, fine grain
SOCKET = 0.35  # skin brightness right beside the eye
SPARKS = 0.012  # share of the skin cells that hold a red spark
SPARK = 0.42
DIMMEST = 0.30  # color of the darkest cells; the brightest are 1

IRISES = {"crimson": "#ff2121", "amber": "#ff9e1f"}
PALETTE = Palette(
    "vigil",
    bg="#000000",
    stops=["#2f2321", "#9e756e", "#fff0e6"],
    colors={"bone": "#fff0e6", "skin": "#9e756e", "vein": "#ff1f24"} | IRISES,
)
STEPS = len(RAMPS["symbols"].chars)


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
    # (n, 4) float32 places that were hit: u, v on the ball, strength 0..1, growth 0..1
    tears: float = 0.0  # 0 dry, 1 streaming down
    flow: float = 0.0  # seconds, moves the drops
    prey: tuple[float, float] | None = None  # the cursor while it is hunted, eye units
    marks: np.ndarray = field(default_factory=lambda: np.zeros((0, 4), np.float32))


class Body:
    """Precomputes what does not move and draws the rest."""

    def __init__(self, grid, seed, iris="crimson"):
        self.seed = seed
        self.iris_color = PALETTE[iris]
        self.resize(grid)

    def noise(self, x, y, salt):
        """One octave of value noise, 0..1 float32."""
        return F.fbm(x, y, seed=self.seed + salt, octaves=1)

    def resize(self, grid):
        """Rebuild the textures for a new grid."""
        self.scale = scale = min(1.0, grid.aspect / (HALF * 1.07))  # fit narrow windows
        self.x = x = grid.x / scale
        self.y = y = grid.y / scale
        self.arch = np.maximum(1.0 - (x[0] / HALF) ** 2, 0.0)  # (cols,)

        base, clouds, grain = SKIN
        cloud = 0.6 * self.noise(x * 2.2 + 9.0, y * 2.2, 21) + 0.4 * self.noise(x * 7, y * 7, 22)
        self.skin = base + clouds * cloud + grain * self.noise(x * 60, y * 38, 23)
        self.sparks = np.random.default_rng(self.seed).random(x.shape) < SPARKS
        self.skin_color = np.where(self.sparks[..., None], PALETTE["vein"], PALETTE["skin"])
        self.mottle = 0.86 + 0.24 * self.noise(x * 30, y * 24, 3)

    def to_eye(self, point):
        """Scene units to the units of this eye, which shrinks in narrow windows."""
        return point[0] / self.scale, point[1] / self.scale

    def touches(self, x, y, pose):
        """True if a point in eye units is on the ball, not on a lid or the skin."""
        upper, lower = self.lids_at(x, pose)
        return upper < y < lower

    def lids_at(self, x, pose):
        """Height of the upper and the lower lid at one place, as floats."""
        arch = np.maximum(1.0 - (np.float32(x) / HALF) ** 2, 0.0)
        upper, lower = self.lids(pose, arch)
        return float(upper), float(lower)

    def lids(self, pose, arch=None):
        """(cols,) float32 y of the upper and lower lid for every column."""
        arch = self.arch if arch is None else arch
        shut = SHUT_AT * arch
        upper = F.mix(shut, -UPPER * arch**0.80, float(pose.upper))
        lower = F.mix(shut, LOWER * arch**0.95, float(pose.lower))
        return upper, np.maximum(lower, upper)

    def draw(self, pose):
        """Shade the whole picture."""
        x, y = self.x, self.y * (1.0 + 0.012 * pose.breath)
        upper, lower = self.lids(pose)
        inside = np.minimum(y - upper, lower - y)  # positive between the lids
        shows = F.smoothstep(0.0, LID_FADE, inside)

        # The skin: quiet, all over the screen, darkest right beside the eye.
        luma = self.skin * (1.0 + 0.05 * pose.breath)
        luma = luma * (SOCKET + (1.0 - SOCKET) * F.smoothstep(0.0, 0.30, -inside))
        luma = np.where(self.sparks, SPARK, luma)

        ball, color = self.eyeball(x, y, y - upper, pose)
        luma = F.mix(luma, ball, shows)
        color = F.mix(self.skin_color, color, shows[..., None])

        # What is left of a shut eye: a thin arc of the same thinning characters.
        gap = float((lower - upper).max())
        shut = F.smoothstep(0.16, 0.0, gap)
        if shut > 0.0:
            middle = 0.5 * (upper + lower)
            arc = shut * F.bump(y, middle, SEAM) * F.smoothstep(0.0, 0.30, self.arch)
            luma = np.maximum(luma, SEAM_LIGHT * arc)
            color = F.mix(color, PALETTE["bone"], np.minimum(2.0 * arc, 1.0)[..., None])

        if pose.tears > 0.0:
            luma, color = self.cry(luma, color, x, y - lower, pose)
        if pose.prey is not None:
            r = F.length(x - pose.prey[0], self.y - pose.prey[1])
            luma = luma * F.smoothstep(PREY[0], PREY[1], r) + F.smoothstep(PREY[0], 0.0, r) ** 0.5
            color = F.mix(color, 1.0, F.smoothstep(PREY[1], PREY[0], r)[..., None])

        # Darkness dims the color too, but never swallows it.
        level = DIMMEST + (1.0 - DIMMEST) * F.smoothstep(0.05, 0.75, luma)
        # Round to the nearest character; the mapper alone would always round down.
        luma = (np.clip(luma, 0.0, 1.0) * (STEPS - 1) + 0.5) / STEPS
        return Shading(luma=luma, color=color * level[..., None])

    def cry(self, luma, color, x, below, pose):
        """Thin streams with drops running down. ``below`` is the distance under the lid."""
        for x0, late in TEARS:
            wet = min(1.0, max(0.0, pose.tears * 1.8 - late))
            if wet == 0.0:
                continue
            cols = np.abs(x[0] - x0) < 5 * TEAR_WIDTH
            down = below[:, cols]
            path = x0 + 0.02 * np.sin(down * 9.0 + 7.0 * x0)
            line = F.bump(x[:, cols], path, TEAR_WIDTH)
            line = line * F.smoothstep(-0.02, 0.03, down) * F.smoothstep(1.1 * wet, wet, down)
            drops = np.mod(down - TEAR_FALLS * pose.flow + 3.0 * x0, 0.42) / 0.42
            light = line * (0.42 + 0.5 * drops**4)
            luma[:, cols] = np.maximum(luma[:, cols], light)
            color[:, cols] = F.mix(
                color[:, cols], PALETTE["bone"], np.minimum(line, 1.0)[..., None]
            )
        return luma, color

    def eyeball(self, x, y, under, pose):
        """Brightness and color of the ball, as if there were no lids.

        ``under`` is the distance below the upper lid.
        """
        cx, cy = GAZE[0] * pose.gaze[0], GAZE[1] * pose.gaze[1]
        # A ball in soft light, dimmer to the corners and in the shadow of the upper lid.
        luma = SCLERA * (1.0 - 0.30 * (x / HALF) ** 2 - 0.10 * y * y) * self.mottle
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
