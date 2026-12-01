"""Sakura Twilight: dusk sky, layered hazy mountains, blossom trees, stone lanterns."""

from __future__ import annotations

import numpy as np

from anime_stage.scenes.base import Painter, SceneDef, Static, composite_fg, scaled_count
from anime_stage.scenes.props import stone_lantern
from anime_stage.scenes.weather import Clouds, LanternGlow, Petals, Stars

GROUND = 137
BLOSSOM = ((168, 70, 124), (222, 118, 166), (255, 186, 212))
TRUNK = (48, 28, 54)
TRUNK_LIT = (98, 58, 92)


def _blossom_canopy(p: Painter, cx: float, cy: float, rx: float, ry: float, n: int, seed: int, size: float) -> None:
    p.foliage(cx, cy, rx, ry, n, seed, size, BLOSSOM, (-0.6, -0.8), fringe=int(n * 1.5))


def build(h: int, w: int) -> Static:
    p = Painter(h, w)
    p.gradient(
        0,
        GROUND,
        [(0.0, (24, 20, 62)), (0.32, (50, 34, 94)), (0.6, (108, 56, 122)), (0.84, (198, 100, 132)), (1.0, (242, 152, 140))],
        band=10,
    )
    # Crescent moon with stepped halo.
    mx, my = 232.0, 30.0
    p.glow(mx, my, 26, (176, 128, 196), 0.32, steps=3)
    pre = p.img.copy()
    p.disc(mx, my, 9.5, (255, 240, 222))
    p.disc(mx + 1.5, my + 1.5, 7.0, (255, 226, 206))
    cut = np.zeros((p.h, p.w), bool)
    yy, xx = np.ogrid[0 : p.h, 0 : p.w]
    cut |= (xx - p.x(mx - 4.5)) ** 2 + (yy - p.y(my - 3.0)) ** 2 <= p.r(8.6) ** 2
    p.img[cut] = pre[cut]
    p.snapshot_sky()
    star_mask = np.ones((p.h, p.w), bool)
    star_mask[(xx - p.x(mx)) ** 2 + (yy - p.y(my)) ** 2 <= p.r(14) ** 2] = False

    # Far ranges (atmospheric, lit from the left).
    peak = lambda x: 26.0 * np.exp(-(((x - 104.0) / 46.0) ** 2))
    far = p.ridge(118, 16, 90, seed=11, shape=peak)
    m = p.silhouette(far, GROUND, (160, 88, 136))
    p.rim(m, (212, 124, 152), light_dir=-1)
    mid = p.ridge(130, 14, 50, seed=23)
    m = p.silhouette(mid, GROUND, (104, 56, 112))
    p.rim(m, (146, 78, 132), light_dir=-1)
    hills = p.ridge(136, 7, 34, seed=37)
    p.silhouette(hills, GROUND, (66, 38, 86))
    # Distant blossom trees on the hills.
    rng = np.random.default_rng(5)
    for x in (128, 150, 176, 196, 214):
        bx = x + rng.uniform(-4, 4)
        p.puff(bx, 131 - rng.uniform(0, 3), 3.4, ((112, 56, 112), (150, 76, 132), (190, 104, 152)))

    # Ground: calm banded meadow with a soft path.
    p.gradient(GROUND, 180, [(0.0, (84, 52, 100)), (0.5, (60, 38, 78)), (1.0, (40, 26, 56))], band=9)
    p.rect(0, GROUND, 320, GROUND + 1, (122, 74, 122))
    yy2 = np.arange(p.h)[:, None]
    xx2 = np.arange(p.w)[None, :]
    f = np.clip((yy2 - p.y(GROUND)) / max(1.0, p.y(180 - GROUND)), 0, 1)
    cxp = p.x(160) + f * p.x(-10)
    half = p.x(22) + f * p.x(80)
    path = (np.abs(xx2 - cxp) < half) & (yy2 > p.Y(GROUND))
    p.paint(path, (104, 70, 112), alpha=0.45)
    if p.detailed:
        p.speckle(GROUND + 3, 180, 26, [(130, 92, 132), (70, 46, 86)], seed=7, x0=90, x1=230)
        p.speckle(GROUND + 2, 180, 40, [(236, 150, 186), (200, 112, 156)], seed=8, avoid=(110, 210))
        p.speckle(GROUND + 2, 180, 30, [(48, 30, 66)], seed=9, size=(1, 2), avoid=(100, 220))

    # Big framing blossom tree (left) and smaller one (right).
    p.stroke([(14, 182), (20, 150), (18, 122), (30, 92), (44, 64), (56, 40)], [15, 12, 10, 8, 6, 4], TRUNK)
    p.stroke([(9, 182), (14, 150), (13, 122)], [3, 2.5, 2], TRUNK_LIT)
    for br in ([(26, 102), (8, 84), (-4, 76)], [(40, 70), (76, 50), (106, 44)], [(48, 56), (32, 28)], [(54, 42), (66, 16)]):
        p.stroke(br, [4, 2.5, 1.5], TRUNK)
    _blossom_canopy(p, 44, 28, 68, 32, 60, seed=3, size=8)
    _blossom_canopy(p, 100, 44, 20, 8, 14, seed=4, size=6)
    p.stroke([(306, 182), (302, 140), (304, 100), (296, 72)], [10, 8, 6, 4], TRUNK)
    p.stroke([(300, 96), (278, 70)], [3, 1.5], TRUNK)
    _blossom_canopy(p, 298, 48, 32, 20, 34, seed=6, size=7)

    lights = [stone_lantern(p, 84, GROUND + 4), stone_lantern(p, 248, GROUND + 4)]

    st = p.finish()
    st.data["stars"] = Stars(h, w, st.s, scaled_count(70, st, 14), seed=101, y1=p.Y(88), sky_mask=st.sky_mask & star_mask)
    st.data["clouds"] = Clouds(
        h, w, seed=17, base_y=82, count=4, tones=((150, 78, 130), (178, 94, 140), (206, 122, 152)), size=4.0, speed=2.5
    )
    st.data["glow"] = LanternGlow([(x, y, p.r(15), (255, 196, 140)) for x, y in lights], seed=1, strength=0.45)
    st.data["petals"] = Petals(
        h, w, st.s, scaled_count(46, st, 8), seed=202, colors=[(255, 186, 214), (246, 150, 192), (255, 222, 236)]
    )
    return st


def animate_bg(canvas: np.ndarray, st: Static, t: float) -> None:
    st.data["stars"].draw(canvas, t)
    st.data["clouds"].draw(canvas, t, st.sky_mask)
    st.data["glow"].draw(canvas, t)


def animate_fg(canvas: np.ndarray, st: Static, t: float) -> None:
    composite_fg(canvas, st)
    st.data["petals"].draw(canvas, t)


SCENE = SceneDef(
    id="sakura",
    name="Sakura Twilight",
    description="Dusk sky, hazy layered peaks, blossom trees, stone lanterns & drifting petals",
    ground_ratio=0.76,
    key_light=(255, 178, 162),
    light_dir=-1,
    ambient=(232, 206, 236),
    build=build,
    animate_bg=animate_bg,
    animate_fg=animate_fg,
)
