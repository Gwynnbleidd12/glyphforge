"""Shows the source of the scene and lights up the part that is running.

A comment ``# @mark flinch`` names the code under it: when the scene emits ``flinch``, that
block lights up and the panel glides to it. ``# @mark beat quiet`` is for things that happen
all the time; they only get attention while nothing else does.
"""

from __future__ import annotations

import io
import keyword
import math
import re
import tokenize
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from glyphforge.core.config import DT
from glyphforge.core.frame import Frame
from glyphforge.core.grid import Rect, Viewport
from glyphforge.glyphs.atlas import GlyphAtlas
from glyphforge.gpu.renderer import Layer
from glyphforge.react.springs import Spring
from glyphforge.record.recording import scene_files

HOLD = 1.3  # seconds a block stays lit at least
CALM = 2.5  # seconds without news before a quiet block may light up
STALE = 2.0  # seconds after which a waiting block is forgotten
SLIDE = 1.1  # Hz, how fast the panel glides
FAR = 30  # lines; longer ways start this close to the goal
LIT_RISE, LIT_FALL = 0.06, 0.5  # seconds until a block is lit, and dark again
DIM = 0.30  # brightness of code that does not run
BLOCK_AT = 0.22  # where a lit block starts, as a share of the panel height
FADE_TOP, FADE_BOTTOM = 2.0, 5.0  # lines

PLAIN, KEYWORD, STRING, COMMENT, NUMBER, NAME = range(6)
_MARK = re.compile(r"^(\s*)#\s*@mark\s+(\w+)(\s+quiet)?\s*$")


@dataclass(frozen=True)
class Block:
    """Lines ``first`` to ``last`` (inclusive) of a listing."""

    first: int
    last: int
    quiet: bool = False
    file: str = ""


class Listing:
    """All source files of a scene, one after the other, without the mark comments."""

    def __init__(self, files: list[tuple[str, str]]) -> None:
        self.lines: list[str] = []
        self.kinds: list[bytes] = []  # what every character is, one byte each
        self.files: list[tuple[int, str]] = []  # (first line, name)
        self.blocks: dict[str, Block] = {}
        for name, text in files:
            self._add(name, text.replace("\r\n", "\n").expandtabs(4))

    @classmethod
    def read(cls, scene: Path) -> Listing:
        """The files of a scene. Empty ones are left out."""
        files = [(p.name, p.read_text(encoding="utf-8")) for p in scene_files(scene)]
        return cls([(name, text) for name, text in files if text.count("\n") > 1])

    def file_at(self, line: int) -> str:
        """Name of the file a line belongs to."""
        name = self.files[0][1] if self.files else ""
        for first, other in self.files:
            if first <= line:
                name = other
        return name

    def _add(self, name: str, text: str) -> None:
        source = text.split("\n")
        kinds = _classify(text, source)
        if self.lines:
            for _ in range(2):
                self.lines.append("")
                self.kinds.append(b"")
        self.files.append((len(self.lines), name))
        marks = []
        for i, line in enumerate(source):
            if found := _MARK.match(line):
                marks.append((len(self.lines), len(found[1]), found[2], bool(found[3])))
            else:
                self.lines.append(line)
                self.kinds.append(kinds[i])
        starts = {first for first, *_ in marks}
        for first, indent, mark, quiet in marks:
            last = self._end(first, indent, starts)
            self.blocks.setdefault(mark, Block(first, last, quiet, name))

    def _end(self, first: int, indent: int, starts: set[int]) -> int:
        """Last line of the block: a whole ``def`` or ``if``, or lines up to a gap."""

        def depth(i: int) -> int:
            return len(self.lines[i]) - len(self.lines[i].lstrip())

        head = first
        while head < len(self.lines) and self.lines[head].lstrip().startswith("@"):
            head += 1
        body = head + 1 < len(self.lines) and depth(head + 1) > indent
        last = head
        for i in range(head + 1, len(self.lines)):
            if not self.lines[i].strip():
                if body:
                    continue
                break
            if depth(i) <= indent and (body or depth(i) < indent):
                # A closing bracket still belongs to the line that opened it.
                if self.lines[i].lstrip()[0] in ")]}" and depth(i) == indent:
                    last = i
                break
            if i in starts and not body:
                break
            last = i
        return min(last, len(self.lines) - 1)


def _classify(text: str, source: list[str]) -> list[bytes]:
    """The kind of every character, line by line."""
    out = [bytearray(len(line)) for line in source]
    after_def = False
    try:
        for token in tokenize.generate_tokens(io.StringIO(text).readline):
            kind = PLAIN
            if token.type == tokenize.COMMENT:
                kind = COMMENT
            elif token.type == tokenize.NUMBER:
                kind = NUMBER
            elif token.type == tokenize.STRING or tokenize.tok_name[token.type].startswith("FS"):
                kind = STRING
            elif token.type == tokenize.NAME:
                kind = NAME if after_def else KEYWORD if keyword.iskeyword(token.string) else PLAIN
            after_def = token.type == tokenize.NAME and token.string in ("def", "class")
            if kind == PLAIN:
                continue
            (row, col), (end_row, end_col) = token.start, token.end
            for i in range(row - 1, min(end_row, len(out))):
                a = col if i == row - 1 else 0
                b = end_col if i == end_row - 1 else len(out[i])
                out[i][a:b] = bytes([kind]) * len(out[i][a:b])
    except (tokenize.TokenError, SyntaxError):
        pass  # plain text is still readable
    return [bytes(line) for line in out]


class Focus:
    """Decides which block is lit, slowly enough for people to follow."""

    def __init__(self, blocks: dict[str, Block]) -> None:
        self.blocks = blocks
        self.current: str | None = None
        self._shown = 0.0  # seconds since it was lit
        self._calm = CALM  # seconds since the last news about it, or about anything loud
        self._next: str | None = None
        self._waited = 0.0

    def hear(self, name: str) -> None:
        """Something happened."""
        block = self.blocks.get(name)
        if block is None:
            return
        if name == self.current:
            self._calm = 0.0
        elif self.current is None or self._ready(block):
            self.current, self._shown, self._calm, self._next = name, 0.0, 0.0, None
        elif not block.quiet:
            self._next, self._waited = name, 0.0

    def step(self, dt: float) -> None:
        """Advance one tick."""
        self._shown += dt
        self._calm += dt
        self._waited += dt
        if self._next is not None:
            if self._waited > STALE:
                self._next = None
            elif self._shown >= HOLD:
                name, self._next = self._next, None
                self.hear(name)

    @property
    def lit(self) -> bool:
        """False once the block has been shown and nothing new happened to it."""
        return self.current is not None and self._calm < HOLD

    def _ready(self, block: Block) -> bool:
        if self._shown < HOLD:
            return False
        quiet_now = self.current is not None and self.blocks[self.current].quiet
        return not block.quiet or quiet_now or self._calm >= CALM


class CodePanel:
    """Steps with the simulation, so a replay shows the same code at the same moment."""

    def __init__(self, listing: Listing) -> None:
        self.listing = listing
        self.focus = Focus(listing.blocks)
        self.scroll = Spring(SLIDE, 1.0)  # first visible row
        self._goal: str | None = None
        self._cols = self._rows = 0
        self._glyph: np.ndarray | None = None  # (rows, cols) uint16, the whole listing
        self._kind = np.zeros((0, 0), np.uint8)
        self._first = np.zeros(1, np.int32)  # display row where every line starts
        self._light = np.zeros(0, np.float32)

    @property
    def title(self) -> str:
        """Name of the file that is shown."""
        if self.focus.current is not None:
            return self.listing.blocks[self.focus.current].file
        return self.listing.file_at(0)

    def fit(self, cols: int, rows: int, atlas: GlyphAtlas) -> None:
        """Lay the text out for a panel of this many cells."""
        if (cols, rows) == (self._cols, self._rows):
            return
        self._cols, self._rows = cols, rows
        texts, kinds, first = [], [], []
        for line, kind in zip(self.listing.lines, self.listing.kinds, strict=True):
            first.append(len(texts))
            for piece, piece_kind in _wrap(line, kind, cols - 3):
                texts.append((" " + piece).ljust(cols))
                kinds.append((b"\0" + piece_kind).ljust(cols, b"\0"))
        self._first = np.array([*first, len(texts)], np.int32)
        self._glyph = atlas.encode("".join(texts)).reshape(-1, cols)
        self._kind = np.frombuffer(b"".join(kinds), np.uint8).reshape(-1, cols)
        self._light = np.zeros(len(texts), np.float32)
        self._goal = None
        if self.focus.current is not None:
            self.scroll.snap(self._place(self.focus.current))

    def hear(self, name: str, _data: dict) -> None:
        """An event of the scene."""
        self.focus.hear(name)

    def step(self) -> None:
        """Advance one tick."""
        self.focus.step(DT)
        name = self.focus.current
        if self._glyph is None:
            return
        if name is not None and name != self._goal:
            goal = self._place(name)
            way = goal - self.scroll.value
            if abs(way) > FAR:
                self.scroll.snap(goal - math.copysign(FAR, way))
            self.scroll.target = goal
            self._goal = name
        self.scroll.step(DT)
        target = np.zeros_like(self._light)
        if name is not None and self.focus.lit:
            target[slice(*self._span(name))] = 1.0
        pace = np.where(target > self._light, DT / LIT_RISE, DT / LIT_FALL).astype(np.float32)
        self._light += (target - self._light) * np.minimum(pace, 1.0)

    def layer(
        self, view: Viewport, area: Rect, atlas: GlyphAtlas, colors: dict, bg, alpha: float
    ) -> Layer:
        """The visible part of the text. Moves by pixels, not by lines."""
        w, h = atlas.cell
        cols, rows = max(8, area.w // w), max(1, area.h // h)
        self.fit(cols, rows, atlas)
        scroll = self.scroll.at(alpha)
        top = math.floor(scroll)
        shown = np.arange(top, top + rows + 2)
        inside = (shown >= 0) & (shown < len(self._glyph))
        index = np.where(inside, shown, 0)
        glyph = np.where(inside[:, None], self._glyph[index], 0).astype(np.uint16)
        tones = np.stack(
            [colors[n] for n in ("plain", "accent", "soft", "comment", "soft", "plain")]
        ).astype(np.float32)
        place = shown - scroll
        edge = np.clip(np.minimum((place + 1.0) / FADE_TOP, (rows - place) / FADE_BOTTOM), 0.0, 1.0)
        light = (DIM + (1.0 - DIM) * self._light[index]) * (0.15 + 0.85 * edge)
        fg = tones[self._kind[index]] * light[:, None, None].astype(np.float32)
        corner = (area.x + (area.w - cols * w) // 2, area.y - round((scroll - top) * h))
        inner = Viewport(view.width, view.height, atlas.cell, (len(shown), cols), corner)
        return Layer(Frame(glyph, fg, bg), inner, atlas, area)

    def _span(self, name: str) -> tuple[int, int]:
        block = self.listing.blocks[name]
        return int(self._first[block.first]), int(self._first[block.last + 1])

    def _place(self, name: str) -> float:
        """The scroll position that shows a block well."""
        start, end = self._span(name)
        room = max(0, self._rows - int(FADE_BOTTOM) - (end - start))
        return float(max(0, start - min(round(BLOCK_AT * self._rows), max(1, room))))


def _wrap(line: str, kind: bytes, width: int) -> list[tuple[str, bytes]]:
    """Break a long line at spaces; the rest is indented a little more."""
    out = []
    indent = len(line) - len(line.lstrip())
    lead = min(indent + 4, width // 2)
    while len(line) > width:
        cut = line.rfind(" ", lead + 1, width + 1)
        cut = width if cut <= lead else cut
        out.append((line[:cut], kind[:cut]))
        skip = cut + (cut < len(line) and line[cut] == " ")
        line, kind = " " * lead + line[skip:], bytes(lead) + kind[skip:]
    return [*out, (line, kind)]
