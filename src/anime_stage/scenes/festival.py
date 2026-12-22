"""Night Festival: lantern strings, striped food stalls, pagoda silhouette, fireworks."""

from __future__ import annotations

import numpy as np

from anime_stage.scenes.base import RGB, Painter, SceneDef, Static, composite_fg, scaled_count, shade
from anime_stage.scenes.props import chochin
from anime_stage.scenes.weather import Fireflies, Fireworks, LanternGlow, Stars

GROUND = 140
RED: RGB = (222, 62, 54)
CREAM: RGB = (246, 222, 168)
WOOD: RGB = (112, 68, 46)
WOOD_LIT: RGB = (176, 112, 70)


def _pagoda(p: Painter, cx: float, base: float, col: RGB, rim: RGB) -> None:
    """Tiered pagoda silhouette with flared, upturned eaves."""
    for k in range(4):
        y = base - 14 - k * 12
        half = 26 - k * 4.5
        body = half * 0.42
        p.rect(cx - body, y, cx + body, y + 12, col)
        p.rect(cx - half, y - 3, cx + half, y + 1, col)
        p.rect(cx - half * 0.8, y - 5, cx + half * 0.8, y - 2, col)
        p.rect(cx - half - 3, y - 5, cx - half + 1, y - 2, col)
        p.rect(cx + half - 1, y - 5, cx + half + 3, y - 2, col)
        p.rect(cx - half * 0.8, y - 5, cx + half * 0.8, y - 4, rim)
    tip = base - 14 - 3 * 12 - 5
    p.rect(cx - 0.8, tip - 14, cx + 0.8, tip, col)
    for k in range(3):
        p.rect(cx - 2.2, tip - 4 - k * 3.5, cx + 2.2, tip - 3 - k * 3.5, col)


def _stall(p: Painter, x0: float, x1: float, stripe: RGB, goods_seed: int) -> list:
    top = 94.0
    # Back wall glowing from the stall lights.
    p.rect(x0 + 3, top + 10, x1 - 3, GROUND - 14, (150, 82, 52))
    p.rect(x0 + 3, top + 10, x1 - 3, top + 13, (196, 118, 70))
    # Goods on shelves (abstract colourful masks / toys / sweets).
    rng = np.random.default_rng(goods_seed)
    goods = [(255, 220, 120), (120, 200, 255), (255, 140, 170), (250, 250, 240), (140, 230, 140)]
    for row_y in (top + 15, top + 22):
        x = x0 + 6
        while x < x1 - 8:
            c = goods[int(rng.integers(len(goods)))]
            p.rect(x, row_y, x + 3, row_y + 4, c)
            p.rect(x, row_y + 3, x + 3, row_y + 4, shade(c, 0.7))
            x += 5 + rng.uniform(0, 2)
    # Counter.
    p.rect(x0 + 1, GROUND - 14, x1 - 1, GROUND, WOOD)
    p.rect(x0 + 1, GROUND - 14, x1 - 1, GROUND - 12, WOOD_LIT)
    for sx in np.arange(x0 + 6, x1 - 4, 8):
        p.rect(sx, GROUND - 11, sx + 1, GROUND, shade(WOOD, 0.75))
    p.rect((x0 + x1) / 2 - 12, GROUND - 10, (x0 + x1) / 2 + 12, GROUND - 3, CREAM)
    p.rect((x0 + x1) / 2 - 10, GROUND - 8, (x0 + x1) / 2 - 6, GROUND - 5, RED)
    # Posts.
    for px in (x0 + 1, x1 - 4):
        p.rect(px, top, px + 3, GROUND, (74, 44, 34))
    # Striped awning with a scalloped hem.
    p.rect(x0 - 3, top - 4, x1 + 3, top, (64, 36, 30))
    sw = 6.0
    k = 0
    x = x0 - 3
    while x < x1 + 3:
        c = stripe if k % 2 == 0 else CREAM
        p.rect(x, top, min(x1 + 3, x + sw), top + 8, c)
        p.ellipse(x + sw / 2, top + 8, sw / 2, 2.2, c)
        p.rect(x, top, min(x1 + 3, x + sw), top + 1, shade(c, 1.1))
        x += sw
        k += 1
    # Small eave lanterns.
    lights = []
    for lx in (x0 + 8, x1 - 8):
        chochin(p, lx, top + 14, 2.6, 3.2, RED)
        lights.append((p.x(lx), p.y(top + 14)))
    return lights


def build(h: int, w: int) -> Static:
    p = Painter(h, w)
    p.gradient(0, GROUND, [(0.0, (8, 8, 28)), (0.5, (24, 16, 54)), (0.84, (62, 28, 74)), (1.0, (112, 46, 80))], band=10)
    p.snapshot_sky()

    trees = p.ridge(116, 18, 12, seed=51, octaves=2)
    m = p.silhouette(trees, GROUND, (30, 22, 50))
    p.rim(m, (58, 36, 70), light_dir=0)
    _pagoda(p, 160, 118, (24, 18, 42), (70, 40, 72))
    p.rect(0, 122, 320, GROUND, (40, 26, 52))

    # Ground: packed earth with warm light pools.
    p.gradient(GROUND, 180, [(0.0, (96, 60, 60)), (0.5, (70, 44, 50)), (1.0, (48, 30, 42))], band=9)
    p.rect(0, GROUND, 320, GROUND + 1, (128, 82, 72))
    p.rect(0, GROUND + 1, 320, GROUND + 3, (112, 70, 64))
    if p.detailed:
        p.speckle(GROUND + 2, 180, 40, [(116, 78, 70), (58, 36, 44)], seed=6)

    lights = []
    lights += _stall(p, 4, 92, RED, 1)
    lights += _stall(p, 228, 316, (60, 110, 200), 2)

    # Lantern strings sagging across the top.
    wire = (38, 26, 40)
    p.wire(-10, 18, 330, 18, 26, wire)
    xs, ys = p.catenary(-10, 18, 330, 18, 26)
    lantern_lights = []
    for k, lx in enumerate(np.arange(8.0, 320.0, 24.0)):
        i = int(np.clip(np.searchsorted(xs, p.x(lx)), 0, len(xs) - 1))
        ly = ys[i] / p.ky + 6.5
        chochin(p, lx, ly, 4.0, 5.2, RED if k % 2 == 0 else CREAM)
        lantern_lights.append((p.x(lx), p.y(ly)))
    p.wire(-10, 40, 120, 52, 8, wire)
    p.wire(200, 52, 330, 40, 8, wire)
    for (ax, ay, bx, by, sag) in ((-10, 40, 120, 52, 8), (200, 52, 330, 40, 8)):
        cx_, cy_ = p.catenary(ax, ay, bx, by, sag)
        for lx in np.arange(ax + 14, bx - 4, 18.0):
            i = int(np.clip(np.searchsorted(cx_, p.x(lx)), 0, len(cx_) - 1))
            ly = cy_[i] / p.ky + 4.5
            chochin(p, lx, ly, 2.8, 3.6, CREAM if int(lx) % 2 else RED)
            lantern_lights.append((p.x(lx), p.y(ly)))

    st = p.finish()
    st.data["stars"] = Stars(h, w, st.s, scaled_count(40, st, 10), seed=91, y1=p.Y(70), sky_mask=st.sky_mask)
    st.data["fireworks"] = Fireworks(
        st.s,
        seed=3,
        region=(p.x(70), p.x(250), p.y(34), p.y(64)),
        launch_y=p.y(112),
        palette=[(255, 120, 150), (140, 220, 255), (255, 220, 120), (190, 150, 255)],
        shells=2,
        period=3.4,
        radius=22,
    )
    st.data["glow"] = LanternGlow(
        [(x, y, p.r(12), (255, 170, 104)) for x, y in lantern_lights] + [(x, y, p.r(9), (255, 170, 104)) for x, y in lights],
        seed=4,
        strength=0.34,
        flicker=0.3,
    )
    st.data["embers"] = Fireflies(
        st.s, scaled_count(10, st, 2), seed=12, region=(0, w, p.y(100), p.y(170)), color=(255, 150, 70), drift=14, speed=0.8
    )
    return st


def animate_bg(canvas: np.ndarray, st: Static, t: float) -> None:
    st.data["stars"].draw(canvas, t)
    st.data["fireworks"].draw(canvas, t, st.sky_mask)
    st.data["glow"].draw(canvas, t)


def animate_fg(canvas: np.ndarray, st: Static, t: float) -> None:
    composite_fg(canvas, st)
    st.data["embers"].draw(canvas, t)


SCENE = SceneDef(
    id="festival",
    name="Night Festival",
    description="Summer matsuri: lantern strings, striped food stalls, pagoda & fireworks",
    ground_ratio=0.78,
    key_light=(255, 174, 106),
    light_dir=-1,
    ambient=(220, 184, 196),
    build=build,
    animate_bg=animate_bg,
    animate_fg=animate_fg,
)
