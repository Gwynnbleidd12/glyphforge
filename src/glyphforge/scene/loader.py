"""Turn a Python file into a Scene class."""

from __future__ import annotations

import sys
import traceback
from pathlib import Path
from types import ModuleType

from glyphforge.scene.scene import Scene

_MODULE = "glyphforge_user_scene"


class SceneLoadError(Exception):
    """The scene file could not be used. The message is ready to show to the author."""


def load_scene_class(path: str | Path) -> type[Scene]:
    """Run the file and return the last Scene subclass defined in it.

    The source is compiled directly, never from a cached .pyc, so quick edits always count.
    """
    path = Path(path).resolve()
    try:
        source = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise SceneLoadError(f"cannot read {path}: {error}") from error
    module = ModuleType(_MODULE)
    module.__file__ = str(path)
    previous = sys.modules.get(_MODULE)
    sys.modules[_MODULE] = module  # dataclasses and pickling look modules up by name
    try:
        exec(compile(source, str(path), "exec"), module.__dict__)
        found = [
            value
            for value in vars(module).values()
            if isinstance(value, type) and issubclass(value, Scene) and value.__module__ == _MODULE
        ]
        if not found:
            raise SceneLoadError(f"no Scene subclass in {path.name}")
    except BaseException as error:
        if previous is None:
            del sys.modules[_MODULE]
        else:
            sys.modules[_MODULE] = previous
        if isinstance(error, (SceneLoadError, KeyboardInterrupt)):
            raise
        raise SceneLoadError(traceback.format_exc()) from error
    return found[-1]
