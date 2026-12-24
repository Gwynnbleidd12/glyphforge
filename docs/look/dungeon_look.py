"""2.5D first-person look study in glyphs: grid raycaster at cell resolution.
Usage: python dungeon_look.py"""
import glob, time
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from look_reference import shade, smooth, noise, RAMP

CW, CH, COLS, ROWS = 10, 17, 160, 52
W, H = COLS * CW, ROWS * CH
MAP = np.array([[c == "#" for c in r] for r in [
    "################",
    "#......#.......#",
    "#......#.......#",
    "#..............#",
    "#......#.......#",
    "####.#####.#####",
    "#..............#",
    "#..............#",
    "####.#####.#####",
    "#......#.......#",
    "#......#.......#",
    "################"]])
BONE, WARM, RED = np.array((1, .94, .9), np.float32), np.array((1, .62, .30), np.float32), np.array((1, .12, .14), np.float32)
TABLE = np.random.default_rng(3).random((256, 256), dtype=np.float32)


def tex(u, v):
    return TABLE[np.floor(v).astype(np.int32) & 255, np.floor(u).astype(np.int32) & 255]


def scene(px, py, ang, lantern=1.0, eye=None, flick=1.0):
    """luma (rows, cols), rgb (rows, cols, 3)"""
    sx = (np.arange(COLS, dtype=np.float32) + .5) / COLS * 2 - 1
    sy = (np.arange(ROWS, dtype=np.float32) + .5) / ROWS * 2 - 1
    k = np.tan(np.radians(37))
    dx, dy = np.cos(ang) - np.sin(ang) * sx * k, np.sin(ang) + np.cos(ang) * sx * k
    # DDA for all columns at once
    mx, my = np.full(COLS, int(px)), np.full(COLS, int(py))
    ddx, ddy = np.abs(1 / (dx + 1e-9)), np.abs(1 / (dy + 1e-9))
    stx, sty = np.where(dx < 0, -1, 1), np.where(dy < 0, -1, 1)
    tx = np.where(dx < 0, px - mx, mx + 1 - px) * ddx
    ty = np.where(dy < 0, py - my, my + 1 - py) * ddy
    side, hit = np.zeros(COLS, int), np.zeros(COLS, bool)
    for _ in range(28):
        gox = (tx < ty) & ~hit; goy = ~(tx < ty) & ~hit
        mx = mx + stx * gox; my = my + sty * goy
        tx = tx + ddx * gox; ty = ty + ddy * goy
        side = np.where(gox, 0, np.where(goy, 1, side))
        hit |= MAP[np.clip(my, 0, MAP.shape[0] - 1), np.clip(mx, 0, MAP.shape[1] - 1)]
    dist = np.maximum(np.where(side == 0, tx - ddx, ty - ddy), .05).astype(np.float32)
    aspect = W / H
    half = 1 / (dist * k) * aspect * .5                       # wall half height on screen
    Y, X = np.meshgrid(sy, sx, indexing="ij")
    wall = np.abs(Y) < half
    # walls: brick pattern
    u = np.where(side == 0, py + dist * dy, px + dist * dx)
    v = (Y / half + 1) * .5
    row = np.floor(v * 5); uu = u * 2 + (row % 2) * .5
    mortar = np.abs((v * 5) % 1 - .5) > .40
    mortar |= np.abs(uu % 1 - .5) > .45
    brick = .85 + .15 * tex(uu + 40, row + 9)
    grain = .92 + .16 * tex(u * 26, v * 40)
    wl = brick * grain * np.where(mortar, .45, 1) * np.where(side == 0, 1.0, .62)
    # floor / ceiling
    fd = aspect * .5 / (np.maximum(np.abs(Y), 1e-3) * k)
    fx, fy = px + fd * dx, py + fd * dy
    tile = (np.abs(fx * 2 % 1 - .5) > .45) | (np.abs(fy * 2 % 1 - .5) > .45)
    fl = (.20 + .08 * tex(fx * 14, fy * 14)) * np.where(tile, .35, 1) * np.where(Y > 0, 1, 0)
    d = np.where(wall, dist, fd)
    # silhouettes: a depth jump or a change of wall face between columns gets a bright edge,
    # and the wall's top and bottom row is brighter. This is what makes the space readable.
    jump = np.zeros(COLS, bool)
    jump[1:] = (np.abs(np.diff(dist)) > .35 + .12 * dist[1:]) | (np.diff(side) != 0)
    rim = wall & (np.abs(Y) > half - 2.2 / ROWS)
    luma = np.where(wall, wl, fl)
    luma = np.where(rim | (wall & jump), 1.25, luma)
    # lantern: pool of light around the player, brighter in the middle of the view
    beam = np.exp(-((X * .75) ** 2 + (Y * .6) ** 2))
    light = lantern * flick * 1.25 * beam / (1 + .05 * d * d) + .035
    luma = luma * light
    warm = np.clip(1 - d / 7, 0, 1)[..., None]
    rgb = np.where(wall[..., None], BONE * .8 * (1 - warm) + WARM * warm, np.array((.55, .22, .20), np.float32))
    if eye:                                                   # billboard: the Vigil eye, self-lit
        ex, ey, size = eye
        rx, ry = ex - px, ey - py
        depth = rx * np.cos(ang) + ry * np.sin(ang)
        off = (-rx * np.sin(ang) + ry * np.cos(ang)) / (depth * k)
        s = size / (depth * k)
        U, V = (X - off) / s * 1.78, Y / (s * aspect) * 1.78
        el, ec = shade(U, V, (1, .13, .13), gaze=(0.0, 0.0))
        uu_ = np.clip(1 - (np.abs(U) / 1.66) ** 2, 0, 1)
        inside = np.minimum(V + .74 * uu_ ** .8, .6 * uu_ ** .95 - V)
        m = (inside > .02) & (dist > depth)
        luma = np.where(m, el * .95, luma); rgb = np.where(m[..., None], ec, rgb)
        glow = .30 * np.exp(-((X - off) ** 2 + (Y * .8) ** 2) / (2.4 * s) ** 2) * (dist > depth - 1.5)
        luma = np.where(m, luma, luma + glow * (luma * 2 + .25))
        g = np.clip(glow * 3.2, 0, 1)[..., None]
        rgb = np.where(m[..., None], rgb, rgb * (1 - g) + RED * g)
    return np.clip(luma, 0, 1), rgb


FONT = glob.glob("/usr/share/fonts/**/DejaVuSansMono-Bold.ttf", recursive=True)[0]
size = 4
while ImageFont.truetype(FONT, size + 1).getlength("M") <= CW + .3: size += 1
F = ImageFont.truetype(FONT, size); A, D = F.getmetrics(); ATLAS = []
for c in RAMP:
    im = Image.new("L", (CW, CH)); ImageDraw.Draw(im).text((0, (CH - A - D) / 2), c, 255, font=F)
    ATLAS.append(np.asarray(im, np.float32) / 255)
ATLAS = np.stack(ATLAS)


def draw(luma, rgb, name):
    idx = (luma * (len(RAMP) - 1) + .5).astype(int)
    fg = np.clip(rgb * (.30 + .70 * smooth(.05, .75, luma))[..., None], 0, 1)
    cov = ATLAS[idx].transpose(0, 2, 1, 3).reshape(H, W)
    img = (cov[..., None] * np.repeat(np.repeat(fg, CH, 0), CW, 1)).astype(np.float32)
    small = cv2.resize(img, (W // 4, H // 4), interpolation=cv2.INTER_AREA)
    img += .4 * cv2.resize(cv2.GaussianBlur(small, (0, 0), 2.2), (W, H))
    Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8)).save(name)


if __name__ == "__main__":
    a = scene(1.4, 6.6, .12)
    b = scene(4.0, 7.0, 0, lantern=.8, eye=(12.0, 7.0, 1.15))
    c = scene(4.0, 7.0, 0, lantern=0, eye=(12.0, 7.0, 1.15))
    for n, s in zip("abc", (a, b, c)): draw(*s, f"dungeon_{n}.png")
    for label, e in (("dungeon", None), ("dungeon+eye", (12, 7, 1.15))):
        t = []
        for i in range(80):
            q = time.perf_counter(); scene(1.5 + i * .02, 6.9, .01 * i, eye=e); t.append((time.perf_counter() - q) * 1e3)
        print(label, "median %.1f p95 %.1f ms" % (np.median(t), np.percentile(t, 95)))
    o = Image.new("RGB", (W, H * 2 + 10), (50, 50, 50))
    o.paste(Image.open("dungeon_a.png"), (0, 0)); o.paste(Image.open("dungeon_b.png"), (0, H + 10)); o.save("dv.png")
