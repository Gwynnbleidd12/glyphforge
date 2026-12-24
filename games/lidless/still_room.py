"""A room for trying the Still One. Not part of the game and not in its menu.

    glyphforge play games/lidless/still_room.py

W A S D walk, mouse turns, F lantern. Get to the shining gate; then it starts again.
"""

from .level import Level
from .scene import Lidless


class StillRoom(Lidless):
    """One room, the Still One, a lantern and a way out."""

    levels = (Level.load("room_still.txt"),)
    remembers = False

    def setup(self, ctx):
        super().setup(ctx)
        self.enter_level(0)

    def finish_level(self):
        self.enter_level(0)
