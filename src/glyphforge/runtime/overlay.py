"""Engine text drawn into the cells on top of the scene."""

from __future__ import annotations

import textwrap

import numpy as np

from glyphforge.core.frame import Frame
from glyphforge.glyphs.atlas import GlyphAtlas

PANEL = np.array([0.06, 0.07, 0.08], np.float32)  # behind all engine text
INFO = np.array([0.90, 0.92, 0.88], np.float32)
ERROR = np.array([1.00, 0.45, 0.40], np.float32)

HELP = [
    "F1  help          F2  debug overlay",
    "F3  pause         F4  single step",
    "F5  restart       F11 fullscreen",
    "F9  record        F10 mute",
    "F12 screenshot    Esc close",
    "A game takes the mouse: Esc lets go first.",
    "Saving the scene file reloads it.",
]


def draw_panel(
    frame: Frame,
    atlas: GlyphAtlas,
    lines: list[str],
    row: int = 0,
    col: int = 0,
    color: np.ndarray = INFO,
) -> Frame:
    """Return a copy of ``frame`` with a solid text panel; a negative ``row`` counts from the
    bottom. Text that does not fit is cut."""
    rows, cols = frame.shape
    width = min(cols - col, max((len(line) for line in lines), default=0) + 2)
    if row < 0:
        row = max(0, rows - len(lines) + row + 1)
    lines = lines[: rows - row]
    if width <= 2 or not lines:
        return frame
    text = "".join(f" {line}"[:width].ljust(width) for line in lines)
    out = Frame(frame.glyph.copy(), frame.fg.copy(), frame.bg)
    area = np.s_[row : row + len(lines), col : col + width]
    out.glyph[area] = atlas.encode(text).reshape(len(lines), width)
    out.fg[area] = color
    return out


def error_lines(message: str, cols: int, limit: int = 18) -> list[str]:
    """The end of a traceback, wrapped to the window."""
    lines: list[str] = []
    for line in message.strip().splitlines():
        lines += textwrap.wrap(line, max(20, cols - 4), subsequent_indent="    ") or [""]
    return lines[-limit:]
