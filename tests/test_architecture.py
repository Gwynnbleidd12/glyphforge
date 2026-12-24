"""Games use glyphforge; glyphforge never imports a game."""

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "src" / "glyphforge"


def imported(source):
    """Every module name in import statements, and every text given to an import call."""
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            yield node.module
            yield from (f"{node.module}.{alias.name}" for alias in node.names)
        elif isinstance(node, ast.Call) and "import" in ast.unparse(node.func):
            yield from (a.value for a in node.args if isinstance(a, ast.Constant))


def games():
    folder = ROOT / "games"
    found = {p.stem for p in folder.iterdir()} if folder.is_dir() else set()
    return found | {"games", "scenes", "lidless"}


def outside(source, names):
    return [name for name in imported(source) if str(name).split(".")[0] in names]


def test_the_check_finds_forbidden_imports():
    for line in (
        "import lidless",
        "from games.lidless import scene",
        "import games.lidless.eye as eye",
        "def f():\n    from lidless.eye import Eye",
        "importlib.import_module('games.lidless')",
    ):
        assert outside(line, games()), line
    assert not outside("from glyphforge.world import Map\nfrom .eye import Eye", games())


def test_the_engine_never_imports_a_game_or_a_scene():
    names, files = games(), list(ENGINE.rglob("*.py"))
    assert len(files) > 40
    wrong = {str(p): outside(p.read_text(encoding="utf-8"), names) for p in files}
    assert not {path: found for path, found in wrong.items() if found}
