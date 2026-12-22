"""Protection for people who are sensitive to flashing light."""

from __future__ import annotations

import numpy as np

from glyphforge.core.frame import Frame

# A flash is a pair of opposing changes of at least 0.1 in relative luminance. When the
# picture can only brighten this fast, 0.1 takes 0.4 s: at most 2.5 flashes per second.
MAX_RISE = 0.25  # relative luminance per second
_GAMMA = 2.2


def mean_luminance(frame: Frame, density: np.ndarray) -> float:
    """Average relative luminance 0..1 of the drawn cells. ``density`` is per glyph."""
    weights = np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
    ink = density[frame.glyph]
    fg = np.maximum(frame.fg, 0.0) ** _GAMMA @ weights
    bg = np.maximum(frame.bg, 0.0) ** _GAMMA @ weights
    return float((fg * ink + bg * (1.0 - ink)).mean())


class FlashGuard:
    """Limits how fast the whole picture may brighten. It may darken at any speed.

    This covers the average of the full screen, before the pixel effects. Small areas that
    flash on their own are not detected.
    """

    def __init__(self) -> None:
        self._last: tuple[float, float] | None = None  # (time, displayed luminance)

    def limit(self, frame: Frame, density: np.ndarray, t: float) -> Frame:
        """Return ``frame``, dimmed if it would be too big a jump since the last call."""
        wanted = mean_luminance(frame, density)
        shown = wanted
        if self._last is not None:
            before, level = self._last
            shown = min(wanted, level + MAX_RISE * max(0.0, t - before))
        self._last = (t, shown)
        if shown >= wanted or wanted <= 0.0:
            return frame
        gain = np.float32((shown / wanted) ** (1.0 / _GAMMA))
        return Frame(frame.glyph, frame.fg * gain, frame.bg * gain)
