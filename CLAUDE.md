# CLAUDE.md — glyphforge

glyphforge is a **real-time, interactive** ASCII / glyph engine. Live interaction is the product; video is exported from recorded sessions.
The full design is in `docs/DESIGN.md`. Read it before any non-trivial change and follow it. If you think it is wrong, say so and propose the change before implementing it.

## Golden rules
1. **`update` changes state, `render` only reads it.** `update` runs at a fixed 60 Hz. Never change state in `render`; never put behavior in frame-rate-dependent code.
2. **Scenes only use `ctx`.** No wall clock, window, device or file access from a scene. Persistence goes through `save_state` / `load_state`.
3. **Replayable.** Randomness only through `ctx.rng` or seeded functions. Same recording → same state.
4. **Interactive first.** Never block the main loop: no slow I/O, network or model loading during play. Input must never be lost between ticks.
5. **Vectorized.** Per-cell math is float32 NumPy on `(rows, cols)`. No Python loops over cells or particles in `update`, `render`, mappers or FX. Stay inside the budget in DESIGN §15.
6. **One rasterizer.** Live and offline share the same shaders. Do not add a CPU rasterizer.
7. **Small public API**, re-exported from `glyphforge/__init__.py`. No new dependency without a reason in the summary.
8. **Windows 11 is the main machine** (Ryzen 7 7730U, integrated Radeon GPU). Use `pathlib`; call ffmpeg with argument lists.
9. **Characters make the picture; the background is one color in the whole frame.** One brightness drives both the character and its color; color dims in the dark but never disappears. Never fill cells; bloom is only a thin halo around characters (DESIGN §4, §7, §8, §9).
10. **Oyunlar glyphforge'u kullanır; glyphforge hiçbir oyunu import etmez.** (Games use glyphforge; glyphforge never imports a game.) Tested in `tests/test_architecture.py`.

## Style
- Python ≥ 3.11, type hints, dataclasses for data, small focused modules, `ruff` clean.
- English for files, names, comments, docs and commits.
- Docstrings on public API. Document array shape and dtype, e.g. `(rows, cols, 3) float32`.

## Commands
```
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev,audio]"
pytest -q
ruff check .
glyphforge play scenes/membrane.py
```

## Workflow for every task
1. Read `docs/DESIGN.md` and the relevant modules. Give a short plan before coding.
2. Work in small steps. Run `pytest -q` and `ruff check .` before finishing.
3. For visual changes, render stills with scripted input and look at them. You cannot judge how interaction *feels*: say so, and tell the owner exactly what to try.
4. Put feel parameters (spring frequency, damping, thresholds, decay rates) as named constants at the top of the scene, so the owner can tune them with hot reload.
5. Update `docs/CHANGELOG.md`. If the design changed, update `docs/DESIGN.md` in the same commit.
6. Use Conventional Commits. Report measured numbers only; never estimate a frame rate. If something could not be tested, say so.
7. Tag the version only after the owner has played it and approved.
8. **Finish with a summary in Turkish**: what each module does in plain words; decisions you made yourself and why; what to try by hand; what is unfinished or risky. The owner does not merge code they cannot explain.
