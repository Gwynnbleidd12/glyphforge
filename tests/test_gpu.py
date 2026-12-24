import moderngl
import numpy as np
import pytest

from glyphforge.core.frame import Frame
from glyphforge.core.grid import Viewport
from glyphforge.fx import Fx
from glyphforge.glyphs import GlyphAtlas
from glyphforge.gpu.renderer import GlyphRenderer


@pytest.fixture(scope="module")
def ctx():
    try:
        context = moderngl.create_context(standalone=True, require=330)
    except Exception as error:
        pytest.skip(f"no OpenGL 3.3 context: {error}")
    yield context
    context.release()


@pytest.mark.parametrize("cell", [(8, 16), (9, 17)])
def test_gpu_draws_exactly_the_atlas_pixels(ctx, cell):
    """The expected picture is assembled from the atlas, so no stored PNG is needed."""
    atlas = GlyphAtlas(cell)
    view = Viewport(cell[0] * 13 + 5, cell[1] * 7 + 3, cell)
    rng = np.random.default_rng(3)
    frame = Frame(
        rng.integers(0, len(atlas), (7, 13)).astype(np.uint16),
        rng.random((7, 13, 3), dtype=np.float32),
        np.array([0.4, 0.0, 0.2], np.float32),
    )
    renderer = GlyphRenderer(ctx, atlas)
    renderer.draw(frame, view)
    image = np.asarray(renderer.read()).astype(int)
    renderer.release()

    k = atlas.coverage[frame.glyph].transpose(0, 2, 1, 3)[..., None] / 255.0
    cells = frame.bg * (1 - k) + frame.fg[:, None, :, None] * k
    expected = np.zeros((view.height, view.width, 3))
    expected[...] = frame.bg  # the margin too
    ox, oy = view.origin
    h, w = 7 * cell[1], 13 * cell[0]
    expected[oy : oy + h, ox : ox + w] = cells.reshape(h, w, 3)
    assert np.abs(image - expected * 255).max() <= 2


def gray(view, atlas, value=0.5):
    shape = (view.rows, view.cols)
    color = np.full((*shape, 3), value, np.float32)
    return Frame(np.full(shape, atlas.index("#"), np.uint16), color, np.zeros(3, np.float32))


@pytest.mark.parametrize("name", ["chroma", "bloom", "scanlines", "grain", "vignette"])
def test_post_fx_change_the_picture_and_zero_does_not(ctx, name):
    atlas, view = GlyphAtlas(), Viewport(320, 200, (8, 16))
    renderer, fx, frame = GlyphRenderer(ctx, atlas), Fx(), gray(view, atlas, 1.0)
    renderer.draw(frame, view)
    plain = np.asarray(renderer.read()).astype(int)
    renderer.draw(frame, view, fx=fx)
    np.testing.assert_array_equal(plain, np.asarray(renderer.read()))
    getattr(fx, name).amount = 0.8
    renderer.draw(frame, view, fx=fx, tick=5)
    out = np.asarray(renderer.read()).astype(int)
    renderer.release()
    assert out.shape == plain.shape
    assert 0.5 < np.abs(out - plain).mean() < 60
    if name == "bloom":
        assert out.mean() > plain.mean()
    if name == "vignette":
        assert abs(out[100, 160:200] - plain[100, 160:200]).max() <= 1  # center untouched


def test_overlay_is_drawn_after_the_effects(ctx):
    atlas, view, fx = GlyphAtlas(), Viewport(320, 208, (8, 16)), Fx()
    fx.fade.amount = fx.vignette.amount = fx.scanlines.amount = 1.0
    overlay = Frame.clear(view.rows, view.cols, np.ones(3, np.float32))
    overlay.glyph[0, 0] = 0
    renderer = GlyphRenderer(ctx, atlas)
    renderer.draw(gray(view, atlas), view, fx=fx, overlay=overlay)
    out = np.asarray(renderer.read())
    renderer.release()
    assert (out[:16, :8] == 255).all()  # the panel is untouched by effects
    assert out[:16, 8:16].max() < 255  # and the picture shows through beside it


def test_bloom_is_a_thin_halo_and_does_not_fill_cells(ctx):
    atlas, view, fx = GlyphAtlas((10, 17)), Viewport(410, 255, (10, 17)), Fx()
    frame = gray(view, atlas, 1.0)
    frame.glyph[:] = 0
    frame.glyph[7, 20] = atlas.index("@")
    renderer = GlyphRenderer(ctx, atlas)
    renderer.draw(frame, view, fx=fx)
    plain = np.asarray(renderer.read()).astype(int).max(axis=-1)
    fx.bloom.amount, fx.bloom.threshold, fx.bloom.radius = 0.15, 0.18, 1.1
    renderer.draw(frame, view, fx=fx)
    out = np.asarray(renderer.read()).astype(int).max(axis=-1)
    renderer.release()
    ground = plain == 0
    assert out[ground].max() > 0  # light spills over the edge of the character
    assert out[ground].max() < 0.25 * plain.max()  # but stays far darker than its ink
    rows, cols = np.nonzero(~ground)
    y, x = np.mgrid[: plain.shape[0], : plain.shape[1]]
    away = np.hypot(y - rows.mean(), x - cols.mean()) > 3 * 17
    assert out[away].max() == 0  # and is gone after a few cells
