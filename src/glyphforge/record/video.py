"""Sends raw pictures to ffmpeg."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

QUALITY = {  # name -> (crf, preset, audio bitrate); a lower crf is better and bigger
    "normal": ("18", "medium", "192k"),
    "high": ("12", "slow", "320k"),
}


class VideoError(OSError):
    """The video could not be written."""


class VideoWriter:
    """Writes one MP4 (H.264, yuv420p). Use it in a ``with`` block.

    The file appears only when everything worked; a failed export leaves nothing behind.
    """

    def __init__(
        self,
        path: Path,
        source: tuple[int, int],
        size: tuple[int, int],
        fps: int,
        quality: str = "normal",
        audio: Path | None = None,
    ) -> None:
        program = shutil.which("ffmpeg")
        if program is None:
            raise VideoError("ffmpeg is not on PATH; it is needed for export")
        crf, preset, bitrate = QUALITY[quality]
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._part = self.path.with_name(self.path.stem + ".part.mp4")
        steps = ["vflip"]  # OpenGL counts rows from the bottom
        if (source[0] // 2 * 2, source[1] // 2 * 2) == size:
            steps.append(f"crop={size[0]}:{size[1]}:0:0")
        else:
            steps.append(f"scale={size[0]}:{size[1]}:flags=area")
        steps.append("scale=out_color_matrix=bt709:out_range=tv,format=yuv420p")
        command = [program, "-hide_banner", "-loglevel", "error", "-y"]
        command += ["-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{source[0]}x{source[1]}"]
        command += ["-r", str(fps), "-i", "-"]
        if audio is not None:
            command += ["-i", str(audio), "-c:a", "aac", "-b:a", bitrate]
        command += ["-vf", ",".join(steps), "-c:v", "libx264", "-preset", preset, "-crf", crf]
        command += ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709"]
        command += ["-color_range", "tv", "-movflags", "+faststart", str(self._part)]
        self._log = tempfile.TemporaryFile()  # a pipe could fill up and block both sides
        self._process = subprocess.Popen(
            command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=self._log
        )

    def write(self, pixels: bytes) -> None:
        """Add one picture: rows from the bottom up, 3 bytes per pixel."""
        try:
            self._process.stdin.write(pixels)
        except OSError:
            raise VideoError(f"ffmpeg stopped: {self._message()}") from None

    def __enter__(self) -> VideoWriter:
        return self

    def __exit__(self, kind: object, *_: object) -> None:
        try:
            if kind is not None:
                self._process.kill()
            try:
                self._process.stdin.close()
            except OSError:
                pass  # it is gone already; the exit code tells
            failed = self._process.wait() != 0
            if kind is None and failed:
                raise VideoError(f"ffmpeg failed: {self._message()}")
            if kind is None:
                self._part.replace(self.path)
        finally:
            self._log.close()
            self._part.unlink(missing_ok=True)

    def _message(self) -> str:
        self._process.wait(timeout=10)
        self._log.seek(0)
        return self._log.read().decode(errors="replace").strip()[-600:] or "no message"
