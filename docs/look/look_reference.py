"""Look reference for Vigil: one eye, glyphs only, flat background.

Usage: python look_reference.py out.png [--cell 10x17] [--iris crimson|amber] [--no-fx] [--font path.ttf]
This is a still-image study of the LOOK (tone, glyph choice, color, FX), not engine code.
"""
import argparse, glob
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

W, H = 1600, 900
RAMP = " `-:=+*#%&@"
IRIS = {"crimson": (1.00, 0.13, 0.13), "amber": (1.00, 0.62, 0.12)}
BONE, SKIN, VEIN = (1.0, 0.94, 0.90), (0.62, 0.46, 0.43), (1.0, 0.12, 0.14)


def smooth(a, b, v):
    t = np.clip((v - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def noise(x, y, seed):
    table = np.random.default_rng(seed).random((256, 256), dtype=np.float32)
    xi, yi = np.floor(x).astype(int), np.floor(y).astype(int)
    fx, fy = x - xi, y - yi
    fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
    g = lambda i, j: table[(yi + j) & 255, (xi + i) & 255]
    return (g(0, 0) * (1 - fx) + g(1, 0) * fx) * (1 - fy) + (g(0, 1) * (1 - fx) + g(1, 1) * fx) * fy


def shade(x, y, iris_rgb, gaze=(-0.18, -0.05)):
    """Return luma (drives the glyph) and rgb hue per cell. x in [-1.78, 1.78], y in [-1, 1]."""
    half = 1.66
    u = np.clip(1 - (np.abs(x) / half) ** 2, 0, 1)
    top, bottom = -0.74 * u ** 0.80, 0.60 * u ** 0.95
    inside = np.minimum(y - top, bottom - y)              # > 0 between the lids
    open_ = smooth(0.0, 0.10, inside)                     # soft edge: glyphs thin out, no outline

    # sclera: a lit ball, darker toward the corners and under the upper lid
    ball = np.clip(1 - 0.30 * (x / half) ** 2 - 0.10 * y ** 2, 0, 1)
    lid_shadow = 0.62 + 0.38 * smooth(0.0, 0.26, y - top)
    sclera = 0.90 * ball * lid_shadow * (0.86 + 0.24 * noise(x * 30, y * 24, 3))

    # veins: thin ridges of warped noise, only near the corners
    n = noise(x * 3.2 + 1.5 * noise(x * 4, y * 4, 5), y * 7 + 1.5 * noise(x * 5, y * 5, 6), 7)
    vein = smooth(0.06, 0.0, np.abs(n - 0.5)) * smooth(0.65, 1.25, np.abs(x))

    # iris: brightness only. Dark rim, dim body, hot ring around the pupil
    dx, dy = x - gaze[0], y - gaze[1]
    r, a = np.hypot(dx, dy), np.arctan2(dy, dx)
    R, P = 0.56, 0.20
    q = np.clip((r - P) / (R - P), 0, 1)
    fiber = noise(a * 9 + 40, r * 5, 11) * 0.6 + noise(a * 22 + 80, r * 7, 12) * 0.4
    iris = (0.44 + 0.55 * np.exp(-((q - 0.16) / 0.20) ** 2)) * (0.62 + 0.70 * fiber)
    iris *= smooth(1.0, 0.74, q) * smooth(P - 0.01, P + 0.03, r)
    in_iris = smooth(R + 0.015, R - 0.015, r)
    glint = np.exp(-(((dx + 0.03) / 0.085) ** 2 + ((dy - 0.02) / 0.05) ** 2) ** 2)

    luma = sclera * (1 - in_iris) + iris * in_iris
    rgb = np.array(BONE)[None, None] * (1 - in_iris[..., None]) + np.array(iris_rgb) * in_iris[..., None]
    v = (vein * (1 - in_iris))[..., None]
    rgb = rgb * (1 - 0.85 * v) + np.array(VEIN) * 0.85 * v
    luma = np.maximum(luma, glint)
    rgb = rgb * (1 - glint[..., None]) + glint[..., None]

    # skin: a quiet, regular texture over the WHOLE screen, plus rare red sparks
    cloud = noise(x * 2.2 + 9, y * 2.2, 21) * 0.6 + noise(x * 7, y * 7, 22) * 0.4
    skin = 0.05 + 0.20 * cloud + 0.14 * noise(x * 60, y * 38, 23)
    skin *= 0.35 + 0.65 * smooth(0.0, 0.30, -inside)      # socket: darkest right beside the eye
    spark = np.random.default_rng(4).random(x.shape) > 0.988
    skin = np.where(spark, 0.42, skin)
    skin_rgb = np.where(spark[..., None], np.array(VEIN), np.array(SKIN))
    o = open_[..., None]
    return skin * (1 - open_) + luma * open_, skin_rgb * (1 - o) + rgb * o


def render(cw, ch, iris, fx, font_path):
    cols, rows = W // cw, H // ch
    x = ((np.arange(cols) + 0.5) * cw + (W - cols * cw) / 2 - W / 2) / (H / 2)
    y = ((np.arange(rows) + 0.5) * ch + (H - rows * ch) / 2 - H / 2) / (H / 2)
    x, y = np.meshgrid(x.astype(np.float32), y.astype(np.float32))
    luma, rgb = shade(x, y, IRIS[iris])

    size = 4
    while ImageFont.truetype(font_path, size + 1).getlength("M") <= cw + 0.3:
        size += 1
    font = ImageFont.truetype(font_path, size)
    asc, desc = font.getmetrics()
    atlas = []
    for c in RAMP:
        im = Image.new("L", (cw, ch))
        ImageDraw.Draw(im).text((0, (ch - asc - desc) / 2), c, 255, font=font)
        atlas.append(np.asarray(im, np.float32) / 255)
    atlas = np.stack(atlas)                               # RAMP is hand-ordered by eye

    idx = np.clip(luma * (len(RAMP) - 1) + 0.5, 0, len(RAMP) - 1).astype(int)
    level = 0.30 + 0.70 * smooth(0.05, 0.75, luma)        # color dims too, but gently
    fg = np.clip(rgb * level[..., None], 0, 1)
    cov = atlas[idx].transpose(0, 2, 1, 3).reshape(rows * ch, cols * cw)
    img = cov[..., None] * np.repeat(np.repeat(fg, ch, 0), cw, 1)
    full = np.zeros((H, W, 3), np.float32)
    oy, ox = (H - rows * ch) // 2, (W - cols * cw) // 2
    full[oy:oy + rows * ch, ox:ox + cols * cw] = img
    if fx:
        s = max(1, round(cw * 0.12))
        full[..., 0] = np.roll(full[..., 0], -s, 1); full[..., 2] = np.roll(full[..., 2], s, 1)
        small = cv2.resize(full, (W // 4, H // 4), interpolation=cv2.INTER_AREA)
        full += 0.45 * cv2.resize(cv2.GaussianBlur(small, (0, 0), 2.2), (W, H))
    return (np.clip(full, 0, 1) * 255).astype(np.uint8), (cols, rows)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("out"); p.add_argument("--cell", default="10x17")
    p.add_argument("--iris", default="crimson", choices=IRIS); p.add_argument("--no-fx", action="store_true")
    p.add_argument("--font", default=None)
    a = p.parse_args()
    font = a.font or (glob.glob("assets/fonts/*.ttf") + glob.glob("/usr/share/fonts/**/DejaVuSansMono-Bold.ttf", recursive=True))[0]
    img, grid = render(*map(int, a.cell.split("x")), a.iris, not a.no_fx, font)
    Image.fromarray(img).save(a.out); print(a.out, grid)
