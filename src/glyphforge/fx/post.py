"""Settings of the pixel effects. The work is done by ``gpu/postchain.py``."""

from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar

from glyphforge.fx.base import Effect


@dataclass
class ChromaShift(Effect):
    """Red and blue slide apart, up to one cell width."""

    safe: ClassVar[float] = 0.4


@dataclass
class Bloom(Effect):
    """A thin halo around bright characters. Keep it small: it must not fill the cells."""

    safe: ClassVar[float] = 0.5
    threshold: float = 0.35  # brightness where the glow starts
    radius: float = 1.0  # in cell heights


@dataclass
class Scanlines(Effect):
    """Dark horizontal lines, like an old monitor."""

    lines: float = 5.0  # per cell height


@dataclass
class Grain(Effect):
    """Film noise."""

    safe: ClassVar[float] = 0.3


@dataclass
class Vignette(Effect):
    """The corners get darker."""

    size: float = 0.75  # how much of the picture stays bright
