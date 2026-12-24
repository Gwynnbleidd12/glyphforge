"""Film strips of what Vigil does with a hand: python scripts/vigil_reactions.py [out.png]"""

import sys
from pathlib import Path

from PIL import Image

from glyphforge.input.script import ScriptInput
from glyphforge.runtime.offline import render_still
from glyphforge.scene import load_scene_class

SCENE = Path(__file__).resolve().parents[1] / "scenes" / "vigil" / "scene.py"


def soft():
    """Wait beside the eye, then a gentle click on the white."""
    return ScriptInput().move((0.8, 0.1)).wait(1.0).poke()


def hard():
    """Rush in and click."""
    return ScriptInput().move((1.7, -0.9)).wait(1.0).move((0.8, 0.1), over=0.12).poke()


def many():
    """Five hard hits in different places."""
    script = ScriptInput().move((1.7, -0.9)).wait(0.3)
    for spot in ((0.9, 0.0), (-0.9, 0.1), (0.75, 0.3), (-0.75, -0.3), (1.15, -0.05)):
        script.move((spot[0], -0.95), over=0.3).move(spot, over=0.12).poke().wait(0.8)
    return script


def rush(script, times, side=1.0):
    """Hit the white hard, again and again."""
    for i in range(times):
        spot = (side * (0.75 + 0.2 * (i % 3)), 0.1 * (i % 4) - 0.1)
        script.move((spot[0], -0.95), over=0.25).move(spot, over=0.1).poke()
    return script


def prop():
    """Press on the white and do not let go."""
    return ScriptInput().move((0.9, 0.1)).wait(0.7).hold(8.0).wait(3.0)


def lid():
    """Take the upper lid, pull it down, let it snap back."""
    script = ScriptInput().move((0.0, -0.84)).wait(0.7)
    return script.drag((0.0, 0.3), over=1.0).wait(1.0)


def stroke():
    """Slow strokes over the upper lid."""
    script = ScriptInput().move((-0.6, -0.85)).wait(0.2)
    for i in range(12):
        script.move((0.6 if i % 2 == 0 else -0.6, -0.85), over=1.8)
    return script


def dizzy():
    """Shake."""
    return ScriptInput().move((0.0, 0.6)).wait(0.2).shake(2.2, amplitude=0.5).wait(4.0)


def rage():
    """Hit it until it hunts the cursor."""
    return rush(ScriptInput().move((1.6, -0.9)).wait(0.3), 16).move((1.6, 0.8), over=0.4)


STRIPS = {  # name: (input, moments in seconds)
    "follow": (lambda: ScriptInput().move((-1.4, 0.6)).wait(1.0).move((1.4, -0.6), 0.5),
               (1.0, 1.1, 1.3, 1.5, 1.6, 2.0)),
    "slow approach": (lambda: ScriptInput().move((1.6, 0.8)).wait(0.3).move((0.2, 0.1), 3.0),
                      (0.5, 1.5, 2.5, 3.0, 3.5, 4.5)),
    "soft poke": (soft, (1.0, 1.05, 1.1, 1.2, 1.6, 4.0)),
    "hard poke": (hard, (1.0, 1.1, 1.15, 1.25, 1.7, 5.0)),
    "many": (many, (1.0, 2.0, 3.3, 4.6, 7.0, 9.0)),
    "prop": (prop, (1.2, 3.0, 5.0, 8.0, 9.2, 11.5)),
    "lid": (lid, (0.9, 1.2, 1.6, 1.78, 1.88, 2.1)),
    "stroke": (stroke, (0.5, 2.0, 5.0, 9.0, 14.0, 20.0)),
    "dizzy": (dizzy, (0.5, 1.6, 2.6, 3.0, 3.4, 6.0)),
    "rage": (rage, (2.0, 5.0, 7.7, 8.7, 9.3, 14.5)),
    "sleep": (ScriptInput, (5.0, 25.0, 38.0, 44.0, 50.0, 60.0)),
}  # fmt: skip


if __name__ == "__main__":
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "out/vigil-reactions.png")
    size = (400, 225)
    sheet = Image.new("RGB", (size[0] * 6, size[1] * len(STRIPS)))
    for row, (script, moments) in enumerate(STRIPS.values()):
        for column, t in enumerate(moments):
            still = render_still(load_scene_class(SCENE)(), 0.3 + t, source=script())
            sheet.paste(still.resize(size, Image.Resampling.LANCZOS), (400 * column, 225 * row))
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out)
    print(f"saved {out}")
