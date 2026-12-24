"""The sounds of the game, all synthesized when they are first needed."""

from functools import cache

import numpy as np

from glyphforge.audio import Loop, Sound
from glyphforge.audio import synth as s
from glyphforge.audio.sounds import variants


@cache
def step():
    """A shoe on stone: a soft heel, a little grit."""

    def make(rng):
        heel = s.sine(s.sweep(150 * rng.uniform(0.9, 1.1), 62, 0.10, 7.0)) * s.adsr(
            0.10, 0.003, 0.02
        )
        sole = s.band(s.noise(0.07, rng), 180, 1100) * s.adsr(0.07, 0.003, 0.014)
        grit = s.band(s.noise(0.09, rng), 1800, 5200) * s.adsr(0.09, 0.012, 0.018)
        return s.add((0.0, heel), (0.004, 0.55 * sole), (0.02, 0.10 * grit))

    return Sound(variants(make, range(1, 7)), 0.42, bend=-1.5, detune=1.0)


@cache
def door():
    """A stone slab grinding in its groove, and the knock when it stops."""

    def make(rng):
        length = 0.55
        rough = 0.6 + 0.4 * s.sine(rng.uniform(17, 24), length)
        grind = s.band(s.noise(length, rng), 70, 620) * rough * s.adsr(length, 0.06, 9.0, 1.0, 0.08)
        scrape = s.band(s.noise(length, rng), 900, 2300) * rough * s.adsr(length, 0.1, 0.25)
        knock = s.sine(s.sweep(95, 41, 0.30, 6.0)) * s.adsr(0.30, 0.002, 0.07)
        dry = s.add((0.0, s.level(grind)), (0.0, 0.16 * s.level(scrape)), (0.50, 0.9 * knock))
        return s.delay(dry, 0.083, 0.35, 0.22)

    return Sound(variants(make, range(1, 4)), 0.5, bend=0.0, detune=0.8)


@cache
def seal():
    """Cold glass, ringing for a long time. The only clear tone in the game."""

    def make(rng):
        length = 2.6
        parts = [
            (0.018 * i, amount * s.sine(392.0 * ratio, length) * s.adsr(length, 0.004, fade))
            for i, (ratio, amount, fade) in enumerate(
                ((1.0, 1.0, 0.9), (1.503, 0.6, 0.75), (2.756, 0.35, 0.40), (5.404, 0.12, 0.16))
            )
        ]
        low = s.sine(98.0, length) * s.adsr(length, 0.25, 0.8)
        return s.delay(s.add((0.0, 0.5 * low), *parts), 0.19, 0.45, 0.3)

    return Sound(variants(make, (1,)), 0.42, bend=0.0, detune=0.0)


@cache
def douse():
    """A flame goes out: a small breath, a pinch of metal, and a thread of smoke."""

    def make(rng):
        puff = s.band(s.noise(0.16, rng), 250, 1500) * s.adsr(0.16, 0.012, 0.035)
        smoke = s.band(s.noise(0.7, rng), 3200, 8200) * s.adsr(0.7, 0.05, 0.16)
        pinch = s.sine(2350 * rng.uniform(0.96, 1.04), 0.12) * s.adsr(0.12, 0.002, 0.02)
        return s.add((0.0, puff), (0.03, 0.30 * s.level(smoke)), (0.0, 0.10 * pinch))

    return Sound(variants(make, range(1, 4)), 0.34, bend=0.0, detune=0.6)


@cache
def clack():
    """A stone comes down on stone: one hard knock, and it skips away."""

    def make(rng):
        parts, at, loud = [], 0.0, 1.0
        for _ in range(5):
            pitch = rng.uniform(820, 1150)
            tick = s.sine(pitch, 0.09) * s.adsr(0.09, 0.001, 0.012)
            crack = s.band(s.noise(0.09, rng), 900, 5200) * s.adsr(0.09, 0.001, 0.008)
            thud = s.sine(s.sweep(210, 95, 0.09, 6.0)) * s.adsr(0.09, 0.002, 0.025)
            parts.append((at, loud * (0.5 * tick + s.level(crack) + 0.7 * thud)))
            at += rng.uniform(0.11, 0.17) * (0.5 + 0.5 * loud)
            loud *= rng.uniform(0.38, 0.52)
        return s.delay(s.add(*parts), 0.11, 0.30, 0.2)

    return Sound(variants(make, range(1, 5)), 0.55, bend=0.0, detune=1.0)


@cache
def scrape():
    """The Still One changes its place: dry stone over grit, short, and then nothing."""

    def make(rng):
        length = rng.uniform(0.26, 0.34)
        catches = s.band(s.noise(length, rng), 14, 60)  # it sticks and slips
        rough = np.clip(0.35 + 2.2 * np.abs(catches) / np.abs(catches).max(), 0.0, 1.6)
        grit = s.band(s.noise(length, rng), 700, 3600) * rough
        body = s.band(s.noise(length, rng), 110, 420) * rough
        dry = s.level(grit) + 0.7 * s.level(body)
        return dry * s.adsr(length, 0.03, 9.0, 1.0, 0.06)

    return Sound(variants(make, range(1, 6)), 0.5, bend=0.0, detune=1.5)


@cache
def rattle():
    """The warning: small stones tremble, faster and faster."""

    def make(rng):
        parts, at, gap = [], 0.0, 0.085
        while at < 0.85:
            size = 0.012 + 0.006 * rng.random()
            tick = s.band(s.noise(0.04, rng), 1300, 6000) * s.adsr(0.04, 0.001, size)
            parts.append((at, (0.45 + 0.65 * at) * tick))
            at, gap = at + gap * rng.uniform(0.7, 1.3), max(0.028, gap * 0.90)
        return s.add(*parts)

    return Sound(variants(make, range(1, 4)), 0.55, bend=0.0, detune=0.5)


@cache
def hum():
    """The Eye: a throat that never stops for air. Close to a voice, but not one."""
    length = 12.0
    t = s.time(length)

    def whole(freq):
        return round(freq * length) / length

    drift = 0.12 * np.sin(2 * np.pi * whole(0.25) * t) + 0.05 * np.sin(2 * np.pi * whole(0.92) * t)
    phase = 2 * np.pi * whole(58.0) * t + drift * 6.0
    folds = sum(np.sin(k * phase) / k**0.8 for k in range(1, 13))
    folds = folds + 0.5 * np.sin(2 * np.pi * whole(87.3) * t)
    mouth = s.band(folds, 40, 170) + 1.6 * s.band(folds, 330, 520, 3)
    beat = 1.0 + 0.30 * np.sin(2 * np.pi * whole(3.1) * t) * np.sin(2 * np.pi * whole(0.17) * t)
    air = s.band(s.noise(length, np.random.default_rng(21)), 300, 900)
    return Loop(s.level(s.saturate(s.level(mouth * beat + 0.5 * air), 1.6)), 0.36)


@cache
def stare():
    """What joins the hum while it is watching you: thin, dry and trembling."""
    length = 6.0
    t = s.time(length)
    air = s.band(s.noise(length, np.random.default_rng(22)), 1500, 3400)
    tremble = 0.55 + 0.45 * np.sin(2 * np.pi * 13.0 * t)
    whine = np.sin(2 * np.pi * 932.0 * t) + np.sin(2 * np.pi * 939.5 * t)
    return Loop(s.level(s.level(air) * tremble + 0.22 * whine), 0.16)
