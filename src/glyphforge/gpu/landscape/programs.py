"""Compiles the shaders of a landscape and sets their uniforms."""

from __future__ import annotations

from collections.abc import Mapping
from importlib.resources import files

import moderngl
import numpy as np

VERSION = "#version 330\n"


def source(name: str) -> str:
    """Text of ``shaders/landscape/<name>``; the full-screen triangle is shared by all passes."""
    folder = files("glyphforge.gpu") / "shaders"
    if name != "screen.vert":
        folder = folder / "landscape"
    return (folder / name).read_text(encoding="utf-8")


def join(*parts: tuple[str, str]) -> str:
    """One shader from (name, text) parts. Error messages count lines from each part's start;
    the comment tells which part it was."""
    pieces = (f"// --- {name}\n#line 1 {i}\n{text}\n" for i, (name, text) in enumerate(parts))
    return VERSION + "".join(pieces)


class Programs:
    """Compiled programs, kept by their text, so that a hot reload which did not touch the
    shaders costs nothing."""

    def __init__(self, ctx: moderngl.Context) -> None:
        self._ctx = ctx
        self._kept: dict[tuple[str, str], moderngl.Program] = {}

    def get(self, vertex: str, fragment: str) -> moderngl.Program:
        """Compile, or return the same program as before. Raises ``moderngl.Error``."""
        key = (vertex, fragment)
        if key not in self._kept:
            self._kept[key] = self._ctx.program(vertex_shader=vertex, fragment_shader=fragment)
        return self._kept[key]

    def release(self) -> None:
        for program in self._kept.values():
            program.release()
        self._kept = {}


def assign(program: moderngl.Program, values: Mapping[str, object]) -> None:
    """Set the uniforms that the program really uses; drivers remove the others."""
    for name, value in values.items():
        uniform = program.get(name, None)
        if not isinstance(uniform, moderngl.Uniform):
            continue
        if isinstance(value, (int, float, np.integer, np.floating)):
            uniform.value = value
            continue
        whole = name in ("u_marks",)
        flat = np.asarray(value, np.int32 if whole else np.float32).ravel()
        need = uniform.dimension * uniform.array_length
        if flat.size < need:
            raise ValueError(f"{name} needs {need} numbers, got {flat.size}")
        uniform.write(flat[:need].tobytes())  # unused ends of arrays are cut off by drivers
