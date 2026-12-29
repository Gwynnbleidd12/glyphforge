"""The base class of every scene."""

from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

from glyphforge.color.palette import Palette
from glyphforge.color.presets import MONO
from glyphforge.core.config import Font
from glyphforge.core.context import RenderContext, UpdateContext
from glyphforge.core.frame import Shading
from glyphforge.core.grid import Grid
from glyphforge.fx import Fx
from glyphforge.glyphs.ramp import RAMPS, Ramp
from glyphforge.landscape.land import Land, Landscape

if TYPE_CHECKING:
    from glyphforge.audio import Cut, Level, Loop, Sound


class Scene:
    """Subclass this. ``update`` changes state at 60 Hz; ``render`` only reads it."""

    seed: int = 0
    palette: Palette = MONO
    ramp: Ramp = RAMPS["classic"]
    gamma: float = 1.0
    cell: tuple[int, int] | None = None  # exact pixels; None = 8x16 times the DPI scale
    font: Font = Font()
    hysteresis: float = 0.25
    edges: float | None = None  # draw outlines where luma changes by this much, e.g. 0.2
    flashing: bool = False  # warn at start: this scene flashes strongly
    # "scene" hides the system cursor over the window. "captured" takes the mouse after a click
    # and reports its motion in ctx.input.look, until Esc gives it back.
    cursor: str = "system"
    # True: the scene draws its own menu. It gets Esc as a key, also when the window loses the
    # focus, and it holds the mouse exactly while ``cursor`` is "captured", without a click.
    has_menu: bool = False
    done: bool = False  # set it in update to close the window

    # Set this if ``render`` returns a Landscape, so its shaders are compiled before playing.
    land: Land | None = None

    remembers: bool = False  # keep save_state() between sessions; it must be plain JSON

    sounds: Mapping[str, Sound | Cut] = {}  # event name -> sound; see glyphforge.audio.sounds
    voices: Mapping[str, Loop] = {}  # continuous sounds, driven by voice_levels

    fx: Fx  # created by the engine before setup; set amounts in update

    def setup(self, ctx: UpdateContext) -> None:
        """Create the state. Called once, before the first update."""

    def update(self, ctx: UpdateContext) -> None:
        """Advance the state by one tick."""

    def render(self, ctx: RenderContext) -> Shading | Landscape:
        """Draw the state. Must not change it.

        A ``Shading`` holds finished cells. A ``Landscape`` describes a place that the GPU
        turns into cells; nothing ever comes back from there.
        """
        raise NotImplementedError

    def on_resize(self, grid: Grid) -> None:
        """The grid changed. Cell buffers held as attributes are already resampled."""

    def on_event(self, name: str, data: dict[str, Any]) -> None:
        """An event was emitted by this scene."""

    def voice_levels(self) -> Mapping[str, Level]:
        """How loud and how high every continuous voice is now. Only reads the state."""
        return {}

    def save_state(self) -> dict[str, Any] | None:
        """State to carry over a hot reload; None = start fresh.

        With ``remembers`` it also survives a restart (F5) and closing the window.
        """
        return None

    def load_state(self, state: dict[str, Any]) -> None:
        """Restore what :meth:`save_state` returned. Called after ``setup``."""

    def debug(self) -> dict[str, Any]:
        """Values to show in the F2 overlay."""
        return {}
