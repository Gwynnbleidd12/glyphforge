"""Engine constants and asset lookup."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

TICK_RATE = 60
DT = 1.0 / TICK_RATE
MAX_TICKS_PER_FRAME = 5

DEFAULT_CELL = (8, 16)
SIZES: dict[str, tuple[int, int]] = {
    "shorts": (1080, 1920),
    "square": (1080, 1080),
    "landscape": (1920, 1080),
}

_PACKAGE = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Font:
    """How the characters are drawn into their cells.

    ``wide`` fills the width of the cell even if tall characters such as brackets and
    accented capitals lose a pixel. Without it every character fits completely.
    """

    bold: bool = False
    wide: bool = False


def bundled_font(name: str = "JetBrainsMono-Regular.ttf") -> Path | None:
    """Path of a bundled font, from an installed wheel or a source checkout."""
    for root in (_PACKAGE, _PACKAGE.parents[1]):
        path = root / "assets" / "fonts" / name
        if path.is_file():
            return path
    return None


def default_font() -> Path:
    """Path of the bundled regular font."""
    path = bundled_font()
    if path is None:
        raise FileNotFoundError("bundled font not found: JetBrainsMono-Regular.ttf")
    return path


def parse_pair(text: str, what: str = "size") -> tuple[int, int]:
    """Parse ``"1600x900"`` into two positive integers."""
    try:
        a, b = (int(part) for part in text.lower().split("x"))
    except ValueError:
        raise ValueError(f"{what} must look like 1600x900, got {text!r}") from None
    if a <= 0 or b <= 0:
        raise ValueError(f"{what} must be positive, got {text!r}")
    return a, b


def parse_size(text: str) -> tuple[int, int]:
    """Parse a pixel size: a preset name or ``WIDTHxHEIGHT``."""
    return SIZES[text] if text in SIZES else parse_pair(text)
