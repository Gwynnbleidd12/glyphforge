"""Starts right in one level, for trying it. It does not touch the saved game.

glyphforge play games/lidless/try_level.py
"""

from .scene import Lidless

NUMBER = 6  # the level to try


class TryLevel(Lidless):
    """The game, but it begins in level NUMBER and stays there."""

    remembers = False

    def setup(self, ctx):
        super().setup(ctx)
        self.enter_level(NUMBER - 1)

    def finish_level(self):
        self.enter_level(self.number)
