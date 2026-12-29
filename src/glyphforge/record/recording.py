"""The ``.gfrec`` format: a header line, one line per tick that changed, a last line.

A tick only stores what is different from the tick before, under short names: ``c`` cursor,
``b`` buttons, ``k`` keys down, ``s`` signals (these stay until they change), ``p`` pressed,
``r`` released, ``q`` keys pressed, ``w`` wheel, ``l`` look (these belong to one tick).
"""

from __future__ import annotations

import hashlib
import json
import threading
from dataclasses import asdict, dataclass, field
from pathlib import Path
from queue import SimpleQueue
from typing import Any

import glyphforge
from glyphforge.core.config import TICK_RATE
from glyphforge.input.state import InputSource, InputState

FORMAT = 1


class RecordingError(ValueError):
    """The file cannot be used. The message is ready to show to the user."""


def scene_files(scene: Path) -> list[Path]:
    """The scene file first, then the other files if it lives in a package."""
    scene = Path(scene).resolve()
    if not (scene.parent / "__init__.py").is_file():
        return [scene]
    others = sorted(p for p in scene.parent.glob("*.py") if p.name not in (scene.name,))
    return [scene, *others]


def scene_hash(scene: Path) -> str:
    """Changes when the code or a text file of the scene changes. Line endings do not count."""
    digest = hashlib.sha256()
    files = scene_files(scene)
    if len(files) > 1:
        for kind in ("*.txt", "*.glsl"):  # maps and shaders
            files += sorted(files[0].parent.glob(kind))
    for path in files:
        digest.update(path.name.encode() + b"\0" + path.read_bytes().replace(b"\r\n", b"\n"))
    return digest.hexdigest()[:16]


@dataclass
class Recording:
    """A session that can be played again."""

    scene: str  # path of the scene file, relative to the working folder if possible
    seed: int
    size: tuple[int, int]  # pixels of the whole picture
    cell: tuple[int, int]
    grid: tuple[int, int]  # rows, cols of the scene
    state: dict[str, Any] | None = None  # what the scene started from
    layout: str = "scene"
    handle: str = ""
    reduced_flashing: bool = False
    engine: str = glyphforge.__version__
    scene_hash: str = ""
    ticks: int = field(default=0, compare=False)
    entries: dict[int, dict] = field(default_factory=dict, compare=False)
    cut_off: bool = field(default=False, compare=False)  # the last line is missing

    @classmethod
    def begin(cls, scene: Path, **values: Any) -> Recording:
        """The header for a new session of the scene file."""
        scene = Path(scene).resolve()
        try:
            name = scene.relative_to(Path.cwd()).as_posix()
        except ValueError:
            name = scene.as_posix()
        return cls(scene=name, scene_hash=scene_hash(scene), **values)

    @property
    def seconds(self) -> float:
        """Length of the session."""
        return self.ticks / TICK_RATE

    @property
    def scene_path(self) -> Path:
        """The scene file. Raises RecordingError if it is not there."""
        path = Path(self.scene)
        if not path.is_file():
            raise RecordingError(f"the scene of this recording is missing: {path}")
        return path.resolve()

    def warnings(self) -> list[str]:
        """Reasons why playing it again may give a different result."""
        found = []
        if self.cut_off:
            found.append("the recording was cut off; only the part that was saved is used")
        if self.scene_hash != scene_hash(self.scene_path):
            found.append("the scene changed since this was recorded; the result may differ")
        if self.engine != glyphforge.__version__:
            found.append(
                f"recorded with glyphforge {self.engine}, this is {glyphforge.__version__}; "
                "the result may differ"
            )
        return found

    def header(self) -> str:
        """The first line of the file."""
        values = asdict(self)
        for name in ("ticks", "entries", "cut_off"):
            del values[name]
        return json.dumps({"gfrec": FORMAT, **values}, allow_nan=False)

    @classmethod
    def load(cls, path: str | Path) -> Recording:
        """Read a file. Raises RecordingError with a clear message if that is impossible."""
        path = Path(path)
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except FileNotFoundError:
            raise RecordingError(f"no such recording: {path}") from None
        except (OSError, UnicodeDecodeError) as error:
            raise RecordingError(f"cannot read {path}: {error}") from None
        recording = cls._from_header(path, lines[0] if lines else "")
        last = 0
        for number, line in enumerate(lines[1:], start=2):
            try:
                entry = json.loads(line)
                if "end" in entry:
                    recording.ticks = int(entry["end"])
                    break
                tick = int(entry.pop("t"))
                if tick <= last:
                    raise ValueError("ticks out of order")
                decode(entry, InputState())  # fail here, not in the middle of an export
            except (ValueError, KeyError, TypeError, AttributeError) as error:
                if number == len(lines):
                    break  # the writer was stopped in the middle of a line
                raise RecordingError(f"{path} is damaged in line {number}: {error}") from None
            recording.entries[tick] = entry
            last = tick
        if recording.ticks == 0:
            recording.ticks, recording.cut_off = last, True
        if recording.ticks < max(1, last):
            raise RecordingError(f"{path} is empty or damaged")
        return recording

    @classmethod
    def _from_header(cls, path: Path, line: str) -> Recording:
        try:
            header = json.loads(line)
            version = header.pop("gfrec")
        except (ValueError, KeyError, AttributeError, TypeError):
            raise RecordingError(f"{path} is not a glyphforge recording") from None
        if version != FORMAT:
            raise RecordingError(
                f"{path} uses recording format {version}, this version reads format {FORMAT}; "
                f"it was made with glyphforge {header.get('engine', '?')}"
            )
        try:
            for name in ("size", "cell", "grid"):
                a, b = header[name]
                if not (isinstance(a, int) and isinstance(b, int) and a > 0 and b > 0):
                    raise ValueError(f"bad {name}")
                header[name] = (a, b)
            return cls(**header)
        except (KeyError, TypeError, ValueError) as error:
            raise RecordingError(f"{path} has a damaged header: {error}") from None


def encode(now: InputState, before: InputState) -> dict[str, Any]:
    """What is new in this tick, ready for JSON. Empty if nothing is."""
    entry: dict[str, Any] = {}
    if now.cursor != before.cursor:
        entry["c"] = now.cursor
    if now.buttons != before.buttons:
        entry["b"] = sorted(now.buttons)
    if now.keys_down != before.keys_down:
        entry["k"] = sorted(now.keys_down)
    if dict(now.signals) != dict(before.signals):
        entry["s"] = dict(now.signals)
    if now.pressed:
        entry["p"] = now.pressed
    if now.released:
        entry["r"] = now.released
    if now.keys_pressed:
        entry["q"] = sorted(now.keys_pressed)
    if now.wheel:
        entry["w"] = now.wheel
    if now.look != (0.0, 0.0):
        entry["l"] = now.look
    return entry


def decode(entry: dict[str, Any], before: InputState) -> InputState:
    """The opposite of :func:`encode`."""
    cursor = entry.get("c", before.cursor)
    right, down = entry.get("l", (0.0, 0.0))
    return InputState(
        cursor=None if cursor is None else (float(cursor[0]), float(cursor[1])),
        buttons=frozenset(entry.get("b", before.buttons)),
        pressed=tuple((str(b), float(x), float(y)) for b, x, y in entry.get("p", ())),
        released=tuple((str(b), float(x), float(y)) for b, x, y in entry.get("r", ())),
        wheel=float(entry.get("w", 0.0)),
        look=(float(right), float(down)),
        keys_down=frozenset(entry.get("k", before.keys_down)),
        keys_pressed=frozenset(entry.get("q", ())),
        signals=dict(entry.get("s", before.signals)),
    )


class Recorder:
    """An input source that passes another one on and writes down what it said.

    A thread does the writing, so the main loop never waits for the disk.
    """

    def __init__(self, source: InputSource, recording: Recording, path: Path) -> None:
        self.source = source
        self.path = Path(path)
        self.ticks = 0
        self.problem: str | None = None
        self._last = InputState()
        self._lines: SimpleQueue[str | None] = SimpleQueue()
        self._lines.put(recording.header())
        self._thread = threading.Thread(target=self._write, daemon=True)
        self._thread.start()

    def take(self, tick: int) -> InputState:
        """Input for ``tick``, from the wrapped source."""
        state = self.source.take(tick)
        entry = encode(state, self._last)
        if entry:
            self._lines.put(json.dumps({"t": tick, **entry}, separators=(",", ":")))
        self._last, self.ticks = state, tick
        return state

    def close(self) -> None:
        """Finish the file."""
        self._lines.put(json.dumps({"end": self.ticks}))
        self._lines.put(None)
        self._thread.join(timeout=5.0)

    def _write(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("w", encoding="utf-8", newline="\n") as file:
                while (line := self._lines.get()) is not None:
                    file.write(line + "\n")
                    if self._lines.empty():
                        file.flush()  # a crash loses next to nothing
        except OSError as error:
            self.problem = str(error)
