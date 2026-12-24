import time

import pytest

from glyphforge.core.grid import Grid
from glyphforge.glyphs import GlyphAtlas
from glyphforge.input.state import NullInput
from glyphforge.runtime.reload import SceneWatcher, build, reload
from glyphforge.scene import SceneLoadError, load_scene_class

GOOD = """
import numpy as np
from glyphforge import Scene, Shading
VALUE = 1
class Demo(Scene):
    def setup(self, ctx): self.count = 0
    def update(self, ctx): self.count += 1
    def render(self, ctx): return Shading(luma=np.zeros(ctx.grid.shape, np.float32))
    def save_state(self): return {"count": self.count}
    def load_state(self, state): self.count = state["count"]
    def debug(self): return {"value": VALUE}
"""


@pytest.fixture
def running(tmp_path):
    path = tmp_path / "demo.py"
    path.write_text(GOOD, encoding="utf-8")
    atlas = GlyphAtlas()
    sim, _ = build(load_scene_class(path), Grid.create(10, 20), NullInput(), atlas)
    for _ in range(7):
        sim.tick()
    return path, sim, atlas


def test_reload_takes_new_code_and_keeps_state(running):
    path, sim, atlas = running
    path.write_text(GOOD.replace("VALUE = 1", "VALUE = 2"), encoding="utf-8")
    new, _ = reload(path, sim, atlas)
    assert new.scene.debug() == {"value": 2}
    assert new.scene.count == 7  # the trial run left no trace


@pytest.mark.parametrize(
    "change",
    [
        ("class Demo(Scene):", "class Demo(Scene:"),
        ("VALUE = 1", "VALUE = missing"),
        ("self.count += 1", "self.cuont += 1"),
        ("np.zeros(ctx.grid.shape, np.float32)", "np.zeros(5)"),
        ("class Demo(Scene):", "class Demo:"),
    ],
)
def test_broken_code_never_replaces_the_running_scene(running, change):
    path, sim, atlas = running
    path.write_text(GOOD.replace(*change), encoding="utf-8")
    with pytest.raises(SceneLoadError):
        reload(path, sim, atlas)
    sim.tick()
    assert sim.scene.count == 8


def test_watcher_reports_a_save_once(running):
    path, _, _ = running
    watcher = SceneWatcher(path, settle=0.05)
    watcher.start()
    try:
        time.sleep(0.1)
        assert not watcher.changed()
        path.write_text(GOOD + "\n", encoding="utf-8")
        deadline = time.monotonic() + 5
        while not watcher.changed():
            assert time.monotonic() < deadline, "save was not noticed"
            time.sleep(0.01)
        time.sleep(0.2)
        assert not watcher.changed()
    finally:
        watcher.stop()


@pytest.fixture
def package(tmp_path):
    (tmp_path / "__init__.py").write_text("")
    (tmp_path / "part.py").write_text("VALUE = 1")
    path = tmp_path / "scene.py"
    path.write_text(GOOD.replace("VALUE = 1", "from .part import VALUE"), encoding="utf-8")
    return path


def test_package_scene_rereads_every_file(package):
    part = package.parent / "part.py"
    assert load_scene_class(package)().debug() == {"value": 1}
    part.write_text("VALUE = 2")  # same size, same second: a .pyc would hide this
    changed = load_scene_class(package)
    assert changed().debug() == {"value": 2}
    part.write_text("VALUE = ")
    with pytest.raises(SceneLoadError, match="part.py"):
        load_scene_class(package)
    assert changed().debug() == {"value": 2}
    assert not (package.parent / "__pycache__").exists()


def test_watcher_covers_the_whole_package(package):
    watcher = SceneWatcher(package, settle=0.05)
    watcher.start()
    try:
        time.sleep(0.1)
        (package.parent / "part.py").write_text("VALUE = 3")
        deadline = time.monotonic() + 5
        while not watcher.changed():
            assert time.monotonic() < deadline, "save was not noticed"
            time.sleep(0.01)
    finally:
        watcher.stop()
