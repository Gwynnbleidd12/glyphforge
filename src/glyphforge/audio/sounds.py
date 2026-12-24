"""Ready-made sounds. Each is rendered once and kept, in a few variants."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from functools import cache

import numpy as np

from glyphforge.audio import synth as s


@dataclass(frozen=True, eq=False)
class Sound:
    """Plays once per event.

    Event data shapes it: ``strength`` 0..1 sets the volume and bends the pitch, ``pos`` sets
    the side it comes from. A random variant and a tiny detune keep repeats from sounding
    like a machine.
    """

    variants: tuple[np.ndarray, ...]  # each (samples,) float32
    volume: float = 0.5
    bend: float = -3.0  # semitones added at strength 1
    detune: float = 0.6  # semitones, random


@dataclass(frozen=True, eq=False)
class Loop:
    """Never ends. The scene drives its volume and pitch from ``voice_levels``."""

    data: np.ndarray  # (samples,) float32, end fits start
    volume: float = 0.5


@dataclass(frozen=True)
class Cut:
    """Not a sound: everything that is playing falls silent within ``seconds``."""

    seconds: float = 0.05


_Make = Callable[[np.random.Generator], np.ndarray]


def variants(make: _Make, seeds: Iterable[int] = (1, 2, 3, 4)) -> tuple[np.ndarray, ...]:
    """Call ``make(rng)`` once per seed; every take is equally loud and starts without a click."""
    takes = [s.soft_ends(s.level(make(np.random.default_rng(seed)))) for seed in seeds]
    return tuple(x / np.abs(x).max() for x in takes)


@cache
def heart(volume: float = 0.5) -> Sound:
    """Lub-dub, felt more than heard."""

    def make(rng: np.random.Generator) -> np.ndarray:
        def thump(high: float, low: float, length: float) -> np.ndarray:
            body = s.sine(s.sweep(high, low, length, 9.0)) * s.adsr(length, 0.006, length / 4)
            # Small speakers cannot play 45 Hz; some overtones let them suggest it.
            return s.band(s.saturate(body, 2.5), 30.0, 420.0)

        k = rng.uniform(0.96, 1.04)
        return s.add((0.0, thump(120 * k, 46, 0.24)), (0.21 * k, 0.7 * thump(140 * k, 56, 0.18)))

    return Sound(variants(make), volume, bend=2.0, detune=0.2)


@cache
def wet_tick(volume: float = 0.25) -> Sound:
    """A moist little click, like an eyelid."""

    def make(rng: np.random.Generator) -> np.ndarray:
        def drop(freq: float) -> np.ndarray:
            return s.sine(s.sweep(freq * 0.6, freq, 0.03, 3.0)) * s.adsr(0.03, 0.002, 0.007)

        click = s.band(s.noise(0.05, rng), 900, 4200) * s.adsr(0.05, 0.002, 0.010)
        parts = [(0.0, 0.8 * click)]
        parts += [(rng.uniform(0.004, 0.06), 0.35 * drop(rng.uniform(900, 2300))) for _ in "123"]
        return s.add(*parts)

    return Sound(variants(make), volume, bend=-2.0, detune=1.5)


@cache
def flesh(volume: float = 0.6) -> Sound:
    """Something soft was hit: a dull thud with a squelch in it."""

    def make(rng: np.random.Generator) -> np.ndarray:
        thud = s.sine(s.sweep(190, 58, 0.22, 7.0)) * s.adsr(0.22, 0.002, 0.05)
        slap = s.band(s.noise(0.08, rng), 250, 1500) * s.adsr(0.08, 0.001, 0.014)
        squelch = np.zeros(1, np.float32)
        for i in range(5):  # wet bubbles, each a short rising chirp
            top = rng.uniform(380, 900)
            chirp = s.sine(s.sweep(top * 0.5, top, 0.045, 2.0)) * s.adsr(0.045, 0.008, 0.012)
            squelch = s.add((0.0, squelch), (0.02 + 0.028 * i * rng.uniform(0.7, 1.3), chirp))
        return s.saturate(s.add((0.0, thud), (0.0, 0.9 * slap), (0.0, 0.28 * squelch)), 1.6)

    return Sound(variants(make), volume, bend=-5.0, detune=1.0)


@cache
def gasp(volume: float = 0.3) -> Sound:
    """Air pulled in suddenly."""

    def make(rng: np.random.Generator) -> np.ndarray:
        length = 0.42
        air = s.band(s.noise(length, rng), 700 * rng.uniform(0.9, 1.1), 3200)
        return air * np.linspace(0.1, 1.0, len(air)) ** 1.5 * s.adsr(length, 0.05, 9.0, 1.0, 0.07)

    return Sound(variants(make), volume, bend=2.0, detune=1.0)


@cache
def growl(volume: float = 0.6) -> Sound:
    """A short distorted snarl, low in the throat."""

    def make(rng: np.random.Generator) -> np.ndarray:
        length, base = 0.55, rng.uniform(43, 50)
        rough = 1.0 + 0.6 * s.sine(rng.uniform(23, 31), length)
        throat = s.saturate(s.saw(base, length) * rough, 5.0)
        return s.band(throat, 40, 620) * s.adsr(length, 0.012, 0.16)

    return Sound(variants(make), volume, bend=-3.0, detune=1.0)


@cache
def flap(volume: float = 0.4) -> Sound:
    """A wet lid snapping back."""

    def make(rng: np.random.Generator) -> np.ndarray:
        slap = s.band(s.noise(0.05, rng), 300, 2600) * s.adsr(0.05, 0.001, 0.009)
        body = s.sine(s.sweep(320, 110, 0.09, 6.0)) * s.adsr(0.09, 0.001, 0.02)
        hit = s.add((0.0, slap), (0.0, 0.7 * body))
        return s.add((0.0, hit), (0.075, 0.45 * hit), (0.135, 0.2 * hit))

    return Sound(variants(make), volume, bend=-4.0, detune=1.0)


def _whole(freq: float, seconds: float) -> float:
    """The closest frequency that fits a whole number of times, so that a loop is seamless."""
    return max(1, round(freq * seconds)) / seconds


@cache
def drone(volume: float = 0.3) -> Loop:
    """A dark, slowly beating chord far below."""
    length = 16.0
    t = s.time(length)
    out = np.zeros(len(t))
    for freq, amount in ((36.7, 0.8), (55.0, 1.0), (55.3, 0.8), (82.4, 0.45), (110.6, 0.22)):
        slow = 1.0 + 0.35 * np.sin(2 * np.pi * _whole(freq / 500.0, length) * t + freq)
        out += amount * slow * np.sin(2 * np.pi * _whole(freq, length) * t)
    air = s.band(s.noise(length, np.random.default_rng(9)), 60, 260)
    return Loop(s.level(s.saturate(s.level(out + 1.2 * air), 1.8)), volume)


@cache
def breath(volume: float = 0.2) -> Loop:
    """Steady air. Move its volume up and down to make it breathe."""
    air = s.band(s.noise(6.0, np.random.default_rng(10)), 260, 1100, order=1)
    return Loop(s.level(air), volume)


@cache
def fury(volume: float = 0.26) -> Loop:
    """A distorted low roar."""
    length = 8.0
    t = s.time(length)
    rough = 1.0 + 0.5 * np.sin(2 * np.pi * _whole(27.0, length) * t)
    low = s.saw(_whole(41.2, length), length) + s.saw(_whole(41.7, length), length)
    return Loop(s.level(s.band(s.saturate(0.7 * low * rough, 6.0), 30, 480)), volume)
