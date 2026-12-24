"""Turn a Python file into a Scene class."""

from __future__ import annotations

import importlib
import sys
import traceback
from importlib.machinery import FileFinder, ModuleSpec, SourceFileLoader
from pathlib import Path
from types import CodeType, ModuleType

from glyphforge.scene.scene import Scene

_PACKAGE = "glyphforge_user_scene"


class SceneLoadError(Exception):
    """The scene file could not be used. The message is ready to show to the author."""


class _FreshLoader(SourceFileLoader):
    """Always compiles the source: a cached .pyc can hide an edit made in the same second."""

    def get_code(self, fullname: str) -> CodeType:
        return self.source_to_code(self.get_data(self.path), self.path)


class _SceneFinder:
    """Finds the files next to the scene, so ``from .body import Body`` works."""

    @staticmethod
    def find_spec(name: str, path: object = None, target: object = None) -> ModuleSpec | None:
        if not name.startswith(_PACKAGE + ".") or not path:
            return None
        return FileFinder(next(iter(path)), (_FreshLoader, [".py"])).find_spec(name)


def _own_modules() -> dict[str, ModuleType]:
    return {
        name: module
        for name, module in sys.modules.items()
        if name == _PACKAGE or name.startswith(_PACKAGE + ".")
    }


def load_scene_class(path: str | Path) -> type[Scene]:
    """Run the file and return the last Scene subclass defined in it.

    The file's folder acts as a package, so a big scene can be split into several files with
    relative imports. All of them are read again on every call. If anything fails, the
    modules of the previous load stay in place.
    """
    path = Path(path).resolve()
    if not path.is_file():
        raise SceneLoadError(f"no such scene file: {path}")
    if _SceneFinder not in sys.meta_path:
        sys.meta_path.insert(0, _SceneFinder)

    previous = _own_modules()
    for name in previous:
        del sys.modules[name]
    package = ModuleType(_PACKAGE)
    package.__path__ = [str(path.parent)]
    sys.modules[_PACKAGE] = package
    name = f"{_PACKAGE}.{path.stem}"
    try:
        module = importlib.import_module(name)
        found = [
            value
            for value in vars(module).values()
            if isinstance(value, type) and issubclass(value, Scene) and value.__module__ == name
        ]
        if not found:
            raise SceneLoadError(f"no Scene subclass in {path.name}")
    except BaseException as error:
        for leftover in _own_modules():
            del sys.modules[leftover]
        sys.modules.update(previous)
        if isinstance(error, (SceneLoadError, KeyboardInterrupt)):
            raise
        raise SceneLoadError(traceback.format_exc()) from error
    return found[-1]
