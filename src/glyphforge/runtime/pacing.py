"""Waiting for the display after every frame."""

from __future__ import annotations

import sys


def _windows_flush():
    """``DwmFlush``: wait until the Windows compositor has shown a frame. None elsewhere."""
    if sys.platform != "win32":
        return None
    import ctypes

    try:
        return ctypes.WinDLL("dwmapi").DwmFlush
    except (OSError, AttributeError):
        return None


class Pacer:
    """Shows one frame per screen refresh.

    A window on the Windows desktop is paced by the compositor. The driver's own vsync was
    measured to drop often from 60 to about 22 fps while another window had the focus. In
    fullscreen, and on other systems, the driver's vsync is used.
    """

    def __init__(self, vsync: bool, flush=None) -> None:
        self.vsync = vsync
        self._flush = flush or _windows_flush()
        self.by_compositor = False

    def choose(self, fullscreen: bool) -> bool:
        """Pick the way to wait. Returns whether the driver's vsync must be on."""
        self.by_compositor = self.vsync and not fullscreen and self._flush is not None
        return self.vsync and not self.by_compositor

    def wait(self) -> bool:
        """Call after the buffers were swapped. False if the compositor cannot be used any
        more; then call :meth:`choose` again."""
        if self.by_compositor and self._flush() != 0:  # anything but S_OK
            self._flush = None
            return False
        return True
