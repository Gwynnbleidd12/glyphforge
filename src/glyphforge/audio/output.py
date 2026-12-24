"""The sound card. Without one, or without ``sounddevice``, everything stays silent."""

from __future__ import annotations

import sys

import numpy as np

from glyphforge.audio.mixer import Mixer
from glyphforge.audio.synth import RATE

BLOCK = 256  # samples asked for at a time, 5.3 ms


class Output:
    """Plays a mixer until closed."""

    def __init__(self, mixer: Mixer) -> None:
        self.mixer = mixer
        self.problem: str | None = None  # why there is no sound
        self.late = 0  # times the card ran out of samples
        self._stream = None
        try:
            import sounddevice as sd
        except (ImportError, OSError) as error:
            self.problem = f"sounddevice is missing ({error}); pip install -e .[audio]"
            return
        try:
            extra = device = None
            if sys.platform == "win32":  # the default Windows API adds about 90 ms
                for api in sd.query_hostapis():
                    if "WASAPI" in api["name"] and api["default_output_device"] >= 0:
                        device = api["default_output_device"]
                        extra = sd.WasapiSettings(auto_convert=True)
            self._stream = sd.OutputStream(
                samplerate=RATE,
                blocksize=BLOCK,
                device=device,
                channels=2,
                dtype="float32",
                latency="low",
                extra_settings=extra,
                callback=self._callback,
            )
            self._stream.start()
        except Exception as error:  # no device, busy device, driver trouble
            self.close()
            self.problem = f"no audio device ({error})"

    @property
    def active(self) -> bool:
        """True while the card asks for samples."""
        return self._stream is not None and self._stream.active

    @property
    def latency(self) -> float:
        """Seconds from mixing to the speaker, as reported by the driver."""
        return float(self._stream.latency) if self._stream is not None else 0.0

    def close(self) -> None:
        """Stop playing."""
        stream, self._stream = self._stream, None
        if stream is not None:
            stream.close()

    def _callback(self, out: np.ndarray, frames: int, time, status) -> None:
        if status.output_underflow:
            self.late += 1
        try:
            self.mixer.render(out)
        except Exception as error:  # never let noise out, never raise into the driver
            out[:] = 0.0
            self.problem = f"mixer failed: {error!r}"
            self.mixer.muted = True
