"""Building blocks for sounds. Every signal is mono, ``(samples,) float32``, about -1..1.

Everything here runs before playing starts, so clarity matters more than speed. Filters work
on the whole signal at once (FFT) and add no delay.
"""

from __future__ import annotations

import numpy as np

RATE = 48000  # samples per second, everywhere


def _f32(x: np.ndarray) -> np.ndarray:
    return np.asarray(x, np.float32)


def time(seconds: float) -> np.ndarray:
    """Seconds since the start, for every sample."""
    return np.arange(round(seconds * RATE)) / RATE


def sweep(start: float, end: float, seconds: float, curve: float = 5.0) -> np.ndarray:
    """A frequency in Hz falling or rising from ``start`` to ``end``, fast at first."""
    return end + (start - end) * np.exp(-curve * time(seconds) / seconds)


def sine(freq: float | np.ndarray, seconds: float | None = None) -> np.ndarray:
    """A sine; ``freq`` in Hz is a number, or one value per sample."""
    if seconds is not None:
        return _f32(np.sin(2.0 * np.pi * freq * time(seconds)))
    return _f32(np.sin(2.0 * np.pi * np.cumsum(freq) / RATE))


def saw(freq: float, seconds: float) -> np.ndarray:
    """A plain saw wave. Meant for low notes: above a few hundred Hz it would alias."""
    return _f32(2.0 * np.mod(freq * time(seconds), 1.0) - 1.0)


def noise(seconds: float, rng: np.random.Generator) -> np.ndarray:
    """White noise."""
    return _f32(rng.uniform(-1.0, 1.0, round(seconds * RATE)))


def adsr(
    seconds: float, attack: float, decay: float, sustain: float = 0.0, release: float = 0.02
) -> np.ndarray:
    """An envelope 0..1. ``decay`` is the time to lose 63 % of the way to ``sustain``."""
    t = time(seconds)
    fall = sustain + (1.0 - sustain) * np.exp(-np.maximum(t - attack, 0.0) / max(decay, 1e-6))
    rise = np.minimum(t / max(attack, 1.0 / RATE), 1.0)
    end = np.minimum((seconds - t) / max(release, 1.0 / RATE), 1.0)
    return _f32(rise * fall * np.clip(end, 0.0, 1.0))


def band(x: np.ndarray, low: float = 0.0, high: float = RATE / 2, order: float = 2) -> np.ndarray:
    """Keep the frequencies between ``low`` and ``high``. Treats ``x`` as a loop."""
    f = np.fft.rfftfreq(len(x), 1.0 / RATE)
    keep = 1.0 / (1.0 + (f / high) ** (2 * order))
    if low > 0.0:
        keep = keep * (1.0 - 1.0 / (1.0 + (f / low) ** (2 * order)))
    return _f32(np.fft.irfft(np.fft.rfft(x) * keep, len(x)))


def delay(x: np.ndarray, seconds: float, feedback: float = 0.4, wet: float = 0.35) -> np.ndarray:
    """Echoes, getting quieter. The result is longer than ``x``."""
    step, repeats = round(seconds * RATE), 1
    while feedback**repeats > 0.02 and repeats < 24:
        repeats += 1
    out = np.zeros(len(x) + step * repeats, np.float32)
    out[: len(x)] = x
    for i in range(1, repeats + 1):
        out[step * i : step * i + len(x)] += wet * feedback ** (i - 1) * x
    return out


def saturate(x: np.ndarray, drive: float) -> np.ndarray:
    """Push into a soft ceiling: warm at 1..3, distorted above."""
    return _f32(np.tanh(drive * x) / np.tanh(drive))


def add(*parts: tuple[float, np.ndarray]) -> np.ndarray:
    """Sum of ``(start in seconds, signal)`` parts."""
    starts = [round(start * RATE) for start, _ in parts]
    ends = [s + len(x) for s, (_, x) in zip(starts, parts, strict=True)]
    out = np.zeros(max(ends), np.float32)
    for s, e, (_, x) in zip(starts, ends, parts, strict=True):
        out[s:e] += x
    return out


def level(x: np.ndarray, peak: float = 1.0) -> np.ndarray:
    """Scale so that the loudest sample is ``peak``, without a constant offset."""
    x = x - x.mean()
    return _f32(x * (peak / max(float(np.abs(x).max()), 1e-9)))


def soft_ends(x: np.ndarray, seconds: float = 0.003) -> np.ndarray:
    """Fade both ends so that a sound starts and stops without a click."""
    n = min(round(seconds * RATE), len(x) // 2)
    ramp = np.linspace(0.0, 1.0, n, dtype=np.float32)
    x = np.array(x, np.float32)
    x[:n] *= ramp
    x[len(x) - n :] *= ramp[::-1]
    return x
