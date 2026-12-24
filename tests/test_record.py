import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

from glyphforge.cli import main
from glyphforge.core.grid import Viewport
from glyphforge.glyphs.atlas import GlyphAtlas
from glyphforge.input.live import LiveInput
from glyphforge.input.replay import ReplayInput
from glyphforge.input.script import ScriptInput
from glyphforge.input.state import InputState
from glyphforge.record import Recorder, Recording, RecordingError
from glyphforge.record.recording import decode, encode
from glyphforge.runtime.compose import Composer
from glyphforge.runtime.offline import replayed, video_size
from glyphforge.runtime.simulation import Simulation
from glyphforge.scene import load_scene_class
from glyphforge.ui import Layout, Panels

VIGIL = Path(__file__).resolve().parents[1] / "scenes" / "vigil" / "scene.py"
STATE = {"mind": {}, "scars": [[0.1, 0.05, 0.4]]}


def hand():
    script = ScriptInput().move((0.9, -0.5)).move((0.1, 0.02), over=0.13).poke().wait(0.3)
    script.key("space").drag((0.3, 0.4), 0.3).shake(0.5).leave()
    return script


def perform(folder, ticks=150, layout="code", size=(540, 960)):
    """Record a scripted session; returns the file, the simulation and all of its frames."""
    regions = Layout(layout).split(Viewport(*size, (10, 17)))
    grid = regions.scene.grid()
    header = Recording.begin(
        VIGIL, seed=5, size=size, cell=(10, 17), grid=grid.shape, state=STATE, layout=layout
    )
    path = folder / "a.gfrec"
    recorder = Recorder(hand(), header, path)
    sim = Simulation(load_scene_class(VIGIL)(), grid, recorder, 5, STATE)
    frames = run(sim, regions, ticks)
    recorder.close()
    return path, sim, frames


def run(sim, regions, ticks):
    composer = Composer(sim.scene, GlyphAtlas((10, 17), font=sim.scene.font))
    panels = Panels(VIGIL, regions, "@me")
    panels.attach(sim)
    frames = []
    for _ in range(ticks):
        sim.tick()
        frame = composer.compose(sim.render(1.0), sim.scene.fx, sim.clock)
        frames.append([frame, *(layer.frame for layer in panels.layers(frame))])
    return frames


def test_replay_gives_the_same_state_and_the_same_frames(tmp_path):
    path, sim, frames = perform(tmp_path)
    recording = Recording.load(path)
    assert recording.ticks == 150 and not recording.warnings()
    again, regions = replayed(recording)
    for old, new in zip(frames, run(again, regions, 150), strict=True):
        assert len(old) == len(new) == 3
        for a, b in zip(old, new, strict=True):
            assert np.array_equal(a.glyph, b.glyph) and np.array_equal(a.fg, b.fg)
            assert np.array_equal(a.bg, b.bg)
    assert again.scene.debug() == sim.scene.debug()
    assert again.scene.save_state() == sim.scene.save_state()
    assert again.events == sim.events


def test_every_kind_of_input_survives():
    states = [
        InputState(cursor=(0.1 + 0.2, -1 / 3), signals={"mic": 0.25}),
        InputState((1.0, 0.5), frozenset({"left"}), (("left", 1.0, 0.5),), wheel=-1.5),
        InputState((1.0, 0.5), frozenset({"left"}), keys_down=frozenset("ab")),
        InputState(None, released=(("left", 0.0, 0.0),), keys_pressed=frozenset({"space"})),
        InputState(),
    ]
    before = after = InputState()
    for state in states:
        entry = json.loads(json.dumps(encode(state, before)))
        after = decode(entry, after)
        assert after == state
        before = state


def test_a_quiet_hand_takes_no_space(tmp_path):
    path, _, _ = perform(tmp_path, ticks=150)
    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) < 110  # the hand is still or away for the rest
    assert json.loads(lines[-1]) == {"end": 150}


def test_after_the_end_nobody_is_there(tmp_path):
    path, _, _ = perform(tmp_path, ticks=20)
    source = ReplayInput(Recording.load(path))
    assert source.take(1).cursor is not None
    assert source.take(21) == InputState()


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda t: "", "not a glyphforge recording"),
        (lambda t: "hello\n" + t, "not a glyphforge recording"),
        (lambda t: "[1]\n", "not a glyphforge recording"),
        (lambda t: t.replace('"gfrec": 1', '"gfrec": 0', 1), "format 0"),
        (lambda t: t.replace('"cell": [10, 17]', '"cell": [0, 17]', 1), "damaged header"),
        (lambda t: t.replace('"seed": 5, ', "", 1), "damaged header"),
        (lambda t: t.replace('{"t":1,', '{"t":1,,', 1), "damaged in line 2"),
        (lambda t: t.splitlines()[0], "empty or damaged"),
    ],
)
def test_broken_files_are_explained(tmp_path, change, message):
    path, _, _ = perform(tmp_path, ticks=20)
    path.write_text(change(path.read_text(encoding="utf-8")), encoding="utf-8")
    with pytest.raises(RecordingError, match=message):
        Recording.load(path)
    assert main(["export", str(path)]) == 1


def test_a_cut_off_file_is_used_as_far_as_it_goes(tmp_path):
    path, _, _ = perform(tmp_path, ticks=20)
    text = path.read_text(encoding="utf-8")
    path.write_text(text[: text.rindex('{"end"')] + '{"t":19,"c":[0.', encoding="utf-8")
    recording = Recording.load(path)
    assert recording.cut_off and 0 < recording.ticks <= 20
    assert "cut off" in recording.warnings()[0]


def test_other_versions_and_changed_scenes_give_a_warning(tmp_path):
    path, _, _ = perform(tmp_path, ticks=5)
    recording = Recording.load(path)
    recording.engine, recording.scene_hash = "0.0.1", "x"
    text = " ".join(recording.warnings())
    assert "0.0.1" in text and "scene changed" in text
    recording.scene = "nowhere.py"
    with pytest.raises(RecordingError, match="missing"):
        recording.warnings()


def test_video_sizes():
    assert video_size((1080, 1920)) == (1080, 1920)
    assert video_size((1505, 847), 2.0) == (3010, 1694)
    assert video_size((1505, 847)) == (1504, 846)
    assert video_size((1080, 1920), size=(720, 1280)) == (720, 1280)
    with pytest.raises(ValueError, match="shape is different"):
        video_size((1080, 1920), size=(1920, 1080))
    with pytest.raises(ValueError, match="even"):
        video_size((1080, 1920), size=(541, 961))


def probe(path):
    command = ["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(path)]
    streams = json.loads(subprocess.run(command, capture_output=True, check=True).stdout)
    return {stream["codec_type"]: stream for stream in streams["streams"]}


@pytest.mark.skipif(shutil.which("ffprobe") is None, reason="needs ffmpeg")
@pytest.mark.parametrize("options", [["--fps", "60"], ["--fps", "30", "--size", "360x640"]])
def test_export_writes_a_video_with_sound(tmp_path, options):
    moderngl = pytest.importorskip("moderngl")
    try:
        moderngl.create_context(standalone=True, require=330).release()
    except Exception as error:
        pytest.skip(f"no OpenGL: {error}")
    path, _, _ = perform(tmp_path, ticks=60)
    assert main(["export", str(path), *options]) == 0
    streams = probe(tmp_path / "a.mp4")
    video, audio = streams["video"], streams["audio"]
    assert (video["codec_name"], video["pix_fmt"]) == ("h264", "yuv420p")
    size = (360, 640) if "360x640" in options else (540, 960)
    assert (video["width"], video["height"]) == size
    assert int(video["nb_frames"]) == int(options[1])
    assert abs(float(audio["duration"]) - 1.0) < 0.05
    assert not list(tmp_path.glob("*.part.mp4"))


def test_the_motion_of_a_captured_mouse_arrives_once_and_is_recorded():
    live = LiveInput()
    live.turn(3.0, -1.0)
    live.turn(2.5, 0.0)
    first, second = live.take(1), live.take(2)
    assert first.look == (5.5, -1.0) and second.look == (0.0, 0.0)
    entry = json.loads(json.dumps(encode(first, InputState())))
    assert entry == {"l": [5.5, -1.0]}
    assert decode(entry, InputState()) == first
    assert decode({}, first).look == (0.0, 0.0)
    live.turn(9.0, 9.0)
    live.discard_pending()
    assert live.take(3).look == (0.0, 0.0)


def test_scripts_hold_keys_and_turn():
    code = ScriptInput().hold_keys("w", "left_shift", seconds=0.1).turn(60, over=0.1)
    file = ScriptInput(
        [
            {"t": 1 / 60, "key_down": "w"},
            {"t": 1 / 60, "key_down": "left_shift"},
            {"t": 7 / 60, "key_up": "w"},
            {"t": 7 / 60, "key_up": "left_shift"},
            {"t": 7 / 60, "look": [60, 0], "over": 0.1},
        ]
    )
    for script in (code, file):
        states = [script.take(tick) for tick in range(1, 20)]
        assert [len(s.keys_down) for s in states] == [2] * 6 + [0] * 13
        assert [len(s.keys_pressed) for s in states] == [2] + [0] * 18
        assert sum(s.look[0] for s in states) == pytest.approx(60)
