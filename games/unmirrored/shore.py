"""The place: ground, lake, stones, trees and the castle.

Everything solid is listed here once. The same list becomes GLSL and collisions, so what you
see is what you bump into.
"""

import math
from pathlib import Path

import numpy as np

from glyphforge.landscape import Ground, Land, fbm, noise

HERE = Path(__file__).parent
WATER = -0.10
SHADERS = {"look.glsl": 100, "shore.glsl": 101, "knight.glsl": 102, "shade.glsl": 103}

# x, height, z, and the three radii
STONES = (
    (-3.6, 0.05, 4.0, 0.75, 0.55, 0.55),
    (-4.4, 0.05, 3.5, 0.45, 0.34, 0.40),
    (8.6, 0.10, 0.6, 0.80, 0.60, 0.60),
    (3.4, -0.12, 4.4, 0.42, 0.30, 0.36),
    (7.6, 0.05, 8.3, 0.70, 0.50, 0.60),
)
# x, z, height, radius at the foot
MENHIRS = (
    (-3.6, -1.9, 1.9, 0.42),
    (-8.6, 1.1, 1.5, 0.36),
    (11.2, 4.6, 2.2, 0.45),
    (2.2, 10.2, 1.7, 0.38),
)
PINES = (
    (-9.2, -4.2),
    (-7.6, -5.6),
    (11.4, -4.6),
    (-6.4, -6.6),
    (-12.6, 5.2),
    (-9.4, 11.6),
    (6.0, 13.0),
    (14.4, 8.6),
)
TREE = (-6.4, -0.6)
BUSH = (9.6, 0.25, -1.9, 0.8, 0.6, 0.5)
DROWNED = (5.4, 1.9)
CASTLE = (3.4, 0.1, -8.2)

# circles to bump into: x, z, radius
SOLID = np.array(
    [(x, z, 0.9 * max(a, c)) for x, _, z, a, _, c in STONES]
    + [(x, z, r) for x, z, _, r in MENHIRS]
    + [(x, z, 0.75) for x, z in PINES]
    + [(TREE[0] + 0.05, TREE[1], 0.28), (BUSH[0], BUSH[2], 0.65), (*DROWNED, 0.5)]
    + [(CASTLE[0] - 5.2, CASTLE[2] + 0.2, 1.15), (CASTLE[0] + 5.2, CASTLE[2] + 0.2, 1.25)]
)
# what the camera does not go into: x, z, radius
OPAQUE = np.array(
    [(x, z, r + 0.25) for x, z, _, r in MENHIRS]
    + [(x, z, 1.05) for x, z in PINES]
    + [
        (TREE[0], TREE[1], 1.75),
        (CASTLE[0] - 5.2, CASTLE[2], 1.4),
        (CASTLE[0] + 5.2, CASTLE[2], 1.5),
    ]
)
WALL = (CASTLE[0] - 5.4, CASTLE[2] - 0.35, CASTLE[0] + 5.4, CASTLE[2] + 0.8)  # x0, z0, x1, z1
EDGE = (-10.8, -7.0, 13.0, 11.0)  # you cannot leave this rectangle: x0, z0, x1, z1

VOCABULARY = {
    "stone": ("........", ";:~-;:~-", "r/;v|r(x", "dbpqwuae", "QDO0dbpq", "MW#8B&Q$", "@#MW%&B8"),
    "leaf": ("........", ",.'`,.'`", "oc;,oc;,", "oeocsoea", "Q8oSe8QO", "Q&8SQ@&8", "@&Q8@&Q8"),
    "wood": ("........", "|'|:|!|;", "|l|i|!|l", "H|lNH|lI", "HNMHWNHM", "MNHWMNHW", "MWHNMWHN"),
    "cloth": ("        ", "........", ":;:;:;:;", "=+=+=+=+", "xzxzxzxz", "X%X%X%X%", "#&#&#&#&"),
    "flesh": ("........", ",;,;,;,;", "sczsczsc", "S5zS5zS5", "8B58B58B", "&8@&8@&8", "@@@@@@@@"),
    "ground": ("        ", "   .  ' ", ". , . ' ", ",.;,.;,.", ";,:;,:;,", "::;;::;;", ";;::;;::"),
    "water": ("        ", "   ,  . ", " , - ,  ", "- - -- -", "--~--~--", "~-~~-~~~", "~~~~~~~~"),
}
MARKS = "()/\\~-_*o|v."


def _step(a, b, x):
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def make_ground(corner=(-32.0, -32.0), size=64.0, samples=704) -> Ground:
    """The lake with a pond next to it, gentle hills, and where grass grows."""
    x = (corner[0] + np.arange(samples) * size / (samples - 1)).astype(np.float32)
    z = (corner[1] + np.arange(samples) * size / (samples - 1)).astype(np.float32)
    px, pz = x[None, :], z[:, None]
    lake = (np.hypot((px - 3.4) / 7.0, (pz - 0.1) / 5.4) - 1.0) * 4.2
    pond = (np.hypot((px + 6.5) / 4.6, (pz - 5.6) / 1.5) - 1.0) * 1.5
    shore = np.minimum(lake, pond)
    shore = shore + 1.1 * (fbm(x * 0.75, z * 0.75) - 0.5) + 0.25 * (noise(x * 2.6, z * 2.6) - 0.5)
    hills = 0.02 + 0.22 * (fbm(x * 0.45 + 3, z * 0.45 + 3) - 0.3) * _step(0.0, 2.5, shore)
    dry = _step(-0.55, 0.03, shore)
    height = -0.75 * (1.0 - dry) + hills * dry
    grass = (0.7 + 0.6 * fbm(x * 0.8, z * 0.8)) * _step(-0.02, 0.22, shore)
    x0, z0, x1, z1 = WALL
    grass = np.where((px > x0) & (px < x1) & (pz > z0 - 2.5) & (pz < z1 - 0.3), 0.0, grass)
    tint = fbm(x * 0.5 + 11, z * 0.5 + 11)
    data = np.stack([height, shore, grass, tint], axis=-1).astype(np.float32)
    return Ground(data, corner, (size, size), WATER)


def _glsl() -> str:
    """The lists above as distances."""

    def v(*numbers):
        return f"vec{len(numbers)}({', '.join(f'{n:.4f}' for n in numbers)})"

    stones = [f"d = min(d, ellipsoid(p - {v(*s[:3])}, {v(*s[3:])}));" for s in STONES]
    stones += [
        f"d = min(d, capsule(p, {v(x, 0, z)}, {v(x + 0.12, h, z - 0.05)}, {r:.3f}, {top:.3f}));"
        for x, z, h, r, top in ((*m, 0.68 * m[3]) for m in MENHIRS)
    ]
    pines = ", ".join(v(*p) for p in PINES)
    return f"""
float stones(vec3 p) {{
    float d = 1e3;
    {" ".join(stones)}
    return d - .08 * noise(p.xz * 4. + p.y * 3.);
}}
const vec2 PINES[{len(PINES)}] = vec2[{len(PINES)}]({pines});
const vec3 TREE = {v(TREE[0], 0, TREE[1])}, CASTLE = {v(*CASTLE)};
const vec3 BUSH = {v(*BUSH[:3])}, BUSH_SIZE = {v(*BUSH[3:])};
"""


def make_sprites(seed=4) -> np.ndarray:
    """(n, 4): flowers (kind 0 and 1), bats (3) and stars (4)."""
    rng = np.random.default_rng(seed)
    kinds = np.concatenate([rng.integers(0, 2, 2400), np.full(26, 3), np.full(1500, 4)])
    return np.column_stack([rng.random((len(kinds), 3)), kinds]).astype(np.float32)


def make_land() -> Land:
    """Everything the GPU needs to know once."""

    def read(name):  # an error message says "102:45" for line 45 of the file with number 102
        return f"#line 1 {SHADERS[name]}\n" + (HERE / name).read_text(encoding="utf-8")

    where = f"const vec2 DROWNED = vec2({DROWNED[0]:.4f}, {DROWNED[1]:.4f});\n"
    return Land(
        ground=make_ground(),
        letters=tuple(VOCABULARY.values()),
        marks=MARKS,
        look=read("look.glsl"),
        shapes=where + _glsl() + read("shore.glsl") + read("knight.glsl") + read("shade.glsl"),
        sprites=make_sprites(),
    )


def collide(ground: Ground, x: float, z: float, radius: float, deep: float) -> tuple[float, float]:
    """The nearest place where a body can stand: outside of everything solid, not too deep."""
    for _ in range(3):
        d = np.hypot(x - SOLID[:, 0], z - SOLID[:, 1])
        inside = SOLID[:, 2] + radius - d
        n = int(np.argmax(inside))
        if inside[n] > 0.0:
            k = inside[n] / max(d[n], 1e-6)
            x, z = float(x + (x - SOLID[n, 0]) * k), float(z + (z - SOLID[n, 1]) * k)
        x0, z0, x1, z1 = WALL
        if x0 - radius < x < x1 + radius and z0 - radius < z < z1 + radius:
            z = z1 + radius  # the castle is only reached from the front
        short = deep - ground.shore(x, z)
        if short > 0.0:
            gx, gz = ground.shore_slope(x, z)
            k = min(short / max(gx * gx + gz * gz, 0.04), 1.0)
            x, z = x + gx * k, z + gz * k
        x0, z0, x1, z1 = EDGE
        x, z = min(max(x, x0), x1), min(max(z, z0), z1)
    return x, z


def free_distance(x: float, z: float, dx: float, dz: float, far: float) -> float:
    """How far the camera can go back from (x, z) along the unit direction (dx, dz)."""
    ax, az = OPAQUE[:, 0] - x, OPAQUE[:, 1] - z
    along = ax * dx + az * dz
    off = ax * ax + az * az - along * along
    r2 = OPAQUE[:, 2] ** 2
    hit = (off < r2) & (along > 0.0)
    if hit.any():
        near = along[hit] - np.sqrt(r2[hit] - off[hit])
        far = min(far, float(near.min()))
    z1 = WALL[3] + 0.5
    if z + dz * far < z1 and dz < 0.0 and WALL[0] - 1 < x + dx * far < WALL[2] + 1:
        far = min(far, (z1 - z) / dz)
    return max(far, 2.2)


def toward_castle(x: float, z: float) -> tuple[float, float]:
    """Camera yaw that looks at the castle, and half the angle it takes up."""
    dx, dz = CASTLE[0] - x, CASTLE[2] - z
    return math.atan2(dx, -dz), math.atan2(6.0, max(1.0, math.hypot(dx, dz)))
