"""What a scene remembers between sessions: one small JSON file in the user's data folder."""

from __future__ import annotations

import hashlib
import json
import os
import sys
import threading
from pathlib import Path
from typing import Any

_VERSION = 1


def data_folder() -> Path:
    """Where glyphforge keeps user data. ``GLYPHFORGE_DATA`` overrides it."""
    if custom := os.environ.get("GLYPHFORGE_DATA"):
        return Path(custom)
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or Path.home() / "AppData/Local"
    elif sys.platform == "darwin":
        base = Path.home() / "Library/Application Support"
    else:
        base = os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share"
    return Path(base) / "glyphforge"


class Memory:
    """The memory file of one scene.

    Writing replaces the file in one step, so a crash leaves the old memory or the new one,
    never half of one.
    """

    def __init__(self, scene_path: Path, folder: Path | None = None) -> None:
        scene_path = Path(scene_path).resolve()
        packaged = (scene_path.parent / "__init__.py").is_file()
        name = scene_path.parent.name if packaged else scene_path.stem
        # Two scenes with the same name in different folders do not share a memory.
        place = hashlib.sha256(str(scene_path).lower().encode()).hexdigest()[:8]
        self.path = (folder or data_folder() / "memory") / f"{name}-{place}.json"
        self.problem: str | None = None  # why something could not be read or written
        self._written: str | None = None
        self._lock = threading.Lock()  # one writer at a time
        self._thread: threading.Thread | None = None

    def load(self) -> dict[str, Any] | None:
        """The saved state, or None. A damaged file is set aside, not deleted."""
        try:
            text = self.path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return None
        except OSError as error:
            self.problem = str(error)
            return None
        try:
            content = json.loads(text)
            if content["version"] != _VERSION or not isinstance(content["state"], dict):
                raise ValueError("unknown format")
        except (ValueError, KeyError, TypeError) as error:
            self.set_aside(f"the file was damaged ({error}), starting fresh")
            return None
        self._written = text
        return content["state"]

    def set_aside(self, reason: str) -> None:
        """Rename an unusable file to ``.bad``, so it is neither used nor lost."""
        self.problem = reason
        try:
            self.path.replace(self.path.with_suffix(".bad"))
        except OSError as error:
            self.problem = f"{reason}; {error}"

    def save(self, state: dict[str, Any], wait: bool = False) -> None:
        """Write in the background, or before returning with ``wait``. Raises ValueError or
        TypeError if the state is not plain JSON."""
        text = json.dumps({"version": _VERSION, "state": state}, allow_nan=False)
        if self._thread is not None and self._thread.is_alive():
            if not wait:
                return  # still busy; the next save brings newer news anyway
            self._thread.join()
        if text == self._written:
            return
        if wait:
            self._write(text)
        else:
            self._thread = threading.Thread(target=self._write, args=(text,), daemon=True)
            self._thread.start()

    def forget(self) -> bool:
        """Delete the memory. True if there was any."""
        with self._lock:
            self._written = None
            try:
                self.path.unlink()
            except FileNotFoundError:
                return False
            return True

    def _write(self, text: str) -> None:
        with self._lock:
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                fresh = self.path.with_suffix(".tmp")
                fresh.write_text(text, encoding="utf-8")
                fresh.replace(self.path)
                self._written = text
            except OSError as error:
                self.problem = str(error)
