# glyphforge — Design (v2, live-first)

A real-time engine for **interactive** ASCII / glyph scenes: living things made of characters that watch, react, remember and change. Video is a by-product: play a scene live, record the input, re-render it in high quality.

Stack: Python + NumPy (simulation and shading per cell) + moderngl (cells → pixels on the GPU).

---

## 1. Goals and non-goals

**Goals**
- A live window at 60 fps with mouse, keyboard, and later microphone and webcam.
- Interaction with depth: gestures, physical response, moods, consequences that stay on screen, memory.
- Audio that reacts to the same events as the picture.
- Record a live session, replay it exactly, export it as video (Shorts, square, landscape).
- Clean, tested code worth showing on GitHub.

**Non-goals (v1.0)**
- General-purpose game engine (ECS, physics engine, asset pipeline), 3D meshes, networking.
- Browser version. Possible after v1.0 as a separate port.

---

## 2. Core ideas

1. **The cell is the unit, not the pixel.** A frame is a grid of cells: glyph, foreground, background.
2. **Simulate and shade on the CPU per cell; draw on the GPU.** Scene math runs on `(rows, cols)` arrays. The GPU turns cells into pixels and applies post effects. The one exception is a landscape (§10.1): there the GPU also fills the cells.
3. **Update and render are separate.** `update()` changes state at a fixed 60 Hz. `render()` only reads state and draws it. This makes behavior independent of frame rate and makes replay possible.
4. **Scenes only see `ctx`.** They never read the wall clock, the window or a device. Live input, a recording and a scripted demo all look the same to a scene.
5. **One rasterizer.** Live and offline use the same shaders; offline draws into a headless framebuffer. There is no separate CPU rasterizer to keep in sync.

---

## 3. Pipeline

```
Mouse / keys / mic / webcam ─► LiveInput ──┐
Recording (.gfrec) ──────────► ReplayInput ├─► InputState (one per 60 Hz tick)
Scripted demo ───────────────► ScriptInput ┘          │
                                                      ▼
                                         Gestures (poke, hold, drag, shake, idle…)
                                                      │
                                                      ▼
                    Scene.update(ctx)  ── fixed 60 Hz: springs, mood, cell buffers, particles
                                │                     │
                                │                     └─► ctx.emit("flinch", …) ─► Audio / FX
                                ▼
                    Scene.render(ctx) ─► Shading ─► Mapper ─► Frame ─► Cell FX
                                                                        │
                                                                        ▼
                                             GlyphRenderer (GPU) ─► Post FX (GLSL)
                                                      │                      │
                                                Live window          Headless FBO ─► ffmpeg / PNG
```

---

## 4. Data model

```python
@dataclass
class Frame:                         # final cell grid
    glyph: np.ndarray                # (rows, cols) uint16, index into GlyphAtlas; 0 = empty
    fg: np.ndarray                   # (rows, cols, 3) float32 0..1
    bg: np.ndarray                   # (3,) float32 0..1, one color for the whole frame

@dataclass
class Shading:                       # what Scene.render returns
    luma: np.ndarray                 # (rows, cols) float32 0..1, chooses the glyph
    color: np.ndarray | None = None  # (rows, cols, 3); None → palette.ramp(luma)
    glyph_override: np.ndarray | None = None   # (rows, cols) int32, -1 = use mapper; see encode()
    palette: Palette | None = None   # None → the scene's palette

@dataclass(frozen=True)
class InputState:                    # raw input for ONE tick
    cursor: tuple[float, float] | None         # scene coords, None = outside
    buttons: frozenset[str]                    # held
    pressed: tuple[tuple[str, float, float], ...]   # (button, x, y) this tick
    released: tuple[tuple[str, float, float], ...]
    wheel: float
    look: tuple[float, float]                  # motion of a captured mouse, in its own steps
    keys_down: frozenset[str]
    keys_pressed: frozenset[str]
    signals: Mapping[str, float]               # "mic_level", "face_x", … (phase 6)

@dataclass
class UpdateContext:
    t: float; dt: float; tick: int             # simulated time; dt is always 1/60
    input: InputState
    gestures: Gestures
    grid: Grid
    rng: np.random.Generator                   # one simulation generator, seeded at start
    emit: Callable[..., None]                  # ctx.emit("flinch", strength=0.8, pos=(x, y))

@dataclass
class RenderContext:
    t: float; alpha: float                     # alpha = interpolation between two ticks
    grid: Grid
    rng: np.random.Generator                   # visual noise only, seeded from (seed, tick)

@dataclass(frozen=True)
class Grid:
    rows: int; cols: int; aspect: float
    x: np.ndarray; y: np.ndarray               # (rows, cols) float32 cell centers
```

**Characters make the picture; the background is one color in the whole frame.** `Frame.bg` is a single color and always `palette.bg`, margin included. `Shading` has no background field: one value per cell would allow painting, and one value per frame would only repeat `Shading.palette`, which already changes the background when a scene needs that. Engine text panels are a separate overlay `Frame` with one background of their own.

`render()` must not change state. `ctx.rng` in `update` and in `render` are different generators, so the number of drawn frames never affects behavior.

---

## 5. Coordinates

- Origin at the center, `y` down in `[-1, 1]`, `x` in `[-aspect, aspect]`. Circles stay round.
- Cells are about 1:2; coordinates come from pixel centers, so scenes can ignore this.
- Cursor and gesture positions use the same units.
- On window resize the grid is rebuilt and `scene.on_resize(grid)` is called. Cell buffers resample themselves.

---

## 6. Scene API

```python
import numpy as np
from glyphforge import Scene, Shading, palettes, fields as F
from glyphforge.react import Spring, Spring2, CellBuffer

class Membrane(Scene):
    """A skin that leans toward the cursor and scars where it is poked."""
    seed = 7
    palette = palettes.CRIMSON

    def setup(self, ctx):
        self.focus = Spring2(freq=3.0, damping=0.6)       # follows the cursor with weight
        self.shock = Spring(freq=6.0, damping=0.25)       # rings after a poke
        self.scars = CellBuffer(ctx.grid, half_life=20.0) # fades over 20 s

    def update(self, ctx):
        self.focus.target = ctx.input.cursor or (0.0, 0.0)
        for poke in ctx.gestures.pokes:
            self.shock.kick(4.0 * poke.strength)
            self.scars.splat(poke.pos, radius=0.12, amount=1.0)
            ctx.emit("poke", strength=poke.strength, pos=poke.pos)
        self.focus.step(ctx.dt); self.shock.step(ctx.dt); self.scars.step(ctx.dt)

    def render(self, ctx):
        g = ctx.grid
        fx, fy = self.focus.at(ctx.alpha)
        r = F.length(g.x - fx, g.y - fy)
        skin = F.fbm(g.x * 3, g.y * 3 + ctx.t * 0.1, seed=self.seed)
        ring = F.bump(r, 0.35 + 0.1 * self.shock.at(ctx.alpha), 0.05)
        luma = np.clip(0.35 * skin + ring + 0.6 * self.scars.value, 0, 1)
        return Shading(luma=luma)
```

Class attributes: `seed`, `palette`, `ramp`, `gamma`, `hysteresis`, `edges` (outline threshold, off by default), `flashing` (warn at start), `cell`, `font`, `cursor`, `remembers`, `sounds`, `voices`. The engine creates `self.fx` before `setup`. A scene may hold other scenes and forward `update` and `render` to them.

Optional hooks: `on_resize(grid)`, `on_event(name, data)`, `save_state() -> dict`, `load_state(dict)`, `debug() -> dict` (shown in the overlay).

---

## 7. Interaction toolkit

This is what separates "an animation that follows the mouse" from something that feels alive.

### 7.1 Gestures (`input/gestures.py`)
Derived from `InputState`, deterministic, computed per tick:

| Gesture | Meaning |
|---|---|
| `velocity`, `speed` | smoothed cursor motion |
| `pokes` | presses, reported in the tick the button goes down: `pos`, `strength` (from recent peak approach speed), `button` |
| `hold` | `pos`, `duration` while pressed in place, from 0.2 s after the press |
| `drag` | `start`, `pos`, `delta` (this tick), `just_started`, `just_ended`; replaces `hold` once the cursor moves |
| `shake` | 0..1, fast direction reversals |
| `stillness` | seconds the cursor has not moved |
| `idle` | seconds without any input |
| `near(pos, radius)` | 0..1 proximity |

### 7.2 Response (`react/`)
- `Spring`, `Spring2`: damped springs with `target`, `kick()`, `step(dt)`, `at(alpha)`. Default tool for all movement; it gives weight, overshoot and settling.
- `Envelope`: attack/decay value for flashes and flinches.
- `Cooldown`, `After`: tick-based timers.
- `Drive`: a slow 0..1 quantity such as `pain`, `trust`, `fatigue`, with rise and decay rates and a rest value.
- `StateMachine`: named states with `enter/update/exit`, minimum durations and guarded transitions.
- `CellBuffer`: persistent per-cell field: `splat`, `line`, `diffuse`, `advect`, decay. Used for scars, trails, heat, blood.
- `Ripples`: 2D wave equation on the grid, disturbed by input.
- `Particles`: structure-of-arrays, vectorized, drawn as glyphs.

### 7.3 Design rules for a good interactive scene
1. **Immediate**: every input gets a visible response on the next tick.
2. **Graded**: soft and hard input produce different responses, not one canned animation.
3. **Consequential**: some actions leave a mark that lasts.
4. **Discoverable**: at least three reactions the user finds without being told.
5. **Alive at rest**: with no input, it still breathes, looks around, gets bored.
6. **Not repetitive**: the tenth poke is not the same as the first.
7. **Drawn with characters**: characters make the picture; the background is one color in the whole frame. A reaction shows in which characters appear, how full they are and what color they have, never in a painted cell.

### 7.4 First-person worlds (`world/`)
For games seen from inside. The module says what is where; how it looks is up to the game.
- `Map`: square tiles read from text, with marked places. A bad map is refused with the line and column. Text files are read while the scene file loads, never during play.
- `look(map, camera, grid)`: one ray per column of cells, all at once, gives a `View`: wall distance, position on the wall, floor position and depth for every cell. `billboard` places a flat thing in it and cuts away what walls hide.
- `slide` moves a round body along walls, `sees` and `clear` test straight lines, `lit` finds the cells a small lamp reaches, `path` and `steps_to` search the tiles (BFS, remembered per goal).
- `bodies/` holds creatures that more than one scene draws. `EyeBody` is the eye of Vigil; it works on any window of cells.

---

## 8. Glyphs and color

**Characters make the picture; the background is one color in the whole frame.**
- One brightness drives both the character and its color. Dark areas get sparse, dimmer characters; the color keeps at least about 30 % so it never disappears. An empty cell is real darkness.
- Shapes come from characters that thin out (`& # * + = :`), not from outlines.

- `GlyphAtlas`: monospace TTF + charset → coverage texture + measured `density` per glyph. Default charset: printable ASCII, Turkish letters, `░▒▓█`. Index 0 is always the empty glyph.
- `Ramp`: glyphs ordered empty → full, hand-written or auto-sorted by measured density. Presets: `classic`, `symbols` (no letters), `dense`, `blocks`, `binary`. `classic` and `blocks` are tested against the measured density. `symbols` (`` `-:=+*#%&@``) is ordered by eye and stays in that order.
- `LumaMapper(ramp, gamma, hysteresis)`: hysteresis keeps the previous glyph when luma barely moved, which stops shimmering.
- `EdgeMapper`: Sobel on luma; strong edges use `| / - \`. Wraps the `LumaMapper` when `scene.edges` is set.
- `Palette`: named colors + 256-entry LUT `ramp(luma)`. Presets: `CRIMSON` (near-black, bone, burgundy), `MONO`, `PHOSPHOR`, `AMBER`, `ICE`.

---

## 9. Effects

- **Cell FX** (NumPy, on `Frame`): `RowGlitch`, `Scramble`, `Drip`, `Flicker`, `Fade`.
- **Post FX** (GLSL): `ChromaShift`, `Bloom` (quarter size), `Vignette`, `Scanlines`, `Grain`. The last three share one pass.
- All ten live in `scene.fx`, start at `amount = 0` (which costs nothing) and run in a fixed order. Set amounts in `update`, never in `render`.
- `Bloom` is a thin halo that spills over the edge of bright characters. Keep it weak enough that the space between characters stays clearly dark. `Frame.bg` itself never changes. `Vignette`, `Scanlines` and `Grain` treat the whole picture evenly.
- Engine text (overlay, errors) is drawn after the post FX.
- Parameters are plain attributes that scenes set from their state, e.g. `self.fx.chroma.amount = self.shock.value`.
- **Flash safety**: `--reduced-flashing` limits full-screen brightness jumps to under 3 per second and caps glitch strength. The average luminance of the cells may rise by at most 0.25 per second, so a flash (a change of 0.1 and back) is possible at most 2.5 times per second. It does not detect small areas that flash on their own, and it measures before the post FX, which are capped instead. Scenes with strong flashing show a short warning at start.

---

## 10. GPU rendering

- moderngl, OpenGL 3.3 core. Atlas in an R8 texture; `glyph` as R16UI and `fg` as an RGB8 texture of size `(cols, rows)`, updated every frame; `bg` is one uniform.
- One full-screen triangle; the fragment shader finds its cell, samples coverage, blends `bg → fg`.
- Post FX as a chain of passes with ping-pong framebuffers.
- Rendering target is an FBO in both modes. Live blits it to the window; offline reads it back.
- Cell size is a whole number of pixels and the atlas is rendered at exactly that size, so glyphs stay sharp. The default cell is 8×16 times the monitor's DPI scale. A scene can set its own with `cell` in exact pixels, and `--cell` overrides both.
- `Scene.font = Font(bold, wide)`: `wide` fills the cell's width even if tall brackets lose a pixel. `bold` uses `JetBrainsMono-Bold.ttf` from `assets/fonts` and thickens the regular font if that file is missing.

### 10.1 Landscapes (`landscape/`, `gpu/landscape/`)

A place in three dimensions with tens of thousands of strokes of grass is too much for the CPU. A scene may therefore return a `Landscape` from `render` instead of a `Shading`: a camera, the time, a few numbers for the shaders, and a `Land` that never changes (ground, letters, GLSL of the shapes and colors). `update` stays on the CPU at 60 Hz as always.

**Nothing comes back from the GPU.** The ground is computed once with NumPy and used by both sides, and a game writes its solid things down once and makes the GLSL and the collisions from the same list. So the state, recordings and replays do not depend on the graphics card.

Passes, in this order:

1. `cells`: one ray per cell finds the surface; gives material, brightness, color and depth. On water a second ray goes into the mirrored world.
2. `figure`: the same for the main figure, with smaller cells and only inside a ball around it. Only this pass knows the figure, so **a mirror cannot show it**; that is a property of the design and not a special case.
3. `letters`: material and brightness choose a letter (§8); depth is written.
4. `grass`, `grass mirror`, `sprites`: strokes and single letters off the grid, sorted by depth.
5. `resolve`, `post`: mix the samples, a thin halo (25 samples), darker corners, and the `Sign` letters on the screen.

Letters stay on their surface: which of the eight letters of a row a cell gets depends on the place in the world, and the grid itself travels with the surface `LETTER_DEPTH` meters away (`Camera.drift`). `Quality` sets cell sizes, number of strokes, mirror and samples; it never reaches `update`. The scene's ramp and cell effects do not apply to a landscape, its pixel effects do. Set `Scene.land` so that the shaders are compiled before playing; a mistake in them keeps the old scene running, like any other reload error.

---

## 11. Live runtime

- Window via `moderngl-window`. Accumulator loop: run as many 1/60 s ticks as real time requires (at most 5, then drop time), then render once with `alpha`. A window on the Windows desktop waits with `DwmFlush` (`runtime/pacing.py`); fullscreen and other systems use the driver's vsync, set on the GL context directly. Reason: measured on the main machine, the driver's vsync often, but not always, fell to about 22 fps while another window had the focus. In the same runs `DwmFlush` stayed at 60. What triggers the driver is not known.
- **Input is never lost**: presses between ticks are queued and delivered to the next tick exactly once.
- **Hot reload**: saving the scene file rebuilds the scene. A scene split into several files (relative imports, a folder with `__init__.py`) reloads when any of them, or a `.txt` file such as a map, is saved. The new version first runs one tick and one frame as a throwaway trial. On error the old scene keeps running and the traceback is shown in an overlay and the terminal. `save_state/load_state` carries state over when both exist.
- **Memory**: a scene with `remembers = True` keeps `save_state()` between sessions and over `F5`. It must be plain JSON. The engine writes one small file per scene to the user's data folder (`%LOCALAPPDATA%/glyphforge/memory`, or `GLYPHFORGE_DATA`), every 10 s in a background thread and when the window closes. A damaged file is renamed to `.bad`. `play --forget` deletes the memory. Stills never read it.
- **Keys** (engine keys are F-keys, so scenes own the rest): `F1` help, `F2` debug overlay (fps, stage timings, gestures, `scene.debug()`), `F3` pause, `F4` single step, `F5` restart, `F9` start/stop recording, `F10` mute, `F11` fullscreen, `F12` screenshot. `Esc` closes, except while a game holds the mouse.
- Scenes may hide the system cursor over the window and draw their own (`cursor = "scene"`), also for a while: the engine follows the attribute every frame.
- **Captured mouse**: a scene with `cursor = "captured"` starts paused. A click gives it the mouse and runs it; that click is not input. Motion then arrives in `InputState.look`, in steps of the mouse and not in pixels, so window size and DPI do not matter. It adds up between ticks and is delivered once. `Esc`, `F3`, an error or losing the focus give the mouse back and pause; a second `Esc` closes. Without a menu of their own, scenes cannot capture it. `look` is part of recordings, and replays never capture.
- **A scene with its own menu** (`has_menu = True`) does not start paused and needs no click: it holds the mouse exactly while its `cursor` is "captured". `Esc` reaches it as the key `escape`; losing the focus while it holds the mouse sends the same key, and the mouse is free at once. If a remembered state would start with the mouse held, it gets `escape` first. The scene sets `done = True` to close the window. Because all of this is input, menus are part of recordings. `F3` still freezes everything.

---

## 12. Record, replay, export

- A recording stores **input, not pixels**: JSON Lines (`.gfrec`) with a header (engine version, scene path, hash of the scene's code and `.txt` files, seed, window size, grid, initial saved state) and one compact entry per tick that changed.
- Replay feeds the same ticks to the same scene, so state evolves identically.
- Export re-simulates at 60 Hz and draws at 30 or 60 fps at any pixel size **with the same aspect ratio**. For Shorts, record in a 9:16 window (`--size shorts`).
- The grid of the recording is kept on export; a larger output means larger, sharper cells.
- If the scene file changed since recording, replay warns: results may differ.
- `F9` starts the scene over from its own saved state, because a file can only hold what `save_state` returns; the window says so. It writes in a thread. Reloading, `F5`, closing or a new window size ends the recording.
- Entries store changes only; a last line holds the length. A file without it was cut off and is used as far as it goes, with a warning. Another format version or a damaged line is an error with a clear message.
- The cells are drawn at a whole multiple of the recorded size; ffmpeg makes them smaller if the wanted size lies in between. H.264, yuv420p, crf 18 (`--quality high`: crf 12), sound from `director.record`.
- Replays and videos show a drawn pointer with a ring after a press, unless the scene draws its own cursor (`cursor = "scene"`).
- `mic` and `webcam` are recorded only as derived numbers (level, face position). Audio and images are never stored.

---

## 13. Audio

- `scene.sounds` maps event names to sounds: `{"poke": sounds.flesh(), "beat": sounds.heart()}`. `strength` in the event data changes volume and pitch, `pos` the side it comes from. Every sound has four variants and a small random detune.
- `scene.voices` holds continuous sounds (`Loop`); `scene.voice_levels()` returns a `Level(gain, pitch, pan)` for each and only reads state. `Cut` instead of a sound silences everything that plays.
- `audio/synth.py` renders every sound once, before playing. `Mixer.render` runs in the `sounddevice` callback: no locks (a queue in, single values replaced), reused buffers, at most 24 one-shots. A limiter with a soft last stage keeps every sample below -1 dB.
- On Windows the WASAPI device is used; the default API adds about 90 ms. Target latency under 50 ms.
- Offline, `audio/director.py: record` runs the same mixer tick by tick, sample-accurate and repeatable (`glyphforge wav`). Without an audio device or without `sounddevice` the engine runs silently.

---

## 14. Layout and code panel

- `Layout` splits the grid into viewports; each has its own `Grid`, and the cursor is converted to local coordinates.
- `Hud` and `CodePanel` are drawn as cells. The code panel shows the scene's own source and highlights the block that is running: events are linked to `# @mark name` comments, so when `flinch` fires, the flinch code lights up.
- A mark covers the whole `def` or `if` under it, or the lines up to the next gap. `# @mark beat quiet` is for things that happen all the time: they only light up while nothing else does. A block stays lit for at least 1.3 s; of the events in between, the newest is shown next.
- The panel steps with the simulation, so a video shows the same code at the same moment. It has larger characters than the scene (60 in a line) and is drawn after the pixel effects, on the scene's background color.
- `--layout code` puts the code under the scene in tall pictures and beside it in wide ones. Over the code the scene has no cursor.

---

## 15. Performance budget (60 fps = 16.7 ms)

| Stage | Budget |
|---|---|
| `update` | 3 ms |
| `render` | 6 ms |
| Mapper + cell FX | 2 ms |
| Upload + GPU + swap | 3 ms |
| Reserve | 2.7 ms |

Reference: an eye-like test field (7 noise octaves, 8 distance fields, trig, LUT) took a median of 3.7 ms at 200×56 cells on a 2-core cloud machine. 

Measured in v0.1 on the target laptop (Radeon iGPU, 1600×900, `scripts/bench.py scenes/membrane.py`, 600 frames, median / p95 ms, GPU stage waits for completion):

| Grid | update | render | mapper | GPU | total |
|---|---|---|---|---|---|
| 200×56 (8×16) | 0.06 / 0.10 | 2.35 / 2.91 | 0.14 / 0.18 | 1.44 / 1.56 | 3.99 / 4.67 |
| 160×45 (10×20) | 0.05 / 0.08 | 1.75 / 2.45 | 0.12 / 0.19 | 1.20 / 1.53 | 3.05 / 3.99 |

Measured in v0.2, `scenes/playground.py` at 200×56 cells, 1600×900, live window with vsync and synthetic input, about 240 frames per room, median / p95 ms:

| Room | update | render | mapper + cell FX |
|---|---|---|---|
| 1 Water | 0.52 / 0.96 | 1.59 / 2.16 | 0.39 / 0.53 |
| 2 Swarm (1800 particles) | 1.43 / 1.84 | 0.27 / 0.43 | 0.41 / 0.74 |
| 3 Rope | 0.60 / 0.88 | 0.28 / 0.37 | 0.46 / 0.59 |
| 4 Scratch | 0.37 / 0.74 | 3.36 / 3.93 | 0.21 / 0.28 |
| 5 Heat | 1.52 / 1.94 | 1.36 / 1.91 | 0.37 / 0.42 |
| 6 Letters | 0.13 / 0.26 | 0.37 / 0.61 | 0.50 / 0.69 |

GPU with all five post FX: 2.24 / 2.60 ms when frames run back to back. With idle gaps between frames the integrated GPU lowers its clock and the same work was measured at up to 7.03 / 12.51 ms, so judge it by dropped frames in the live window, not by this number alone.

Measured in v0.8 in the same way with a careless player, render median / p95: level I 3.20 / 5.43, level II 3.46 / 5.63, a moving door 4.71 / 6.15, caught 3.62 / 5.71, all at 60 fps.

Measured in v0.7, the first level of LIDLESS in the same way: update 0.32 / 0.50, render 4.07 / 6.08, mapper 0.24 / 0.36, upload + GPU 0.41 / 0.72, at 60 fps. While a door moves (under half a second) render is 5.07 / 7.23. A close Eye and a hunt did not happen in that run.

Measured in v0.6, `games/lidless/scene.py` at 160×52 cells, 1600×900, live window with vsync, sound and recording on, 15 s played by `scripts/lidless_walk.py`, median / p95 ms:

| Moment | update | render | mapper + cell FX |
|---|---|---|---|
| Eye far away | 0.17 / 0.33 | 2.55 / 4.33 | 0.16 / 0.20 |
| Eye close, hunting | 0.14 / 0.23 | 5.29 / 6.27 | 0.15 / 0.28 |
| Caught, Eye over the whole screen | 0.07 / 0.12 | 3.50 / 7.25 | 0.16 / 0.23 |

Measured for the landscape of UNMIRRORED (`scripts/shore_walk.py`, live window with vsync, walking and turning, 11 s; GPU timer queries, median / p95 ms). `update` 0.63 / 1.02, `render` 0.17 / 0.33.

| 1600×900 | cells | figure | letters | grass | mirror | resolve | post | GPU total |
|---|---|---|---|---|---|---|---|---|
| high | 1.15 / 2.19 | 0.31 / 0.56 | 0.69 / 0.98 | 2.68 / 3.55 | 0.48 / 0.70 | 1.44 / 1.84 | 1.42 / 2.41 | 8.41 / 10.95 |
| medium | 2.55 / 3.28 | 0.65 / 0.76 | 0.81 / 1.04 | 1.97 / 2.63 | 0.60 / 0.67 | 1.54 / 1.80 | 3.64 / 4.34 | 11.91 / 13.06 |
| low | 0.67 / 0.87 | 0.20 / 0.23 | 0.67 / 0.84 | 1.01 / 1.34 | - | 1.36 / 1.57 | 1.40 / 1.51 | 5.41 / 5.95 |

All three hold 60 fps. The GPU lowers its clock when it has little to do, which is why medium looks slower than high here. In fullscreen at 1920×1200 (8 s): high 14.12 / 15.27 at 59.1 fps, medium 11.61 / 14.23 at 59.8, low 9.28 / 10.05 at 60.0. Four samples instead of two cost high 17.5 ms there, for a difference of 0.55 of 255.

If a scene is too slow, in this order: precompute in `setup`, float32 everywhere, reuse buffers, compute noise at half resolution, fewer cells. Numba only if all of that fails.

---

## 16. Testing

- **Unit, no GPU**: ramp ends, density order, coordinates, springs, gestures from scripted input, state machine, buffers, timers, input queue.
- **Frame-rate independence**: the same input at simulated 30, 60 and 144 fps gives identical state after N ticks.
- **Replay**: record → replay gives an identical final state and identical `Frame` arrays.
- **Landscape**: a replay is compared by state, not by `Frame` (there is none); the state is the same at every quality; the water never shows the figure from 48 angles, and the same check does find it in a land that was made wrong on purpose.
- **GPU**: a small frame compared with tolerance to a picture assembled from the atlas on the CPU (test code only); skipped if no context is available.
- Pixel output may differ slightly between GPUs. `Frame` arrays must be identical on the same machine and package versions.

---

## 17. Repository

```
glyphforge/
├── pyproject.toml  README.md  CLAUDE.md  LICENSE
├── docs/            DESIGN.md, CHANGELOG.md, SCENES.md (phase 8)
├── assets/fonts/    JetBrainsMono-Regular.ttf, OFL.txt
├── src/glyphforge/
│   ├── core/        frame.py, grid.py, context.py, config.py, profiling.py
│   ├── glyphs/      atlas.py, ramp.py, mappers.py
│   ├── color/       palette.py, presets.py
│   ├── fields/      math.py, shapes.py, noise.py
│   ├── scene/       scene.py, loader.py
│   ├── input/       state.py, live.py, gestures.py, script.py, replay.py, sensors.py
│   ├── bodies/      eye.py (shared by Vigil and LIDLESS)
│   ├── react/       springs.py, timers.py, drives.py, states.py, buffers.py, ripples.py, particles.py
│   ├── fx/          base.py, cell.py, post.py (settings), safety.py
│   ├── landscape/   camera.py, ground.py, land.py, trail.py (all on the CPU)
│   ├── gpu/         renderer.py, postchain.py, landscape/ (passes), shaders/
│   ├── runtime/     simulation.py, compose.py, live.py, offline.py, reload.py, overlay.py, pointer.py
│   ├── sources/     image, video, webcam → Shading (Senses, last)
│   ├── world/       map.py, view.py, move.py, sight.py, paths.py
│   ├── record/      recording.py, video.py
│   ├── audio/       synth.py, sounds.py, mixer.py, output.py, director.py
│   ├── ui/          layout.py, text.py, hud.py, code_panel.py, panels.py
│   └── cli.py
├── scenes/          membrane.py, playground.py, vigil/ (body.py, gaze.py, reflexes.py, hand.py, mind.py, looks.py, scene.py), …
├── games/           lidless/ (scene.py, player.py, eye.py, level.py, look.py, doors.py, sounds.py, menu.py, tuning.py, level1.txt to level3.txt; design: docs/games/LIDLESS.md)
│                    unmirrored/ (scene.py, knight.py, follow.py, shore.py, tuning.py, *.glsl; design: docs/games/UNMIRRORED.md)
├── scripts/         shore_walk.py, bench.py, room_demos.py, vigil_poses.py, vigil_reactions.py, lidless_walk.py
├── tests/
└── out/             (gitignored)
```

---

## 18. CLI

```
glyphforge play    scenes/vigil/scene.py [--size 1600x900|shorts|square|landscape] [--cell 8x16] [--seed N] [--no-vsync] [--seconds N] [--reduced-flashing] [--forget] [--no-audio] [--volume 0.7] [--layout scene|code] [--handle @you]
glyphforge play    games/lidless/scene.py
glyphforge play    games/unmirrored/scene.py
glyphforge wav     scenes/vigil/scene.py --t 10 [--input script.json|script.py] --out out/sound.wav
glyphforge still   scenes/vigil/scene.py --t 3.0 [--input script.json|script.py] --out out/still.png
glyphforge replay  out/session.gfrec [--no-audio] [--volume 0.7] [--seconds N]
glyphforge export  out/session.gfrec [--fps 30|60] [--scale 2 | --size 1080x1920] [--quality normal|high] [--out out/session.mp4]
```

`play --size shorts` draws into a 1080×1920 framebuffer (135×120 cells at 8×16) and shows it scaled down in a 9:16 window that fits the screen, so the recording keeps full detail. `square` and `landscape` work the same way. `export --size` accepts any size with the recording's aspect ratio.

---

## 19. Roadmap

| Version | Phase | You can… |
|---|---|---|
| v0.1 | Live core | open a window and push a glyph membrane around with the mouse |
| v0.2 | Interaction toolkit | poke, drag, shake, scar, ripple in a playground |
| v0.3 | Vigil | play with a creature that has moods and memory |
| v0.4 | Audio | hear it react |
| v0.5 | Record + export | turn a play session into a Short with a live code panel |
| v0.6 | LIDLESS prototype | walk through one dark map and find out whether turning the lantern off is tense |
| v0.7 | LIDLESS slice | play one finished level with its own sounds |
| v0.8 | LIDLESS content | play three levels with a title and a pause screen |
| v0.9 | LIDLESS levels | play all eight levels, up to the ending |
| v1.0 | Release | share engine and game: README, CI, Windows build, itch.io page |
| v1.1 | Senses | use images, microphone and webcam as input |

LIDLESS comes before the senses because a real game shows what the engine still lacks. Its milestones are in `docs/games/LIDLESS.md`; each one starts only if the one before was fun.

UNMIRRORED is the second game; its milestones are in `docs/games/UNMIRRORED.md`. The first one, a shore to walk on, brought landscapes (§10.1) into the engine.

**Games use glyphforge; glyphforge never imports a game.** What a game needs and another game could use goes into the engine, everything else stays in `games/`. `tests/test_architecture.py` checks this.

---

## 20. Dependencies

Core: `numpy`, `pillow`, `moderngl`, `moderngl-window`, `watchdog`.
Extras: `audio` = `sounddevice`; `code` = `pygments`; `senses` = `opencv-python`, `sounddevice`; `dev` = `pytest`, `ruff`.
External: `ffmpeg` on PATH (export only). Python ≥ 3.11.
