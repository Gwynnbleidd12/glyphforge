"""What surrounds the eye in this scene: skin, tears, the seam of a shut eye, the prey.

The eye itself is ``glyphforge.bodies.eye``. One brightness per cell drives everything: it
picks the character and dims the color. There are no outlines; the shape comes from
characters that thin out towards the lids. The look follows docs/look.
"""

import numpy as np

from glyphforge import RAMPS, Shading
from glyphforge import fields as F
from glyphforge.bodies.eye import GAZE, HALF, LID_FADE, PALETTE, EyeBody, Pose

__all__ = ["GAZE", "PALETTE", "Body", "Pose"]

SEAM = 0.034  # half thickness of the arc that is left when the eye is shut
SEAM_LIGHT = 0.52
TEARS = ((-0.62, 0.0), (0.08, 0.45), (0.70, 0.8))  # x and head start of every stream
TEAR_WIDTH = 0.022
TEAR_FALLS = 0.55  # units per second
PREY = (0.055, 0.125)  # radius of the hunted cursor and of the dark around it
SKIN = (0.05, 0.20, 0.14)  # base, clouds, fine grain
SOCKET = 0.35  # skin brightness right beside the eye
SPARKS = 0.012  # share of the skin cells that hold a red spark
SPARK = 0.42
DIMMEST = 0.30  # color of the darkest cells; the brightest are 1

STEPS = len(RAMPS["symbols"].chars)


class Body(EyeBody):
    """Precomputes what does not move and draws the rest."""

    def __init__(self, grid, seed, iris="crimson"):
        super().__init__(seed, iris)
        self.resize(grid)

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
        self.mottle = self.texture(x, y)

    def to_eye(self, point):
        """Scene units to the units of this eye, which shrinks in narrow windows."""
        return point[0] / self.scale, point[1] / self.scale

    def touches(self, x, y, pose):
        """True if a point in eye units is on the ball, not on a lid or the skin."""
        upper, lower = self.lids_at(x, pose)
        return upper < y < lower

    def draw(self, pose):
        """Shade the whole picture."""
        x, y = self.x, self.y * (1.0 + 0.012 * pose.breath)
        upper, lower = self.lids(pose, self.arch)
        inside = np.minimum(y - upper, lower - y)  # positive between the lids
        shows = F.smoothstep(0.0, LID_FADE, inside)

        # The skin: quiet, all over the screen, darkest right beside the eye.
        luma = self.skin * (1.0 + 0.05 * pose.breath)
        luma = luma * (SOCKET + (1.0 - SOCKET) * F.smoothstep(0.0, 0.30, -inside))
        luma = np.where(self.sparks, SPARK, luma)

        ball, color = self.eyeball(x, y, y - upper, pose, self.mottle)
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
