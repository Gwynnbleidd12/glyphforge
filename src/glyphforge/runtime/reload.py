"""Rebuild the scene when its file is saved, without ever losing the running one."""

from __future__ import annotations

import threading
import traceback
from collections.abc import Callable
from pathlib import Path
from time import monotonic

from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer

from glyphforge.core.grid import Grid
from glyphforge.glyphs.atlas import GlyphAtlas
from glyphforge.input.state import InputSource, NullInput
from glyphforge.runtime.compose import Composer
from glyphforge.runtime.simulation import Simulation
from glyphforge.scene.loader import SceneLoadError, load_scene_class
from glyphforge.scene.scene import Scene


def build(
    scene_class: type[Scene],
    grid: Grid,
    source: InputSource,
    atlas: GlyphAtlas,
    seed: int | None = None,
    state: dict | None = None,
    reduced_flashing: bool = False,
) -> tuple[Simulation, Composer]:
    """Start a scene. A throwaway copy runs one tick and one frame first, so a scene that
    fails right away raises SceneLoadError here and never replaces a working one."""
    try:
        trial = Simulation(scene_class(), grid, NullInput(), seed, state)
        trial.tick()
        Composer(trial.scene, atlas).compose(trial.render(1.0), trial.scene.fx, trial.clock)
        scene = scene_class()
        return Simulation(scene, grid, source, seed, state), Composer(
            scene, atlas, reduced_flashing
        )
    except Exception as error:
        raise SceneLoadError(traceback.format_exc()) from error


def reload(
    path: Path,
    old: Simulation,
    atlas: GlyphAtlas,
    seed: int | None = None,
    reduced_flashing: bool = False,
) -> tuple[Simulation, Composer]:
    """Load the file again and carry the old scene's state over if it saves any.

    Raises SceneLoadError and leaves ``old`` untouched if anything goes wrong.
    """
    scene_class = load_scene_class(path)
    try:
        state = old.scene.save_state()
    except Exception as error:
        raise SceneLoadError(traceback.format_exc()) from error
    return build(scene_class, old.grid, old.source, atlas, seed, state, reduced_flashing)


class SceneWatcher:
    """Watches a scene from a background thread; the main loop polls :meth:`changed`.

    A scene in a package (a folder with ``__init__.py``) is watched as a whole, text files such
    as maps and shaders included.
    """

    def __init__(
        self, path: Path, settle: float = 0.1, clock: Callable[[], float] = monotonic
    ) -> None:
        self.path = path.resolve()
        self._whole_folder = (self.path.parent / "__init__.py").is_file()
        self._settle = settle  # editors write a file in several steps
        self._clock = clock
        self._lock = threading.Lock()
        self._touched: float | None = None
        handler = FileSystemEventHandler()
        handler.on_any_event = self._on_event
        # On Windows watchdog holds events back for this long; its default is a full second.
        self._observer = Observer(timeout=0.05)
        self._observer.schedule(handler, str(self.path.parent), recursive=False)

    def start(self) -> None:
        """Begin watching."""
        self._observer.start()

    def stop(self) -> None:
        """Stop the background thread."""
        self._observer.stop()
        self._observer.join(timeout=1.0)

    def changed(self) -> bool:
        """True once after the file was saved and has settled. Never blocks."""
        with self._lock:
            if self._touched is None or self._clock() - self._touched < self._settle:
                return False
            self._touched = None
            return True

    def _on_event(self, event: FileSystemEvent) -> None:
        if event.event_type not in ("modified", "created", "moved"):
            return
        # Some editors save to a temporary file and rename it over the original.
        paths = {Path(str(p)) for p in (event.src_path, event.dest_path) if p}
        if any(self._matters(p) for p in paths):
            with self._lock:
                self._touched = self._clock()

    def _matters(self, path: Path) -> bool:
        if self._whole_folder and path.suffix.lower() in (".py", ".txt", ".glsl"):
            return True
        return path.name.lower() == self.path.name.lower()
