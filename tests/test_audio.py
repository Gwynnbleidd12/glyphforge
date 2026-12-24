import wave
from pathlib import Path

import numpy as np
import pytest

from glyphforge.audio import Cut, Level, Loop, Mixer, Sound, sounds
from glyphforge.audio import synth as s
from glyphforge.audio.director import SAMPLES_PER_TICK, record, write_wav
from glyphforge.audio.mixer import CEILING, VOICES
from glyphforge.cli import main
from glyphforge.core.grid import Grid
from glyphforge.input.script import ScriptInput
from glyphforge.runtime.simulation import Simulation
from glyphforge.scene import Scene, load_scene_class

VIGIL = Path(__file__).resolve().parents[1] / "scenes" / "vigil" / "scene.py"
CLICK = Sound((np.concatenate([np.ones(400, np.float32), np.zeros(2, np.float32)]),), 0.5, 0.0, 0.0)
ONE_SHOTS = ("heart", "wet_tick", "flesh", "gasp", "growl", "flap")
LOOPS = ("drone", "breath", "fury")


def mix(mixer, seconds, block=256):
    out = np.zeros((round(seconds * s.RATE), 2), np.float32)
    for i in range(0, len(out), block):
        mixer.render(out[i : i + block])
    return out


def warm(**settings):
    """A mixer that has finished fading in."""
    mixer = Mixer(**settings)
    mix(mixer, 0.5)
    return mixer


@pytest.mark.parametrize("name", ONE_SHOTS)
def test_one_shots_are_clean(name):
    for x in getattr(sounds, name)().variants:
        assert x.dtype == np.float32 and np.isfinite(x).all()
        assert 0.9 < np.abs(x).max() <= 1.0
        assert abs(x[0]) < 1e-3 and abs(x[-1]) < 1e-3
        assert len(x) < s.RATE


@pytest.mark.parametrize("name", LOOPS)
def test_loops_have_no_seam(name):
    x = getattr(sounds, name)().data
    assert x.dtype == np.float32 and np.abs(x).max() <= 1.0
    steps = np.abs(np.diff(x))
    assert abs(x[0] - x[-1]) <= steps.max()


def test_filter_keeps_only_its_band():
    x = s.band(s.sine(100, 1.0) + s.sine(5000, 1.0), 1000, 20000)
    power = np.abs(np.fft.rfft(x))
    assert power[5000] > 100 * power[100]


def test_nothing_is_ever_louder_than_the_ceiling():
    mixer = warm()
    loud = Sound((np.full(20000, 9.0, np.float32),), 1.0, 0.0, 0.0)
    for _ in range(60):
        mixer.play(loud, {"strength": 1.0})
    out = mix(mixer, 1.0)
    assert 0.5 < np.abs(out).max() <= CEILING
    assert len(mixer._voices) <= VOICES + 40  # the rest is on its way out
    mix(mixer, 3.0)
    assert mixer.reduction > 0.95  # and it lets go again


def test_broken_samples_become_silence():
    mixer = warm()
    mixer.play(Sound((np.full(900, np.nan, np.float32),), 1.0), {})
    assert np.all(mix(mixer, 0.1) == 0.0)


def test_voices_are_limited():
    mixer = warm()
    long = Sound((np.full(90000, 0.01, np.float32),), 1.0, 0.0, 0.0)
    for _ in range(100):
        mixer.play(long, {})
    mix(mixer, 0.1)
    assert len(mixer._voices) == VOICES


def test_strength_and_position():
    def play(**data):
        mixer = warm()
        mixer.play(CLICK, data)
        return np.abs(mix(mixer, 0.05)).max(axis=0)

    assert play(strength=1.0)[0] > 2.0 * play(strength=0.1)[0]
    left, right = play(pos=(-1.6, 0.0)), play(pos=(1.6, 0.0))
    assert left[0] > 2.0 * left[1] and right[1] > 2.0 * right[0]


def test_repeats_differ_a_little():
    mixer = warm()
    takes = []
    for _ in range(4):
        mixer.play(sounds.flesh(), {"strength": 0.8})
        takes.append(mix(mixer, 0.6))
    assert all(not np.array_equal(takes[0], other) for other in takes[1:])


def test_mute_volume_and_loops_change_without_a_click():
    mixer = Mixer()
    mixer.set_loops({"hum": Loop(s.sine(100, 1.0), 1.0)})
    mixer.set_levels({"hum": Level(0.5)})
    first = mix(mixer, 0.5)
    mixer.muted = True
    second = mix(mixer, 0.5)
    both = np.concatenate([first, second])
    assert np.abs(np.diff(both[:, 0])).max() < 0.02
    assert np.abs(second[-500:]).max() < 1e-4


def test_cut_silences_what_plays():
    mixer = warm()
    mixer.play(Sound((np.full(90000, 0.5, np.float32),), 1.0, 0.0, 0.0), {})
    assert np.abs(mix(mixer, 0.1)).max() > 0.2
    mixer.play(Cut(0.05), {})
    mix(mixer, 0.06)
    assert np.all(mix(mixer, 0.1) == 0.0)


class Clicker(Scene):
    sounds = {"tick": CLICK}

    def update(self, ctx):
        if ctx.tick in (30, 47):
            ctx.emit("tick", strength=1.0)


def test_events_sound_exactly_on_their_tick():
    out = record(Simulation(Clicker(), Grid.create(10, 20), ScriptInput()), 1.0)
    heard = np.flatnonzero(np.abs(out[:, 0]) > 0.0)
    assert heard[0] == 29 * SAMPLES_PER_TICK
    assert heard[heard > heard[0] + 5000][0] == 46 * SAMPLES_PER_TICK


def rough(pokes=16):
    script = ScriptInput().move((1.6, -0.9))
    for i in range(pokes):
        script.move((0.9, -0.95), over=0.25).move((0.9, 0.1 * (i % 3)), over=0.1).poke()
    return script


def perform(seconds):
    sim = Simulation(load_scene_class(VIGIL)(), Grid.create(26, 80), rough())
    heard = []
    out = record(sim, seconds)
    return out, heard, sim


def test_same_input_gives_the_same_wav(tmp_path):
    for name in ("a.wav", "b.wav"):
        write_wav(tmp_path / name, perform(4.0)[0])
    assert (tmp_path / "a.wav").read_bytes() == (tmp_path / "b.wav").read_bytes()
    with wave.open(str(tmp_path / "a.wav")) as file:
        assert (file.getframerate(), file.getnchannels()) == (s.RATE, 2)
        assert file.getnframes() == 4 * s.RATE


def test_vigil_goes_silent_when_it_swallows():
    sim = Simulation(load_scene_class(VIGIL)(), Grid.create(26, 80), rough())
    dark = []
    old = sim.tick

    def tick():
        old()
        dark.append(sim.scene.mind.swallowed)

    sim.tick = tick
    out = record(sim, 16.0)
    loud = np.abs(out).max(axis=1).reshape(-1, SAMPLES_PER_TICK).max(axis=1)
    dark = np.array(dark)
    start = int(np.argmax(dark))
    assert dark.any()
    assert loud[start - 60 : start].max() > 0.1
    assert loud[start + 40 : start + 110].max() < 1e-3
    assert np.abs(out).max() <= CEILING


def test_cli_writes_a_wav(tmp_path):
    out = tmp_path / "x.wav"
    assert main(["wav", str(VIGIL), "--t", "0.5", "--out", str(out)]) == 0
    assert out.stat().st_size > 40000


def test_without_a_package_or_a_device_it_is_just_silent(monkeypatch):
    import sys
    import types

    from glyphforge.audio.output import Output

    monkeypatch.setitem(sys.modules, "sounddevice", None)
    missing = Output(Mixer())

    def refuse(*args, **settings):
        raise RuntimeError("no device")

    fake = types.SimpleNamespace(query_hostapis=list, OutputStream=refuse, WasapiSettings=dict)
    monkeypatch.setitem(sys.modules, "sounddevice", fake)
    refused = Output(Mixer())
    for output in (missing, refused):
        assert output.problem and not output.active
        output.close()


def test_a_hum_comes_from_its_side():
    def sides(pan):
        mixer = Mixer()
        mixer.set_loops({"hum": sounds.drone()})
        mixer.set_levels({"hum": Level(1.0, 1.0, pan)})
        out = np.zeros((s.RATE, 2), np.float32)
        for start in range(0, s.RATE, 800):
            mixer.render(out[start : start + 800])
        return np.sqrt((out[s.RATE // 2 :] ** 2).mean(axis=0))

    left, right = sides(0.0)
    assert left == right > 0.0
    left, right = sides(-0.9)
    assert left > 5 * right
    assert sides(0.9)[1] == pytest.approx(left)
