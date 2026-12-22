"""Named colors and a brightness-to-color ramp."""

from __future__ import annotations

from collections.abc import Mapping

import numpy as np


def rgb(hex_color: str) -> np.ndarray:
    """``"#ff8000"`` -> (3,) float32 in 0..1."""
    text = hex_color.lstrip("#")
    if len(text) != 6:
        raise ValueError(f"expected #rrggbb, got {hex_color!r}")
    return np.array([int(text[i : i + 2], 16) for i in (0, 2, 4)], dtype=np.float32) / 255.0


class Palette:
    """Named colors plus a 256-entry lookup table.

    ``stops`` are the colors of the ramp from luma 0 to luma 1, evenly spaced.
    ``palette["name"]`` gives a (3,) float32 color.
    """

    def __init__(
        self, name: str, bg: str, stops: list[str], colors: Mapping[str, str] | None = None
    ) -> None:
        if len(stops) < 2:
            raise ValueError("a palette needs at least two stops")
        self.name = name
        self.bg = rgb(bg)
        self.colors = {key: rgb(value) for key, value in (colors or {}).items()}
        table = np.stack([rgb(stop) for stop in stops])
        at = np.linspace(0.0, len(stops) - 1, 256)
        self.lut = np.stack(
            [np.interp(at, np.arange(len(stops)), table[:, c]) for c in range(3)], axis=1
        ).astype(np.float32)  # (256, 3)

    def __getitem__(self, name: str) -> np.ndarray:
        return self.colors[name]

    def ramp(self, luma: np.ndarray) -> np.ndarray:
        """(rows, cols) luma 0..1 -> (rows, cols, 3) float32 color."""
        return self.lut[(np.clip(luma, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)]
