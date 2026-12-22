import moderngl
import numpy as np
import pytest

from glyphforge.core.frame import Frame
from glyphforge.core.grid import Viewport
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
        rng.random((7, 13, 3), dtype=np.float32),
    )
    renderer = GlyphRenderer(ctx, atlas)
    renderer.draw(frame, view, np.array([1.0, 0.0, 0.0]))
    image = np.asarray(renderer.read()).astype(int)
    renderer.release()

    k = atlas.coverage[frame.glyph].transpose(0, 2, 1, 3)[..., None] / 255.0
    cells = frame.bg[:, None, :, None] * (1 - k) + frame.fg[:, None, :, None] * k
    expected = np.zeros((view.height, view.width, 3))
    expected[...] = (1.0, 0.0, 0.0)
    ox, oy = view.origin
    h, w = 7 * cell[1], 13 * cell[0]
    expected[oy : oy + h, ox : ox + w] = cells.reshape(h, w, 3)
    assert np.abs(image - expected * 255).max() <= 2
