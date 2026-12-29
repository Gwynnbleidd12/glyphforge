# glyphforge

A real-time engine for **interactive** ASCII / glyph scenes: living things made of characters
that lean, ring, scar and react. Python and NumPy simulate and shade the cells; the GPU turns
them into pixels.

> Early development. v0.9 has a live window, an interaction toolkit, a playground, sound, video export, and Vigil, an eye with moods. LIDLESS, the first game, has eight levels.

## Try it

```
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev,audio]"
glyphforge play scenes/membrane.py
glyphforge play scenes/playground.py
glyphforge play scenes/vigil/scene.py
glyphforge play games/lidless/scene.py
glyphforge play games/unmirrored/scene.py
```

The playground has six rooms, one tool each: press `1` to `6`.
Vigil is an eye with moods. It remembers how you treated it; `--forget` starts over.
In LIDLESS your light shows you the way, and shows you to the Eye. `WASD` and the mouse
move you, `Shift` runs, `F` is the lantern, `E` puts out a lamp, the right
mouse button throws a stone, `Esc` opens the menu. It remembers how far you got.
Vigil also has a voice: `F10` mutes, `--volume 0.3` turns it down, `--no-audio` leaves it out.

Make a video of what you did (needs `ffmpeg` on PATH):

```
glyphforge play scenes/vigil/scene.py --size shorts --layout code --handle @you
glyphforge replay out/vigil-<time>.gfrec
glyphforge export out/vigil-<time>.gfrec
```

`F9` starts and stops the recording. Only the input is stored; `export` plays it again and
draws every frame, so the video never stutters.

Move, click, click *hard*, hold. Press `F1` for the keys and `F2` for timings. Edit a constant at
the top of the scene file and save: the window updates while it runs. `--reduced-flashing` limits flashes and glitches.

```
glyphforge still scenes/membrane.py --t 1.95 --input scenes/membrane_demo.json --out out/still.png
python scripts/bench.py scenes/membrane.py
```

## A scene

```python
from glyphforge import Scene, Shading, fields as F
from glyphforge.react import Spring2

class Dot(Scene):
    def setup(self, ctx):
        self.pos = Spring2(freq=2.0, damping=0.4)

    def update(self, ctx):                      # fixed 60 Hz, changes state
        self.pos.target = ctx.input.cursor or (0.0, 0.0)
        self.pos.step(ctx.dt)

    def render(self, ctx):                      # any frame rate, only reads state
        x, y = self.pos.at(ctx.alpha)
        return Shading(luma=F.bump(F.length(ctx.grid.x - x, ctx.grid.y - y), 0.0, 0.3))
```

The design is in [docs/DESIGN.md](docs/DESIGN.md).

## License

MIT. The bundled JetBrains Mono font is under the SIL Open Font License
([assets/fonts/OFL.txt](assets/fonts/OFL.txt)).
