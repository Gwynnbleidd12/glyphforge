"""glyphforge: a real-time engine for interactive ASCII / glyph scenes."""

from glyphforge import fields
from glyphforge.color import Palette
from glyphforge.color import presets as palettes
from glyphforge.core.config import Font
from glyphforge.core.context import RenderContext, UpdateContext
from glyphforge.core.frame import Frame, Shading
from glyphforge.core.grid import Grid
from glyphforge.fx import Fx
from glyphforge.glyphs import RAMPS, LumaMapper, Ramp, encode
from glyphforge.input.state import InputState
from glyphforge.scene.scene import Scene

__version__ = "0.6.0"

__all__ = [
    "RAMPS",
    "Font",
    "Frame",
    "Fx",
    "Grid",
    "InputState",
    "LumaMapper",
    "Palette",
    "Ramp",
    "RenderContext",
    "Scene",
    "Shading",
    "UpdateContext",
    "encode",
    "fields",
    "palettes",
]
