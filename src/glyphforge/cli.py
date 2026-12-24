"""The ``glyphforge`` command."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from glyphforge.core.config import parse_pair, parse_size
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

    still = commands.add_parser("still", parents=[common], help="save one picture, no window")
    still.add_argument("--t", type=float, default=1.0, help="simulated seconds")
    still.add_argument("--input", type=Path, help="input script, .json or .py")
    still.add_argument("--out", type=Path, default=Path("out/still.png"))
    return parser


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
            )
            app.run(args.seconds)
            if args.seconds is not None:
                print("\n".join(app.profiler.report()))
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
