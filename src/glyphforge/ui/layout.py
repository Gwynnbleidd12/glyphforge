"""Divides the picture into the scene and the text around it."""

from __future__ import annotations

from dataclasses import dataclass

from glyphforge.core.grid import Rect, Viewport

LAYOUTS = ("scene", "code")
STACK_BELOW = 1.2  # width / height; narrower pictures put the code under the scene
SCENE_ROWS = 0.52  # share of the scene when the code is below it
SCENE_COLS = 0.58  # and when the code is beside it
TEXT_COLS = 60  # characters in a line of code; decides how big they are


@dataclass(frozen=True)
class Regions:
    """Where everything goes, in pixels of the whole picture."""

    outer: Viewport  # the whole picture
    scene: Viewport  # the cells of the scene; has its own coordinates
    text_cell: tuple[int, int]
    hud: Rect
    code: Rect | None = None

    def scaled(self, n: int) -> Regions:
        """The same picture with every pixel ``n`` times as big."""
        return Regions(
            self.outer.scaled(n),
            self.scene.scaled(n),
            (self.text_cell[0] * n, self.text_cell[1] * n),
            self.hud.scaled(n),
            self.code and self.code.scaled(n),
        )


@dataclass(frozen=True)
class Layout:
    """``scene``: nothing but the scene. ``code``: the scene and its source."""

    name: str = "scene"

    def __post_init__(self) -> None:
        if self.name not in LAYOUTS:
            raise ValueError(f"unknown layout {self.name!r}, choose from {', '.join(LAYOUTS)}")

    def split(self, outer: Viewport) -> Regions:
        """Divide a picture. The scene always gets whole cells."""
        width, height, (cw, ch) = outer.width, outer.height, outer.cell
        ox, oy = outer.origin
        stacked = width / height < STACK_BELOW
        if self.name == "scene":
            w = max(8, min(width, height) // TEXT_COLS)
            hud = Rect(0, max(0, height - 3 * w), width, min(height, 3 * w))
            return Regions(outer, outer, (w, 2 * w), hud)
        if stacked:
            rows, cols = max(1, round(outer.rows * SCENE_ROWS)), outer.cols
            left, top, across = 0, oy + rows * ch, width
        else:
            rows, cols = outer.rows, max(1, round(outer.cols * SCENE_COLS))
            left, top = ox + cols * cw, 0
            across = width - left
        w = max(6, across // TEXT_COLS)
        scene = Viewport(width, height, outer.cell, (rows, cols), (ox, oy))
        bar = min(3 * w, height - top)
        return Regions(
            outer,
            scene,
            (w, 2 * w),
            Rect(left, top, across, bar),
            Rect(left, top + bar, across, max(1, height - top - bar)),
        )
