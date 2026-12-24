"""The ``glyphforge`` command."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from glyphforge.core.config import SIZES, parse_pair, parse_size
from glyphforge.scene.loader import SceneLoadError, load_scene_class


def _size(text: str) -> tuple[int, int]:
    try:
        return parse_size(text)
    except ValueError as error:
        raise argparse.ArgumentTypeError(str(error)) from None


def _cell(text: str) -> tuple[int, int]:
    try:
        return parse_pair(text, "cell")
    except ValueError as error:
        raise argparse.ArgumentTypeError(str(error)) from None


def _volume(text: str) -> float:
    try:
        value = float(text)
    except ValueError:
        value = -1.0
    if not 0.0 <= value <= 1.0:
        raise argparse.ArgumentTypeError("volume must be between 0 and 1")
    return value


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="glyphforge", description="Interactive glyph scenes.")
    commands = parser.add_subparsers(dest="command", required=True)

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("scene", type=Path, help="scene file, e.g. scenes/membrane.py")
    common.add_argument(
        "--size", type=_size, default=(1600, 900), help="WIDTHxHEIGHT, shorts, square or landscape"
    )
    common.add_argument("--cell", type=_cell, help="cell size in pixels, e.g. 8x16")
    common.add_argument("--seed", type=int, help="override the scene's seed")

    common.add_argument(
        "--reduced-flashing", action="store_true", help="limit flashes and glitch strength"
    )

    play = commands.add_parser("play", parents=[common], help="play a scene in a window")
    play.add_argument("--no-vsync", action="store_true", help="do not wait for the display")
    play.add_argument("--seconds", type=float, help="close by itself and print the timings")

    play.add_argument(
        "--forget", action="store_true", help="delete what the scene remembers, then start"
    )

    play.add_argument("--no-audio", action="store_true", help="play without sound")
    play.add_argument("--volume", type=_volume, default=0.7, help="0..1, default 0.7")

    play.add_argument(
        "--layout", choices=("scene", "code"), default="scene", help="code: show the source"
    )
    play.add_argument("--handle", default="", help="a name to show, e.g. @you")

    replay = commands.add_parser("replay", help="watch a recording in a window")
    replay.add_argument("recording", type=Path, help="a .gfrec file, made with F9")
    replay.add_argument("--seconds", type=float, help="close by itself")
    replay.add_argument("--no-audio", action="store_true", help="play without sound")
    replay.add_argument("--volume", type=_volume, default=0.7, help="0..1, default 0.7")

    export = commands.add_parser("export", help="turn a recording into a video")
    export.add_argument("recording", type=Path, help="a .gfrec file, made with F9")
    export.add_argument("--fps", type=int, choices=(30, 60), default=60)
    export.add_argument("--scale", type=float, default=1.0, help="2 = twice as many pixels")
    export.add_argument("--size", type=_size, help="WIDTHxHEIGHT with the shape of the recording")
    export.add_argument("--quality", choices=("normal", "high"), default="normal")
    export.add_argument("--out", type=Path, help="default: next to the recording, .mp4")

    still = commands.add_parser("still", parents=[common], help="save one picture, no window")
    still.add_argument("--t", type=float, default=1.0, help="simulated seconds")
    still.add_argument("--input", type=Path, help="input script, .json or .py")
    still.add_argument("--out", type=Path, default=Path("out/still.png"))

    wav = commands.add_parser("wav", parents=[common], help="save the sound of a run, no window")
    wav.add_argument("--t", type=float, default=10.0, help="simulated seconds")
    wav.add_argument("--input", type=Path, help="input script, .json or .py")
    wav.add_argument("--out", type=Path, default=Path("out/sound.wav"))
    return parser


def _recording(path: Path):
    from glyphforge.record import Recording

    recording = Recording.load(path)
    for warning in recording.warnings():
        print(f"warning: {warning}", file=sys.stderr)
    return recording


def _export(args: argparse.Namespace) -> None:
    from time import perf_counter

    from glyphforge.runtime.offline import export_video

    recording = _recording(args.recording)
    out = args.out or args.recording.with_suffix(".mp4")
    shown = -1

    def progress(tick: int, ticks: int) -> None:
        nonlocal shown
        percent = 100 * tick // ticks
        if percent // 10 > shown // 10 or shown < 0:
            shown = percent
            print(f"{percent:3d} %", flush=True)

    start = perf_counter()
    size = (args.scale, args.size, args.quality)
    width, height = export_video(recording, out, args.fps, *size, progress)
    took = perf_counter() - start
    print(f"saved {out}  {width}x{height}, {recording.seconds:.1f} s of video in {took:.1f} s")


def main(argv: list[str] | None = None) -> int:
    """Entry point; returns the process exit code."""
    args = _parser().parse_args(argv)
    try:
        if args.command == "play":
            from glyphforge.runtime.live import LiveApp

            app = LiveApp(
                args.scene,
                args.size,
                args.cell,
                args.seed,
                vsync=not args.no_vsync,
                reduced_flashing=args.reduced_flashing,
                forget=args.forget,
                audio=not args.no_audio,
                volume=args.volume,
                fixed=args.size in SIZES.values(),
                layout=args.layout,
                handle=args.handle,
            )
            app.run(args.seconds)
            if args.seconds is not None:
                print("\n".join(app.profiler.report()))
        elif args.command == "replay":
            from glyphforge.runtime.live import LiveApp

            recording = _recording(args.recording)
            LiveApp(
                recording.scene_path,
                audio=not args.no_audio,
                volume=args.volume,
                replay=recording,
            ).run(args.seconds)
        elif args.command == "export":
            _export(args)
        elif args.command == "wav":
            from glyphforge.audio.director import record, write_wav
            from glyphforge.core.config import DEFAULT_CELL
            from glyphforge.core.grid import Viewport
            from glyphforge.input.script import ScriptInput
            from glyphforge.input.state import NullInput
            from glyphforge.runtime.simulation import Simulation

            source = ScriptInput.load(args.input) if args.input else NullInput()
            scene = load_scene_class(args.scene)()
            grid = Viewport(*args.size, args.cell or scene.cell or DEFAULT_CELL).grid()
            write_wav(args.out, record(Simulation(scene, grid, source, args.seed), args.t))
            print(f"saved {args.out}")
        else:
            from glyphforge.input.script import ScriptInput
            from glyphforge.runtime.offline import render_still

            source = ScriptInput.load(args.input) if args.input else None
            scene = load_scene_class(args.scene)()
            image = render_still(
                scene,
                args.t,
                args.size,
                args.cell,
                source,
                args.seed,
                args.reduced_flashing,
            )
            args.out.parent.mkdir(parents=True, exist_ok=True)
            image.save(args.out)
            print(f"saved {args.out}")
    except (SceneLoadError, OSError, ValueError) as error:
        print(f"glyphforge: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
