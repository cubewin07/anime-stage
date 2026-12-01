"""Sunset Beach: banded sunset, striped setting sun, shimmering sea, foam & palm."""

from __future__ import annotations

import math

import numpy as np

from anime_stage.scenes.base import Painter, SceneDef, Static, blend_points, composite_fg
from anime_stage.scenes.weather import Clouds

SEA_TOP = 96
SHORE = 124
SAND = 130
SUN = (150.0, 94.0, 21.0)
PALM_DARK = (52, 30, 54)
PALM_MID = (86, 46, 72)
RIM = (255, 156, 112)


def _frond(p: Painter, cx: float, cy: float, ang: float, length: float, droop: float, col, fg: bool) -> None:
    pts = []
    n = 8
    for i in range(n + 1):
        s = length * i / n
        pts.append((cx + math.cos(ang) * s, cy + math.sin(ang) * s + droop * (s / length) ** 2))
    widths = [4.0 * (1 - i / n) + 0.8 for i in range(n + 1)]
    p.stroke(pts, widths, col, fg)
    if not p.detailed:
        return
    for i in range(2, n + 1):
        (x0, y0), (x1, y1) = pts[i - 1], pts[i]
        dx, dy = x1 - x0, y1 - y0
        L = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / L, dx / L
        leaf = 7.0 * (1.0 - i / (n + 2))
        for sgn in (1, -1):
            ex = x1 + nx * leaf * sgn * 0.7 + dx / L * leaf * 0.2
            ey = y1 + abs(ny * leaf) * 0.9 + 2.5
            p.line_px(p.x(x1), p.y(y1), p.x(ex), p.y(ey), col, fg)


def build(h: int, w: int) -> Static:
    p = Painter(h, w)
    p.gradient(
        0,
        SEA_TOP,
        [(0.0, (58, 36, 104)), (0.34, (138, 58, 124)), (0.66, (230, 104, 108)), (0.88, (255, 164, 98)), (1.0, (255, 210, 138))],
        band=9,
    )
    sx, sy, sr = SUN
    p.glow(sx, sy, 62, (255, 184, 120), 0.32, steps=4)
    pre = p.img.copy()
    p.disc(sx, sy, sr, (255, 234, 164))
    p.disc(sx + 2, sy + 2, sr * 0.8, (255, 220, 140))
    # Retro horizontal cut stripes on the lower half of the sun.
    for k in range(4):
        y0 = sy - 2 + k * 4.5
        y1 = y0 + 1 + k * 0.6
        iy0, iy1 = p.Y(y0), max(p.Y(y0) + 1, p.Y(y1))
        p.img[iy0:iy1] = pre[iy0:iy1]
    p.snapshot_sky()

    # Distant island (left) on the horizon.
    isle = p.ridge(SEA_TOP - 2, 10, 26, seed=4, shape=lambda x: np.where(x < 70, 6.0 * np.exp(-((x - 26) / 22) ** 2), -40.0))
    m = p.silhouette(isle, SEA_TOP, (110, 58, 112))
    p.rim(m, (200, 104, 124), light_dir=1)

    # Sea: reflects the sky, darker toward the shore.
    p.gradient(SEA_TOP, SHORE, [(0.0, (206, 112, 128)), (0.25, (120, 82, 138)), (0.6, (56, 86, 142)), (1.0, (44, 112, 150))], band=4, dither=0.45)
    p.rect(0, SEA_TOP, 320, SEA_TOP + 1, (255, 206, 150))
    for k, yy in enumerate(np.arange(SEA_TOP + 2, SHORE, 2.0)):
        f = (yy - SEA_TOP) / (SHORE - SEA_TOP)
        half = sr * (1.05 - 0.45 * f) + (3 if k % 2 else -2)
        p.rect(sx - half, yy, sx + half, yy + 1, (255, 196, 128), alpha=0.45 * (1 - f * 0.6))

    # Sand: wet band then dry, banded warm.
    p.gradient(SHORE, SAND + 2, [(0.0, (150, 108, 108)), (1.0, (184, 128, 104))], band=4)
    p.gradient(SAND, 180, [(0.0, (238, 184, 130)), (0.5, (222, 164, 114)), (1.0, (196, 136, 98))], band=10)
    if p.detailed:
        p.speckle(SAND + 3, 180, 40, [(250, 214, 168), (196, 140, 102)], seed=7)
        p.speckle(SAND + 6, 180, 6, [(255, 238, 226)], seed=8, size=(2, 1))
    # Palm shadow across the sand.
    p.ellipse(250, 170, 46, 5, (180, 112, 96), alpha=0.45)

    # Palm tree (right), backlit by the sun.
    trunk = [(306, 184), (304, 150), (298, 112), (290, 78), (282, 50)]
    p.stroke(trunk, [10, 9, 7.5, 6.5, 5.5], PALM_DARK)
    p.stroke([(x - 3.2, y) for x, y in trunk[1:]], [1.6, 1.4, 1.2, 1.0], RIM)
    for i in range(len(trunk) - 1):
        (x0, y0), (x1, y1) = trunk[i], trunk[i + 1]
        for f in np.arange(0.15, 1.0, 0.3):
            x, y = x0 + (x1 - x0) * f, y0 + (y1 - y0) * f
            p.rect(x - 3, y, x + 3, y + 1, PALM_MID)
    crown = (282.0, 48.0)
    for ang, L, dr, col in (
        (-2.7, 34, 16, PALM_MID),
        (-1.9, 22, 10, PALM_MID),
        (-0.9, 30, 14, PALM_MID),
        (3.0, 40, 26, PALM_DARK),
        (2.4, 32, 30, PALM_DARK),
        (0.2, 34, 26, PALM_DARK),
        (0.9, 26, 26, PALM_DARK),
        (-0.3, 38, 20, PALM_DARK),
    ):
        _frond(p, crown[0], crown[1], ang, L, dr, col, fg=False)
    for dx, dy in ((-2, 3), (2, 4), (0, 6)):
        p.disc(crown[0] + dx, crown[1] + dy, 2.2, (40, 24, 36))

    st = p.finish()
    st.data["clouds_hi"] = Clouds(
        h, w, seed=12, base_y=30, count=3, tones=((104, 48, 114), (158, 66, 124), (226, 112, 124)), light=(0.2, 0.95), size=4.5, speed=1.8
    )
    st.data["clouds_lo"] = Clouds(
        h, w, seed=13, base_y=70, count=3, tones=((170, 70, 112), (226, 104, 110), (255, 172, 124)), light=(0.2, 0.95), size=6.0, speed=3.6
    )
    rng = np.random.default_rng(3)
    st.data["birds"] = [(rng.uniform(0, 320), rng.uniform(20, 60), rng.uniform(6, 11), rng.uniform(0, 6.28)) for _ in range(3)]
    return st


def _sea_and_foam(canvas: np.ndarray, st: Static, t: float) -> None:
    kx, ky, s = st.w / 320.0, st.h / 180.0, st.s
    sx, _, sr = SUN
    # Shimmering sun glints on the water.
    for k, yy in enumerate(np.arange(SEA_TOP + 3, SHORE - 1, 3.0)):
        f = (yy - SEA_TOP) / (SHORE - SEA_TOP)
        half = sr * (0.9 - 0.5 * f)
        jit = math.sin(t * 2.6 + k * 1.9) * 5.0
        seg = half * (0.35 + 0.25 * math.sin(t * 3.4 + k))
        x0, x1 = int((sx + jit - seg) * kx), int((sx + jit + seg) * kx)
        y = int(yy * ky)
        if x1 > x0 and 0 <= y < st.h:
            canvas[y, max(0, x0) : min(st.w, x1)] = (255, 232, 170)
    # Slow drifting wave crests.
    for k in range(5):
        yy = SEA_TOP + 6 + k * 4.8
        x = ((k * 71 + t * (6 + k * 2)) % 340) - 10
        y = int(yy * ky)
        x0, x1 = int(x * kx), int((x + 10 + k * 3) * kx)
        if 0 <= y < st.h and x1 > 0:
            seg = canvas[y, max(0, x0) : min(st.w, x1)].astype(np.float32)
            canvas[y, max(0, x0) : min(st.w, x1)] = (seg + (np.array((170, 210, 230)) - seg) * 0.35).astype(np.uint8)
    # Foam line washing in and out.
    xs = np.arange(st.w, dtype=np.float32)
    wash = 3.2 * math.sin(t * 0.85)
    fy = (SHORE + 2.5 + wash + 1.2 * np.sin(xs / kx * 0.07 + t * 1.6)) * ky
    fyi = np.round(fy).astype(np.int64)
    top = int(SHORE * ky)
    rows = np.arange(top, min(st.h, int((SHORE + 8) * ky) + 2))[:, None]
    water = (rows < fyi[None, :])
    if water.any():
        band = canvas[top : top + rows.shape[0]].astype(np.float32)
        band[water] = band[water] + (np.array((84, 160, 178), np.float32) - band[water]) * 0.55
        canvas[top : top + rows.shape[0]] = band.astype(np.uint8)
    xi = np.arange(st.w)
    ok = (fyi >= 0) & (fyi < st.h)
    canvas[fyi[ok], xi[ok]] = (250, 250, 255)
    ok2 = ok & (fyi - 1 >= 0) & ((xi + int(t * 4)) % 5 != 0)
    canvas[fyi[ok2] - 1, xi[ok2]] = (200, 230, 238)


def _birds(canvas: np.ndarray, st: Static, t: float) -> None:
    kx, ky = st.w / 320.0, st.h / 180.0
    for x0, y0, v, ph in st.data["birds"]:
        x = ((x0 + v * t) % 340.0 - 10.0) * kx
        y = (y0 + math.sin(t * 0.7 + ph) * 2.0) * ky
        up = math.sin(t * 7.0 + ph) > 0
        a = max(1, int(round(2 * st.s)))
        ys = np.array([y, y - (a if up else 0), y - (a if up else 0)])
        xs = np.array([x, x - a, x + a])
        blend_points(canvas, np.round(ys), np.round(xs), (70, 36, 72), 0.9, st.sky_mask)


def animate_bg(canvas: np.ndarray, st: Static, t: float) -> None:
    st.data["clouds_hi"].draw(canvas, t, st.sky_mask)
    st.data["clouds_lo"].draw(canvas, t, st.sky_mask)
    _birds(canvas, st, t)
    _sea_and_foam(canvas, st, t)


def animate_fg(canvas: np.ndarray, st: Static, t: float) -> None:
    composite_fg(canvas, st)


SCENE = SceneDef(
    id="beach",
    name="Sunset Beach",
    description="Banded sunset, striped setting sun, shimmering sea, foam & palm",
    ground_ratio=0.79,
    key_light=(255, 188, 124),
    light_dir=-1,
    ambient=(255, 222, 206),
    build=build,
    animate_bg=animate_bg,
    animate_fg=animate_fg,
)
