"""Mixes everything that sounds. The same code runs in the audio callback and offline."""

from __future__ import annotations

import math
from collections import deque
from collections.abc import Mapping
from typing import Any, NamedTuple

import numpy as np

from glyphforge.audio.sounds import Cut, Loop, Sound
from glyphforge.audio.synth import RATE

VOICES = 24  # one-shots at the same time
CEILING = 0.89  # no output sample is ever louder (-1 dB)
KNEE = 0.70  # from here the last safety bends peaks instead of cutting them
RELEASE = 0.25  # seconds until the limiter has recovered 63 %
STEAL_FADE = 0.005  # seconds, for a voice that has to make room
VOLUME_TIME = 0.03  # seconds, smoothing of volume and mute
MAX_BLOCK = 2048


class Level(NamedTuple):
    """What a scene asks of a continuous voice."""

    gain: float = 0.0  # 0..1
    pitch: float = 1.0  # playback speed
    pan: float = 0.0  # -1 left .. 1 right


def _sides(pan: float) -> tuple[float, float]:
    """Gain left and right, equally loud everywhere; 1 and 1 in the middle."""
    angle = (pan + 1.0) * math.pi / 4.0
    return math.cos(angle) * math.sqrt(2), math.sin(angle) * math.sqrt(2)


class _Voice:
    """One playing sound."""

    __slots__ = ("data", "fade", "fade_step", "left", "pos", "rate", "right", "wait")

    def __init__(self, data: np.ndarray, rate: float, left: float, right: float, wait: int):
        self.data, self.rate, self.left, self.right, self.wait = data, rate, left, right, wait
        self.pos = 0.0
        self.fade = 1.0
        self.fade_step = 0.0  # lost per sample once it has to go


class _Hum:
    """One continuous voice."""

    __slots__ = ("data", "gain", "leaving", "pan", "pitch", "pos", "volume")

    def __init__(self, loop: Loop):
        self.data, self.volume = loop.data, loop.volume
        self.pos, self.gain, self.pitch, self.pan = 0.0, 0.0, 1.0, 0.0
        self.leaving = False


class Mixer:
    """Owns the voices. Every method except :meth:`render` may be called from another thread;
    they only append to a queue or replace one value, so nobody waits for a lock."""

    def __init__(self, seed: int = 0, volume: float = 1.0) -> None:
        self.volume = volume
        self.muted = False
        self.reduction = 1.0  # what the limiter multiplies with; 1 = nothing to do
        self._rng = np.random.default_rng((seed, 77))
        self._queue: deque[tuple] = deque()
        self._levels: Mapping[str, Level] = {}
        self._voices: list[_Voice] = []
        self._hums: dict[str, _Hum] = {}
        self._leaving: list[_Hum] = []
        self._master = 0.0  # fades in from silence
        self._count = np.arange(MAX_BLOCK, dtype=np.float64)
        self._ramp = (np.arange(1, MAX_BLOCK + 1, dtype=np.float32)) / MAX_BLOCK
        self._where = np.empty(MAX_BLOCK, np.float64)
        self._index = np.empty(MAX_BLOCK, np.int64)
        self._a = np.empty(MAX_BLOCK, np.float32)
        self._b = np.empty(MAX_BLOCK, np.float32)
        self._frac = np.empty(MAX_BLOCK, np.float32)

    # -- called by the game --------------------------------------------------------------

    def play(self, sound: Sound | Cut, data: Mapping[str, Any], aspect: float = 1.78, wait=0):
        """Start a sound ``wait`` samples from now, shaped by the data of its event."""
        if isinstance(sound, Cut):
            self._queue.append(("cut", sound.seconds, wait))
            return
        strength = min(1.0, max(0.0, float(data.get("strength", 0.7))))
        rng = self._rng
        semitones = sound.bend * strength + rng.uniform(-sound.detune, sound.detune)
        gain = sound.volume * (0.15 + 0.85 * strength) * rng.uniform(0.92, 1.0)
        pos = data.get("pos")
        side = max(-1.0, min(1.0, 0.7 * pos[0] / aspect)) if pos else 0.0
        variant = sound.variants[int(rng.integers(len(sound.variants)))]
        left, right = _sides(side)
        voice = _Voice(variant, 2.0 ** (semitones / 12.0), gain * left, gain * right, wait)
        self._queue.append(("play", voice))

    def reseed(self, seed: int) -> None:
        """Repeat the small random variations from the start."""
        self._rng = np.random.default_rng((seed, 77))

    def set_loops(self, loops: Mapping[str, Loop]) -> None:
        """Choose the continuous voices. They start silent."""
        self._queue.append(("loops", dict(loops)))

    def set_levels(self, levels: Mapping[str, Level]) -> None:
        """Where the continuous voices should go now. Missing ones fall silent."""
        self._levels = dict(levels)

    # -- called by the audio side --------------------------------------------------------

    def render(self, out: np.ndarray) -> None:
        """Fill ``out``, ``(samples, 2) float32``."""
        for start in range(0, len(out), MAX_BLOCK):
            self._block(out[start : start + MAX_BLOCK])

    def _block(self, out: np.ndarray) -> None:
        out[:] = 0.0
        while self._queue:
            self._obey(self._queue.popleft())
        for voice in self._voices:
            self._mix_voice(voice, out)
        self._voices = [v for v in self._voices if v.fade > 0.0 and v.pos < len(v.data) - 1]
        levels = self._levels
        for name, hum in self._hums.items():
            self._mix_hum(hum, levels.get(name, Level()), out)
        for hum in self._leaving:
            self._mix_hum(hum, Level(0.0, hum.pitch, hum.pan), out)
        self._leaving = [hum for hum in self._leaving if hum.gain > 1e-4]
        self._finish(out)

    def _obey(self, command: tuple) -> None:
        kind = command[0]
        if kind == "play":
            alive = [v for v in self._voices if v.fade_step == 0.0]
            if len(alive) >= VOICES:
                alive[0].fade_step = 1.0 / (STEAL_FADE * RATE)  # the oldest makes room
            self._voices.append(command[1])
        elif kind == "cut":
            for voice in self._voices:
                voice.fade_step = max(voice.fade_step, 1.0 / max(1.0, command[1] * RATE))
        else:
            self._leaving += self._hums.values()
            self._hums = {name: _Hum(loop) for name, loop in command[1].items()}

    def _read(self, data: np.ndarray, pos: float, rate: float, n: int, loop: bool) -> np.ndarray:
        """``n`` samples from ``pos`` on, read at ``rate``, into a reused buffer."""
        where, index = self._where[:n], self._index[:n]
        a, b, frac = self._a[:n], self._b[:n], self._frac[:n]
        np.multiply(self._count[:n], rate, out=where)
        where += pos
        np.floor(where, out=where)
        index[:] = where
        np.multiply(self._count[:n], rate, out=where)
        where += pos
        where -= index
        frac[:] = where
        mode = "wrap" if loop else "clip"
        np.take(data, index, out=a, mode=mode)
        index += 1
        np.take(data, index, out=b, mode=mode)
        b -= a
        b *= frac
        a += b
        return a

    def _mix_voice(self, voice: _Voice, out: np.ndarray) -> None:
        if voice.wait >= len(out):
            voice.wait -= len(out)
            return
        out = out[voice.wait :]
        voice.wait = 0
        n = min(len(out), math.ceil((len(voice.data) - 1 - voice.pos) / voice.rate))
        if n <= 0:
            voice.pos = len(voice.data)
            return
        x = self._read(voice.data, voice.pos, voice.rate, n, loop=False)
        if voice.fade_step:
            x *= np.maximum(voice.fade - voice.fade_step * self._count[:n], 0.0)
            voice.fade -= voice.fade_step * n
        out[:n, 0] += voice.left * x
        out[:n, 1] += voice.right * x
        voice.pos += voice.rate * n

    def _mix_hum(self, hum: _Hum, level: Level, out: np.ndarray) -> None:
        n = len(out)
        k = 1.0 - math.exp(-n / (0.05 * RATE))
        gain = hum.gain + (hum.volume * min(1.0, max(0.0, level.gain)) - hum.gain) * k
        pitch = hum.pitch + (min(4.0, max(0.25, level.pitch)) - hum.pitch) * k
        pan = hum.pan + (min(1.0, max(-1.0, level.pan)) - hum.pan) * k
        if gain > 1e-5 or hum.gain > 1e-5:
            x = self._read(hum.data, hum.pos, pitch, n, loop=True)
            x *= hum.gain + (gain - hum.gain) * self._ramp[:n] * (MAX_BLOCK / n)
            if pan == 0.0 and hum.pan == 0.0:
                out += x[:, None]
            else:
                ramp = self._ramp[:n] * (MAX_BLOCK / n)
                for channel, a, b in zip((0, 1), _sides(hum.pan), _sides(pan), strict=True):
                    out[:, channel] += x * (a + (b - a) * ramp)
        hum.pos = (hum.pos + pitch * n) % len(hum.data)
        hum.gain, hum.pitch, hum.pan = gain, pitch, pan

    def _finish(self, out: np.ndarray) -> None:
        """Volume, limiter, and a last safety that makes CEILING a promise."""
        n = len(out)
        ramp = self._ramp[:n] * (MAX_BLOCK / n)
        target = 0.0 if self.muted else min(1.0, max(0.0, self.volume))
        master = self._master + (target - self._master) * (
            1.0 - math.exp(-n / (VOLUME_TIME * RATE))
        )
        out *= (self._master + (master - self._master) * ramp)[:, None]
        self._master = master

        peak = float(np.abs(out).max(initial=0.0))
        if not math.isfinite(peak):
            out[:] = 0.0
            return
        wanted = min(1.0, KNEE / peak) if peak > 0.0 else 1.0
        before = self.reduction
        if wanted < before:  # quickly down
            self.reduction = wanted
            fast = np.minimum(self._count[:n] / 48.0, 1.0)
            out *= (before + (wanted - before) * fast)[:, None]
        else:  # slowly up
            self.reduction = before + (wanted - before) * (1.0 - math.exp(-n / (RELEASE * RATE)))
            out *= (before + (self.reduction - before) * ramp)[:, None]
        loud = np.abs(out) > KNEE
        if loud.any():
            x, room = out[loud], CEILING - KNEE
            out[loud] = np.sign(x) * (KNEE + room * np.tanh((np.abs(x) - KNEE) / room))
