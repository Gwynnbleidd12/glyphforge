"""Shows the hand where there is no system cursor: in replays and videos."""

from __future__ import annotations

from glyphforge.core.config import TICK_RATE
from glyphforge.core.grid import Viewport
from glyphforge.gpu.renderer import Pointer
from glyphforge.runtime.simulation import Simulation

SIZE = 2.4  # cell heights
PRESSED = 0.86  # it gets this much smaller while a button is down
RING_TIME = 0.35  # seconds
RING = (0.5, 2.2)  # radius in cell heights, at the start and at the end


def pointer(simulation: Simulation, view: Viewport) -> Pointer | None:
    """The hand at the current tick. A scene without the system cursor gets none."""
    if simulation.scene.cursor in ("scene", "captured"):
        return None
    cell, state = view.cell[1], simulation.input
    size = SIZE * cell * (PRESSED if state.buttons else 1.0)
    tip = None if state.cursor is None else view.to_pixels(*state.cursor)
    ring = (0.0, 0.0, 0.0, 0.0)
    if simulation.last_press is not None:
        tick, x, y = simulation.last_press
        age = (simulation.tick_count - tick) / TICK_RATE / RING_TIME
        if age < 1.0:
            grown = 1.0 - (1.0 - age) ** 2
            radius = (RING[0] + (RING[1] - RING[0]) * grown) * cell
            ring = (*view.to_pixels(x, y), radius, 1.0 - age)
    return Pointer(tip, size, ring) if tip or ring[3] else None
