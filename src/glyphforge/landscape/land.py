"""What a scene says about a landscape. Plain data: nothing here touches the GPU."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

import numpy as np

from glyphforge.landscape.camera import Camera, Vec3
from glyphforge.landscape.ground import Ground

Rgb = tuple[float, float, float]


@dataclass(frozen=True)
class Quality:
    """What the player trades for speed. It never changes what happens in the scene."""

    cell: tuple[int, int] = (6, 10)  # pixels of one letter of the world
    figure_cell: tuple[int, int] = (4, 7)  # the same for the figure
    grass: int = 70_000  # strokes
    mirror: int = 2  # water that mirrors: 2 every cell, 1 every second one, 0 none
    mirror_grass: bool = True
    samples: int = 4  # smoothing of strokes: 0, 2 or 4


@dataclass(frozen=True, eq=False)
class Land:
    """Everything that stays the same while a landscape is shown. Build it once per file.

    ``letters`` holds one entry per material: seven strings from sparse to dense, each with
    eight letters to choose from. ``marks`` are single letters that shaders name by number.

    ``look`` and ``shapes`` are GLSL of the scene. ``look`` must define ``glow``,
    ``grass_color`` and ``sprite``; ``shapes`` must define ``world``, ``figure``,
    ``figure_space``, ``shade``, ``sky`` and ``ripple``. What they do is described in
    ``gpu/shaders/landscape/common.glsl``.
    """

    ground: Ground
    letters: Sequence[Sequence[str]]
    marks: str
    look: str
    shapes: str
    sprites: np.ndarray  # (n, 4) float32, handed to ``sprite``; the last one is the kind
    background: Rgb = (0.016, 0.016, 0.034)
    seed: int = 4  # of the grass

    def __post_init__(self) -> None:
        for number, rows in enumerate(self.letters):
            if len(rows) != 7 or any(len(row) != 8 for row in rows):
                raise ValueError(f"material {number} needs 7 rows of 8 letters")
        if self.sprites.ndim != 2 or self.sprites.shape[1] != 4:
            raise ValueError(f"sprites must be (n, 4), got {self.sprites.shape}")


@dataclass(frozen=True, eq=False)
class Bend:
    """How far grass is pushed over: (rows, cols, 2) float32 along x and z, about -1..1."""

    push: np.ndarray
    corner: tuple[float, float]
    size: tuple[float, float]


@dataclass(frozen=True)
class Sign:
    """A few letters on the screen itself, not in the landscape."""

    text: str
    x: float  # scene units, the middle of the text
    y: float
    color: Rgb
    strength: float = 1.0


@dataclass(eq=False)
class Landscape:
    """What ``Scene.render`` returns instead of a ``Shading`` when the GPU shades the cells."""

    land: Land
    camera: Camera
    t: float
    figure: Vec3 | None = None  # the middle of the figure; its letters stay on it
    drift: tuple[float, float] = (0.0, 0.0)  # sum of Camera.drift
    bend: Bend | None = None
    values: Mapping[str, float | Sequence | np.ndarray] = field(default_factory=dict)  # uniforms
    signs: Sequence[Sign] = ()
    quality: Quality = Quality()

    @property
    def bg(self) -> np.ndarray:
        """(3,) float32, the one background color, like ``Frame.bg``."""
        return np.asarray(self.land.background, np.float32)
