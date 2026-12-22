import numpy as np
import pytest

from glyphforge.color import presets
from glyphforge.glyphs import RAMPS, GlyphAtlas, LumaMapper, Ramp


@pytest.fixture(scope="module")
def atlas():
    return GlyphAtlas((8, 16))


def test_empty_glyph_is_index_zero(atlas):
    assert atlas.index(" ") == 0
    assert atlas.density[0] == 0.0
    assert atlas.density[atlas.index("█")] == 1.0


def test_measured_density_orders_glyphs(atlas):
    d = atlas.density
    assert 0 < d[atlas.index(".")] < d[atlas.index("+")] < d[atlas.index("@")] < 1


def test_turkish_letters_are_drawn_and_distinct(atlas):
    for a, b in ("ıi", "şs", "ğg", "İI"):
        assert np.any(atlas.coverage[atlas.index(a)] != atlas.coverage[atlas.index(b)])


def test_sheet_holds_every_glyph(atlas):
    w, h = atlas.cell
    sheet = atlas.sheet()
    i = atlas.index("@")
    tile = sheet[i // 16 * h : i // 16 * h + h, i % 16 * w : i % 16 * w + w]
    np.testing.assert_array_equal(tile, atlas.coverage[i])


@pytest.mark.parametrize("name", RAMPS)
def test_ramp_ends(atlas, name):
    indices = RAMPS[name].indices(atlas)
    out = LumaMapper(RAMPS[name]).map(np.array([[0.0, 1.0]], np.float32), atlas)
    assert out[0, 0] == 0
    assert out[0, 1] == indices[-1]
    assert atlas.density[indices[-1]] == atlas.density[indices].max()


def test_auto_ramp_is_sorted_by_density(atlas):
    assert np.all(np.diff(atlas.density[RAMPS["dense"].indices(atlas)]) >= 0)


def test_ramp_with_unknown_glyph_is_rejected(atlas):
    with pytest.raises(ValueError, match="not in the atlas"):
        Ramp(" 漢").indices(atlas)


def test_hysteresis_ignores_small_changes_but_follows_large_ones(atlas):
    ramp = Ramp(" .:#")  # steps of 0.25
    mapper = LumaMapper(ramp, hysteresis=0.4)
    first = mapper.map(np.full((2, 2), 0.49, np.float32), atlas)
    np.testing.assert_array_equal(mapper.map(np.full((2, 2), 0.51, np.float32), atlas), first)
    assert mapper.map(np.full((2, 2), 0.9, np.float32), atlas)[0, 0] == atlas.index("#")
    assert mapper.map(np.zeros((2, 2), np.float32), atlas)[0, 0] == 0


def test_palette_ramp():
    out = presets.CRIMSON.ramp(np.array([[0.0, 1.0]], np.float32))
    assert out.shape == (1, 2, 3) and out.dtype == np.float32
    np.testing.assert_allclose(out[0, 1], presets.CRIMSON["bone"], atol=1e-6)
