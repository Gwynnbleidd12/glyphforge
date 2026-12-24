"""Connects a running scene to a mixer: events start sounds, state drives the loops."""

from __future__ import annotations

import wave
from pathlib import Path

import numpy as np

from glyphforge.audio.mixer import Mixer
from glyphforge.audio.synth import RATE
from glyphforge.core.config import TICK_RATE
from glyphforge.runtime.simulation import Simulation

SAMPLES_PER_TICK = RATE // TICK_RATE


class Director:
    """Attach it to every new simulation; it listens until the next one comes."""

    def __init__(self, mixer: Mixer) -> None:
        self.mixer = mixer
        self.simulation: Simulation | None = None

    def attach(self, simulation: Simulation) -> None:
        """Listen to this simulation from now on."""
        if self.simulation is not None:
            self.simulation.ignore(self._hear)
        old = self.simulation.scene.voices if self.simulation is not None else None
        self.simulation = simulation
        simulation.follow(self._hear)
        self.mixer.reseed(simulation.seed)  # so that a recording varies like the live sound did
        if old != simulation.scene.voices:  # a restart keeps the loops running
            self.mixer.set_loops(simulation.scene.voices)

    def follow(self, silent: bool = False) -> None:
        """Send the current levels of the loops. ``silent`` while the scene stands still."""
        scene = self.simulation.scene
        self.mixer.set_levels({} if silent else scene.voice_levels())

    def _hear(self, name: str, data: dict) -> None:
        sound = self.simulation.scene.sounds.get(name)
        if sound is not None:
            self.mixer.play(sound, data, self.simulation.grid.aspect)


def record(simulation: Simulation, seconds: float, volume: float = 1.0) -> np.ndarray:
    """Run a simulation and return its sound, ``(samples, 2) float32``.

    Every event starts exactly on its tick, and the same input always gives the same samples.
    """
    mixer = Mixer(simulation.seed, volume)
    director = Director(mixer)
    director.attach(simulation)
    director.follow()
    ticks = round(seconds * TICK_RATE)
    out = np.zeros((ticks * SAMPLES_PER_TICK, 2), np.float32)
    for i in range(ticks):
        simulation.tick()
        director.follow()
        mixer.render(out[i * SAMPLES_PER_TICK : (i + 1) * SAMPLES_PER_TICK])
    simulation.ignore(director._hear)
    return out


def write_wav(path: Path, sound: np.ndarray) -> None:
    """Save ``(samples, 2) float32`` as 16-bit stereo."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as file:
        file.setnchannels(2)
        file.setsampwidth(2)
        file.setframerate(RATE)
        file.writeframes((np.clip(sound, -1.0, 1.0) * 32767.0).astype("<i2").tobytes())
