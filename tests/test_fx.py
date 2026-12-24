import numpy as np
import pytest

from glyphforge.core.config import DT
from glyphforge.core.frame import Frame
from glyphforge.fx import CellClock, Fx
from glyphforge.fx.safety import MAX_RISE, FlashGuard, mean_luminance
from glyphforge.glyphs import GlyphAtlas

NAMES = ["drip", "glitch", "scramble", "flicker", "fade"]


@pytest.fixture
def frame():
    rng = np.random.default_rng(0)
    return Frame(
        rng.integers(0, 90, (30, 80)).astype(np.uint16),
        rng.random((30, 80, 3), dtype=np.float32),
        rng.random(3, dtype=np.float32),
    )


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("amount", [0.05, 0.5, 1.0])
def test_cell_fx_keep_shape_dtype_and_input(frame, name, amount):
    before = frame.glyph.copy(), frame.fg.copy(), frame.bg.copy()
    out = getattr(Fx(), name).apply(frame, amount, CellClock(3, 12))
    assert out.glyph.shape == (30, 80) and out.glyph.dtype == np.uint16
    for color, shape in ((out.fg, (30, 80, 3)), (out.bg, (3,))):
        assert color.shape == shape and color.dtype == np.float32
        assert 0 <= color.min() and color.max() <= 1
    for old, new in zip(before, (frame.glyph, frame.fg, frame.bg), strict=True):
        np.testing.assert_array_equal(old, new)


@pytest.mark.parametrize("name", NAMES)
def test_cell_fx_do_something_and_repeat_exactly(frame, name):
    effect = getattr(Fx(), name)
    a = effect.apply(frame, 0.8, CellClock(3, 12))
    b = effect.apply(frame, 0.8, CellClock(3, 12))
    np.testing.assert_array_equal(a.glyph, b.glyph)
    np.testing.assert_array_equal(a.fg, b.fg)
    assert np.any(a.glyph != frame.glyph) or np.any(a.fg != frame.fg)


def test_amounts_are_clamped_and_capped():
    fx = Fx()
    fx.glitch.amount, fx.flicker.amount, fx.fade.amount = 7.0, 1.0, -1.0
    assert fx.glitch.strength() == 1.0
    assert fx.glitch.strength(reduced=True) == 0.25
    assert fx.flicker.strength(reduced=True) == 0.0
    assert fx.fade.strength() == 0.0
    fx.reset()
    assert fx.glitch.amount == 0.0


def strobe(value):
    full = np.full((10, 20, 3), value, np.float32)
    return Frame(np.full((10, 20), 1, np.uint16), full, full[0, 0])


def test_flash_guard_limits_a_strobe_to_under_three_flashes_per_second():
    atlas, guard = GlyphAtlas(), FlashGuard()
    shown = []
    for i in range(600):  # 10 s of black / white at 10 Hz
        out = guard.limit(strobe(float(i // 3 % 2)), atlas.density, i * DT)
        shown.append(mean_luminance(out, atlas.density))
    assert np.diff(shown).max() <= MAX_RISE * DT + 1e-4

    # Count flashes: a rise and a fall of at least 0.1.
    flashes, low, high, rising = 0, shown[0], shown[0], True
    for v in shown:
        low, high = min(low, v), max(high, v)
        if rising and v - low >= 0.1:
            rising, high = False, v
        elif not rising and high - v >= 0.1:
            rising, low, flashes = True, v, flashes + 1
    assert flashes / 10 < 3


def test_flash_guard_lets_steady_and_darkening_pictures_through():
    atlas, guard = GlyphAtlas(), FlashGuard()
    bright, dark = strobe(0.9), strobe(0.1)
    assert guard.limit(bright, atlas.density, 0.0) is bright
    assert guard.limit(bright, atlas.density, 1.0) is bright
    assert guard.limit(dark, atlas.density, 1.01) is dark
    assert guard.limit(bright, atlas.density, 9.0) is bright
