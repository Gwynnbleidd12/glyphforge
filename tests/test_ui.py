from pathlib import Path

import numpy as np
import pytest

from glyphforge.core.grid import Viewport, fit
from glyphforge.glyphs.atlas import GlyphAtlas
from glyphforge.ui import Layout
from glyphforge.ui.code_panel import CALM, HOLD, CodePanel, Focus, Listing, _wrap

VIGIL = Path(__file__).resolve().parents[1] / "scenes" / "vigil" / "scene.py"

SOURCE = '''\
class A:
    """Text."""

    # @mark poke
    def poke(self, x):
        y = x

        return y

    def other(self):
        a = 1
        # @mark beat quiet
        b = 2
        c = (
            3,
        )

        d = 4
        # @mark first
        if a:
            b = 5
        # @mark second
        elif b:
            c = 6
        return "end"
'''


def block(listing, name):
    found = listing.blocks[name]
    return [line.strip() for line in listing.lines[found.first : found.last + 1]]


def test_marks_name_the_code_under_them():
    listing = Listing([("a.py", SOURCE)])
    assert block(listing, "poke") == ["def poke(self, x):", "y = x", "", "return y"]
    assert block(listing, "beat") == ["b = 2", "c = (", "3,", ")"]
    assert block(listing, "first") == ["if a:", "b = 5"]
    assert block(listing, "second") == ["elif b:", "c = 6"]
    assert listing.blocks["beat"].quiet and not listing.blocks["poke"].quiet
    assert not any("@mark" in line for line in listing.lines)
    assert all(len(a) == len(b) for a, b in zip(listing.lines, listing.kinds, strict=True))


def test_every_mark_in_vigil_is_an_event_with_code():
    listing = Listing.read(VIGIL)
    text = "".join(p.read_text(encoding="utf-8") for p in VIGIL.parent.glob("*.py"))
    assert {"flinch", "beat", "blink", "mood", "swallow"} <= set(listing.blocks)
    for name, found in listing.blocks.items():
        assert f'"{name}"' in text
        assert 0 <= found.last - found.first < 32
    assert listing.blocks["flinch"].file == "reflexes.py"


def run(focus, seconds):
    for _ in range(round(seconds * 60)):
        focus.step(1 / 60)


def test_blocks_stay_long_enough_to_read():
    focus = Focus(Listing([("a.py", SOURCE)]).blocks)
    focus.hear("poke")
    run(focus, 0.2)
    focus.hear("first")
    focus.hear("second")
    assert focus.current == "poke"
    run(focus, HOLD - 0.3)
    assert focus.current == "poke"
    run(focus, 0.2)
    assert focus.current == "second"  # the newest of those that waited
    focus.hear("nothing with this name")
    run(focus, HOLD + 0.1)
    assert focus.current == "second" and not focus.lit


def test_quiet_blocks_wait_until_nothing_else_happens():
    focus = Focus(Listing([("a.py", SOURCE)]).blocks)
    focus.hear("poke")
    run(focus, HOLD + 0.2)
    focus.hear("beat")
    assert focus.current == "poke"
    run(focus, CALM)
    focus.hear("beat")
    assert focus.current == "beat"


def test_panel_glides_and_lights_up():
    listing = Listing([("a.py", "# top\n" * 60 + SOURCE)])
    atlas = GlyphAtlas((8, 16))
    panel = CodePanel(listing)
    panel.fit(40, 12, atlas)
    panel.hear("poke", {})
    before = panel.scroll.value
    steps = []
    for _ in range(90):
        panel.step()
        steps.append(panel.scroll.value - before)
        before = panel.scroll.value
    assert max(np.abs(steps[1:])) < 2.5  # rows per tick, after a jump close to the goal
    start, end = panel._span("poke")
    assert panel.scroll.value <= start and end <= panel.scroll.value + 12
    assert panel._light[start:end].min() > 0.9 or not panel.focus.lit


def test_long_lines_are_wrapped_without_losing_anything():
    line = "    value = first_function(argument, other) + second_function(argument)"
    pieces = _wrap(line, bytes(len(line)), 30)
    assert len(pieces) > 1 and all(len(text) <= 30 for text, _ in pieces)
    assert "".join(text.replace(" ", "") for text, _ in pieces) == line.replace(" ", "")


@pytest.mark.parametrize("size", [(1080, 1920), (1920, 1080), (1080, 1080)])
def test_layout_parts_do_not_overlap(size):
    regions = Layout("code").split(Viewport(*size, (10, 17)))
    scene, hud, code = regions.scene, regions.hud, regions.code
    right = scene.origin[0] + scene.cols * 10
    bottom = scene.origin[1] + scene.rows * 17
    for area in (hud, code):
        assert area.x >= right or area.y >= bottom
        assert area.x + area.w <= size[0] and area.y + area.h <= size[1]
    assert hud.y + hud.h == code.y
    assert code.w // regions.text_cell[0] >= 60


@pytest.mark.parametrize("size", [(1080, 1920), (1920, 1080)])
def test_cursor_is_local_to_the_scene(size):
    scene = Layout("code").split(Viewport(*size, (10, 17))).scene
    grid = scene.grid()
    x0, y0 = scene.origin
    w, h = scene.cols * 10, scene.rows * 17
    assert scene.to_scene(x0 + w / 2, y0 + h / 2) == pytest.approx((0.0, 0.0))
    assert scene.to_scene(x0, y0) == pytest.approx((-grid.aspect, -1.0))
    assert scene.to_scene(x0 + w, y0 + h) == pytest.approx((grid.aspect, 1.0))
    assert scene.to_pixels(*scene.to_scene(123.0, 45.0)) == pytest.approx((123.0, 45.0))
    assert scene.contains(x0 + 1, y0 + 1)
    assert not scene.contains(size[0] - 5, size[1] - 5)  # the code is there


def test_scaled_picture_has_the_same_cells():
    regions = Layout("code").split(Viewport(1080, 1920, (10, 17)))
    big = regions.scaled(2)
    a, b = regions.scene.grid(), big.scene.grid()
    assert a.aspect == b.aspect and np.array_equal(a.x, b.x) and np.array_equal(a.y, b.y)
    assert big.code.w // big.text_cell[0] == regions.code.w // regions.text_cell[0]


def test_fit_keeps_the_shape():
    area = fit((1080, 1920), (1920, 1080))
    assert (area.x, area.y, area.w, area.h) == (656, 0, 608, 1080)
    with pytest.raises(ValueError, match="unknown layout"):
        Layout("other")
