# Changelog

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
