"""First-person worlds made of square tiles, seen at cell resolution.

``x`` runs right and ``y`` runs down on the map; one tile is one unit and walls are one unit
high. Angles are in radians, 0 along x, growing towards y, which is a turn to the right.
"""

from glyphforge.world.map import Map, MapError
from glyphforge.world.move import slide
from glyphforge.world.paths import path, steps_to
from glyphforge.world.sight import clear, lit, sees
from glyphforge.world.view import Camera, Sprite, View, billboard, look

__all__ = [
    "Camera",
    "Map",
    "MapError",
    "Sprite",
    "View",
    "billboard",
    "clear",
    "lit",
    "look",
    "path",
    "sees",
    "slide",
    "steps_to",
]
