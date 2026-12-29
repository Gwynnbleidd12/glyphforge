"""Play the shore of UNMIRRORED by itself in a real window and print the timings.

    python scripts/shore_walk.py [low|medium|high] [seconds] [full]

The walk goes along the water and into it while the camera turns once around the knight.
"""

import sys
from pathlib import Path

from glyphforge.input.script import ScriptInput
from glyphforge.runtime.live import LiveApp

SCENE = Path(__file__).resolve().parents[1] / "games" / "unmirrored" / "scene.py"


def walk() -> ScriptInput:
    """About 12 seconds: into the lake, along the shore, over land, camera all around."""
    return ScriptInput(
        [
            {"t": 0.3, "key_down": "w"},
            {"t": 1.5, "look": [900, 0], "over": 2.0},
            {"t": 4.0, "key_down": "a"},
            {"t": 4.5, "look": [1200, 60], "over": 3.0},
            {"t": 6.0, "key_up": "a"},
            {"t": 7.5, "look": [900, -60], "over": 2.5},
            {"t": 10.5, "key_up": "w"},
        ]
    )


if __name__ == "__main__":
    quality = sys.argv[1] if len(sys.argv) > 1 else "high"
    seconds = float(sys.argv[2]) if len(sys.argv) > 2 else 12.0
    app = LiveApp(SCENE, forget=False, audio=False)
    app._remember = lambda wait=False: None  # leave the player's saved place alone
    app._lose_focus = lambda: None
    app._restart()
    scene = app.simulation.scene
    scene.setup(app.simulation._context(app.simulation.input))
    scene.quality = quality
    app.simulation.source = walk()
    if "full" in sys.argv:  # what F11 does
        app.window.fullscreen = True
        app._apply_vsync()
    app.paused = False
    app.run(seconds)
    print(quality, app.window.buffer_size)
    print("\n".join(app.profiler.report()))
