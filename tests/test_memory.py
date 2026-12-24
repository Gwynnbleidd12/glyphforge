import json
from pathlib import Path

import numpy as np
import pytest

from glyphforge.cli import _parser
from glyphforge.core.grid import Grid
from glyphforge.input.script import ScriptInput
from glyphforge.runtime.memory import Memory, data_folder
from glyphforge.runtime.simulation import Simulation
from glyphforge.scene import load_scene_class

ROOT = Path(__file__).resolve().parents[1]
VIGIL = ROOT / "scenes" / "vigil" / "scene.py"


def test_round_trip_and_forget(tmp_path):
    memory = Memory(tmp_path / "a.py")
    assert memory.load() is None
    memory.save({"x": [1, 2.5]}, wait=True)
    assert Memory(tmp_path / "a.py").load() == {"x": [1, 2.5]}
    assert memory.forget() and not memory.forget()
    assert memory.load() is None


def test_background_save_is_finished_by_the_last_one(tmp_path):
    memory = Memory(tmp_path / "a.py")
    for i in range(20):
        memory.save({"i": i})
    memory.save({"i": 99}, wait=True)
    assert Memory(tmp_path / "a.py").load() == {"i": 99}
    assert list(memory.path.parent.glob("*.tmp")) == []


def test_it_lives_outside_the_repo_and_is_named_after_the_package(tmp_path, monkeypatch):
    monkeypatch.delenv("GLYPHFORGE_DATA")
    assert not data_folder().is_relative_to(ROOT)
    path = Memory(VIGIL).path
    assert path.name.startswith("vigil-")
    assert path != Memory(tmp_path / "vigil.py").path


@pytest.mark.parametrize("text", ["", "{", "[]", '{"version": 99, "state": {}}', '{"state": 1}'])
def test_a_damaged_file_is_set_aside(tmp_path, text):
    memory = Memory(tmp_path / "a.py")
    memory.path.parent.mkdir(parents=True)
    memory.path.write_text(text, encoding="utf-8")
    assert memory.load() is None
    assert memory.problem
    assert memory.path.with_suffix(".bad").read_text(encoding="utf-8") == text


def test_state_must_be_plain(tmp_path):
    memory = Memory(tmp_path / "a.py")
    for bad in ({"x": np.zeros(3)}, {"x": float("nan")}):
        with pytest.raises((TypeError, ValueError)):
            memory.save(bad, wait=True)
    assert not memory.path.exists()


def test_cli_has_forget():
    assert _parser().parse_args(["play", "x.py", "--forget"]).forget
    assert not _parser().parse_args(["play", "x.py"]).forget


# -- Vigil -----------------------------------------------------------------------------


def session(script, seconds, state=None):
    """Play once; returns the scene and what it saved, after a trip through JSON."""
    scene = load_scene_class(VIGIL)()
    sim = Simulation(scene, Grid.create(52, 160), script, state=state)
    for _ in range(round(seconds * 60)):
        sim.tick()
    return sim, json.loads(json.dumps(scene.save_state(), allow_nan=False))


def rough():
    script = ScriptInput().move((1.6, -0.9))
    for i in range(12):
        spot = (0.8 if i % 2 else -0.8, 0.1)
        script.move((spot[0], -0.95), over=0.25).move(spot, over=0.1).poke()
    return script


def test_a_rough_visitor_is_met_warily_and_sees_the_scars():
    _, saved = session(rough(), 7.0)
    assert saved["mind"]["pokes"] == 12
    again, _ = session(ScriptInput(), 1.0, saved)
    assert again.scene.mind.mood == "wary"
    assert again.scene.mind.trust.value < 0.1
    assert 1 <= len(again.scene.reflexes.marks) == len(saved["scars"])
    fresh, _ = session(ScriptInput(), 1.0)
    assert fresh.scene.mind.mood == "calm"
    assert again.scene.pose_at(1.0, 1.0).upper < fresh.scene.pose_at(1.0, 1.0).upper - 0.15


def test_it_can_be_won_back():
    _, state = session(rough(), 7.0)
    for _ in range(4):
        script = ScriptInput().move((-0.6, -0.9))
        for i in range(12):
            script.move((0.6 if i % 2 == 0 else -0.6, -0.9), over=1.8)
        sim, state = session(script, 22.0, state)
    sim, _ = session(ScriptInput(), 0.5, state)
    assert sim.scene.mind.mood == "curious"


def test_a_grudge_alone_is_not_a_prison():
    state = {"mind": {"opinion": 0.0, "trust": 0.0, "pokes": 500}, "scars": []}
    sim, _ = session(ScriptInput(), 30.0, state)
    assert sim.scene.mind.mood != "wary"


def test_memory_survives_many_sessions_unchanged():
    _, first = session(rough(), 7.0)
    state = first
    for _ in range(5):
        _, state = session(ScriptInput(), 0.1, state)
    assert state["scars"] == first["scars"]
    assert state["mind"]["pokes"] == first["mind"]["pokes"]


def test_odd_memory_is_clamped():
    state = {"mind": {"opinion": 9, "trust": -4, "pokes": -1}, "scars": [[0.1, 0.1, 7]] * 30}
    sim, _ = session(ScriptInput(), 0.1, state)
    assert len(sim.scene.reflexes.marks) == 8
    assert 0.0 <= sim.scene.mind.trust.value <= 1.0
