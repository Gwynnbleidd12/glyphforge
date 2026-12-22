# Changelog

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
