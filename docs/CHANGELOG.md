# Changelog

## Unreleased - UNMIRRORED, the shore

### Added
- Landscapes: `Scene.render` may return a `glyphforge.landscape.Landscape`, a place in three
  dimensions whose cells, grass and mirror are made on the GPU. Game logic stays on the CPU.
- `games/unmirrored/`: walk along a lake with W A S D, turn the camera with the mouse. The cape
  moves with the wind and with the walk, grass bends and rises again, steps in water make rings.
  The water shows everything except the knight. A small red letter shows the way to the castle
  while it is out of sight. `1` `2` `3` choose the quality, `R` goes back to the start.
- F2 shows how long the GPU works on every pass of a landscape.
- `scripts/shore_walk.py` plays the shore by itself and prints the timings.

### Changed
- `.glsl` files next to a scene are reloaded and are part of the check for old recordings.

## 0.9.0 - LIDLESS levels IV to VIII (2026-12-24)

### Added
- Level IV, the lamps. Lamps on the walls (`L` in a map) show the player to the Eye even with the
  lantern off; `E` puts one out for good, with a faint sound.
- Level V, the stones. Walking over a stone (`O`) picks it up, up to three; the right mouse
  button throws one. The Eye goes to where it lands; it can put out a distant lamp.
- Level VI, the Still One (`W`): an enemy that is drawn as a wall and moves only while no light
  is on it. Doors keep it out. The Eye sleeps until the seal is taken.
- Level VII, both of them. Light calls the Eye and darkness lets the Still One come.
- Level VIII, the last one. The lantern breaks and only the Eye gives light, which also shows you
  to it. Being caught leads back to the last seal; after the third the Eye hunts to the gate.
- An ending: darkness, silence, one blink, and the title.
- Maps can start with lines like `eye: no` or `eye: later`, `seal: no`, `lantern: no`,
  `saves: yes` and `chase: yes`.
- `games/lidless/try_level.py` opens one level directly, `still_room.py` a room with nothing but
  the Still One. Neither touches the saved game.

### Changed
- The time of all levels is no longer shown at the end: the last level ends in full darkness.

## 0.8.0 - LIDLESS content (2026-12-24)

### Added
- Three levels: I is about light, II about noise, III is the level of 0.7. After each one the
  next begins; the time of all three is shown at the end.
- Title, pause and settings, for keys and mouse: mouse speed, field of view, walking sway,
  reduced flashing, Turkish or English. Settings and the level that was reached are kept.
- Scenes can have their own menu: `has_menu`, `done`, and `Esc` as a key (DESIGN 11).

### Changed
- In LIDLESS, `Esc` and losing the focus open the pause menu.

## 0.7.0 - LIDLESS slice (2026-12-24)

### Added
- The first finished level of LIDLESS, `level1.txt`: three seals, ten doors, several ways to
  every place. A row of small eyes counts the seals; the gate lights up one part per seal.
- Doors rise for you and for the Eye and shut again. Shut doors stop light, sight and bodies.
- Its own sounds: steps, doors (heard from their side), seals, the hum of the Eye, and a
  thin tremble while it watches you.
- `glyphforge.audio.sounds.variants` makes several takes of a sound from seeds.

### Changed
- LIDLESS no longer uses the drone for the Eye; it stays quietly as the sound of the place.
- The prototype map is now a map for tests.

## 0.6.0 - LIDLESS prototype (2026-12-24)

### Added
- `games/lidless`: one map, one seal, one exit, and an Eye that sees your lantern.
- `glyphforge.world`: maps from text, a raycaster at cell resolution with depth, billboards,
  collision, line of sight, small lamps with shadows, shortest paths.
- Games can take the mouse (`cursor = "captured"`); its motion is in `InputState.look` and in
  recordings. `Esc` gives it back and pauses.
- Continuous sounds have a side: `Level(gain, pitch, pan)`.
- Scripts can hold keys and turn a captured mouse.

### Changed
- The eye moved from `scenes/vigil` to `glyphforge.bodies`. Vigil looks exactly as before.
- Saving a `.txt` file next to a scene reloads it and counts for the hash in recordings.

## 0.5.0 - Record + export (2026-12-24)

### Added
- `F9` records a session as input (`.gfrec`); `glyphforge replay` plays it again exactly.
- `glyphforge export` turns it into an MP4 with sound, at 30 or 60 fps and any size of the
  same shape, with a drawn pointer.
- `play --layout code --handle @you`: the source of the scene, with the running part lit.
  Scenes name parts with `# @mark event`.
- Vigil has marks.

### Changed
- `--size shorts`, `square` and `landscape` always draw the full number of pixels and show
  them smaller in the window.
- `Simulation.listener` became `follow` and `ignore`, so several parts can listen.

## 0.4.0 - Audio (2026-12-24)

### Added
- Sound from the same events as the picture: `Scene.sounds`, `Scene.voices`, `voice_levels()`.
- `glyphforge.audio`: synthesis in NumPy, ready-made sounds, a live mixer with a limiter.
- `glyphforge wav`: the sound of a scripted run as a file, always the same for the same input.
- `F10` mutes; `play --no-audio` and `--volume`.
- Vigil has a drone, a breath, a heart that follows its mood, wet blinks, and is silent after
  it swallowed the cursor.

## 0.3.0 - Vigil (2026-12-24)

### Added
- `scenes/vigil/`: an eye that breathes, beats and blinks. It follows the cursor in small
  jumps, opens up to a slow hand, squints at a fast one, flinches when poked, and keeps a
  sore spot with veins where it was hit. It has eight moods driven by
  pain, anger, trust, fatigue and curiosity. You can prop it open, pull its lid, stroke it,
  shake it, outstare it, let it fall asleep, or make it angry enough to swallow the cursor.
  It remembers
  you between sessions: its opinion of you, how often you poked it, and the scars.
- `scripts/vigil_reactions.py`: film strips of these reactions with scripted input.
- A scene can be split into several files with relative imports. Hot reload reads all of them
  again and watches the whole folder when it has an `__init__.py`.
- `scripts/vigil_poses.py`: a contact sheet of the body in fixed poses.
- `Scene.remembers`: `save_state()` survives F5 and closing the window; `play --forget` deletes it.
- Ramp preset `symbols`, without letters, in a hand-made order.
- Scenes can choose their cell size and font: `cell`, `font = Font(bold=True, wide=True)`.

### Changed
- A scene can switch `cursor` between `"system"` and `"scene"` while it runs.
- Characters make the picture: the background is one color in the whole frame. `Shading.bg` is
  gone, `Frame.bg` is `(3,)`, and `GlyphRenderer.draw` no longer takes a margin color.
- Pillow 11.2 or newer is needed, for fractional stroke widths.
- Error panels use the same dark background as other engine text, with red letters.

### Fixed
- The live window often dropped to about 22 fps while another window had the focus.
- The `classic` ramp had `:` before the thinner `-`.

## 0.2.0 - Interaction toolkit (2026-12-22)

### Added
- Gestures: `hold`, `drag`, `shake`, `stillness`, `idle`, `near()`; all thresholds in `GestureConfig`.
- `Envelope`, `Cooldown`, `After`, `Drive`, `StateMachine`, `Ripples`, `Particles`;
  `CellBuffer.line`, `diffuse` and `advect`.
- Signed distances (`circle`, `ellipse`, `box`, `segment`, `smooth_union`), `polar`,
  `angle_between`, `gradient_noise`.
- `EdgeMapper`, enabled per scene with `edges = 0.2`.
- Cell effects and a GLSL post chain, set through `scene.fx`; `--reduced-flashing`.
- `ScriptInput` can be written in code; `still --input` also takes a `.py` file.
- `scenes/playground.py` with six rooms; `scripts/room_demos.py` for stills and timings.

### Changed
- Engine text is drawn after the pixel effects, so it stays readable.
- Scenes can contain other scenes; their grid fields are resampled too.
- `Shading.palette` overrides the scene's palette for one frame.

### Fixed
- `bump`, `smoothstep` and `length` return plain floats for plain numbers instead of float64
  scalars that turned whole float32 arrays into float64.

## 0.1.0 - Live core (2026-12-22)

### Added
- Live window with mouse and keyboard input, resize, DPI-aware cells, F-keys and debug overlay.
- Fixed 60 Hz simulation, independent of frame rate; input between ticks is delivered once.
- Hot reload with a trial run, so a broken scene file never replaces the running scene.
- `GlyphAtlas`, `Ramp`, `LumaMapper` with hysteresis, `Palette` and five presets.
- `length`, `smoothstep`, `mix`, `bump`, seeded `fbm`; `Spring`, `Spring2`, `CellBuffer`.
- `velocity`, `speed` and `pokes` gestures.
- `glyphforge play` and `glyphforge still` with JSON input scripts; `scripts/bench.py`.
- `scenes/membrane.py`.

### Design changes
- A poke is reported when the button goes down, not after a short press (DESIGN 7.1).
- Without `--cell`, the 8x16 cell is multiplied by the monitor's DPI scale (DESIGN 10).
