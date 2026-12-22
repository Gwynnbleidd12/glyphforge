"""Ready-made palettes."""

from glyphforge.color.palette import Palette

CRIMSON = Palette(
    "crimson",
    bg="#0a0607",
    stops=["#1c0a0e", "#4a1420", "#8c2433", "#c98a78", "#efe4d2"],
    colors={"bone": "#efe4d2", "burgundy": "#6b1424", "blood": "#c4142c", "ink": "#0a0607"},
)
MONO = Palette("mono", bg="#0b0b0c", stops=["#2a2a2c", "#f2f2f0"])
PHOSPHOR = Palette("phosphor", bg="#020a05", stops=["#06301a", "#19b35a", "#c8ffd8"])
AMBER = Palette("amber", bg="#0b0702", stops=["#3a2005", "#d98412", "#ffe9b8"])
ICE = Palette("ice", bg="#04080e", stops=["#0d2540", "#3f8fc4", "#e8f7ff"])
