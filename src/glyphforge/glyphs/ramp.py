"""Ordered sets of glyphs, from empty to full."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from glyphforge.glyphs.atlas import GlyphAtlas


@dataclass(frozen=True)
class Ramp:
    """Glyphs from darkest to brightest.

    With ``auto`` the order is taken from the density measured in the atlas instead of
    the order of ``chars``.
    """

    chars: str
    auto: bool = False

    def __post_init__(self) -> None:
        if len(self.chars) < 2:
            raise ValueError("a ramp needs at least two glyphs")

    def indices(self, atlas: GlyphAtlas) -> np.ndarray:
        """(len(chars),) uint16 atlas indices, empty to full."""
        missing = set(self.chars) - set(atlas.chars)
        if missing:
            raise ValueError(f"glyphs not in the atlas: {''.join(sorted(missing))!r}")
        found = atlas.encode(self.chars)
        if self.auto:
            found = found[np.argsort(atlas.density[found], kind="stable")]
        return found


RAMPS: dict[str, Ramp] = {
    "classic": Ramp(" .-:=+*#%@"),
    # No letters, so a picture does not read as text. Ordered by eye, not by density.
    "symbols": Ramp(" `-:=+*#%&@"),
    "dense": Ramp(
        " .'`^\",:;Il!i><~+_-?][}{1)(|/tfjrxnuvczXYUJCLQ0OZmwqpdbkhao*#MW&8%B@$", auto=True
    ),
    "blocks": Ramp(" ░▒▓█"),
    "binary": Ramp(" 10", auto=True),
}
