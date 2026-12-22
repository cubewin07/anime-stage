"""Starry Rooftop: moonlit school rooftop, chain-link fence, distant city lights."""

from __future__ import annotations

import numpy as np

from anime_stage.scenes.base import Painter, SceneDef, Static, blend_points, composite_fg, scaled_count
from anime_stage.scenes.weather import Clouds, Stars

GROUND = 137
PARAPET = 126
MOON = (60.0, 34.0)


def build(h: int, w: int) -> Static:
    p = Painter(h, w)
    p.gradient(0, GROUND, [(0.0, (6, 10, 30)), (0.45, (14, 24, 62)), (0.8, (32, 50, 100)), (1.0, (66, 84, 132))], band=10)
    mx, my = MOON
    p.glow(mx, my, 40, (90, 116, 180), 0.35, steps=4)
    p.disc(mx, my, 11, (236, 240, 255))
    p.disc(mx + 1.5, my + 1.5, 9.5, (214, 222, 246))
    p.disc(mx - 3, my - 2, 2.2, (196, 204, 234))
    p.disc(mx + 4, my + 3, 1.6, (196, 204, 234))
    p.disc(mx - 1, my + 5, 1.2, (196, 204, 234))
    p.snapshot_sky()
    yy, xx = np.ogrid[0 : p.h, 0 : p.w]
    star_mask = (xx - p.x(mx)) ** 2 + (yy - p.y(my)) ** 2 > p.r(18) ** 2

    # Distant city skyline peeking over the parapet.
    rng = np.random.default_rng(21)
    x = -2.0
    lights = []
    while x < 322:
        bw = rng.uniform(6, 16)
        top = PARAPET - rng.uniform(4, 18)
        p.rect(x, top, x + bw, PARAPET, (26, 34, 66))
        for wy in np.arange(top + 2, PARAPET - 1, 3):
            for wx in np.arange(x + 1, x + bw - 1, 3):
                if rng.random() < 0.2:
                    c = (255, 214, 150) if rng.random() < 0.6 else (190, 214, 255)
                    if 0 <= p.Y(wy) < p.h and 0 <= p.X(wx) < p.w:
                        lights.append((p.Y(wy), p.X(wx)))
                    p.rect(wx, wy, wx + 1, wy + 1, tuple(int(v * 0.75) for v in c))
        x += bw + rng.uniform(0, 3)
    # Radio tower with aviation light.
    p.rect(214, 82, 216, PARAPET, (30, 38, 72))
    p.stroke([(209, PARAPET), (215, 84), (221, PARAPET)], 1, (30, 38, 72))

    # Chain-link fence (light mesh only on large canvases).
    fence_top = 92.0
    post, rail = (58, 66, 102), (84, 94, 136)
    if p.detailed:
        fy0, fy1 = p.Y(fence_top), p.Y(PARAPET)
        sub = p.img[fy0:fy1]
        yy2, xx2 = np.mgrid[fy0:fy1, 0 : p.w]
        cell = max(3, p.R(5))
        mesh = (((xx2 + yy2) % cell) == 0) | (((xx2 - yy2) % cell) == 0)
        sub[mesh] = (sub[mesh].astype(np.float32) * 0.45 + np.array(post, np.float32) * 0.55).astype(np.uint8)
    for fx in range(0, 330, 46):
        p.rect(fx - 1, fence_top - 2, fx + 1.5, PARAPET, post)
        p.rect(fx - 1, fence_top - 2, fx, PARAPET, rail)
    p.rect(0, fence_top - 2, 320, fence_top, rail)
    p.rect(0, fence_top + 16, 320, fence_top + 17, post)

    # Stairwell block framing the right side (moonlit from the left).
    p.rect(262, 66, 322, GROUND, (40, 46, 76))
    p.rect(262, 66, 264, GROUND, (92, 102, 146))
    p.rect(258, 62, 322, 67, (60, 68, 104))
    p.rect(258, 62, 322, 63, (116, 126, 170))
    p.rect(278, 92, 296, GROUND, (28, 32, 56))
    p.rect(278, 92, 279, GROUND, (70, 78, 116))
    p.rect(291, 112, 293, 114, (150, 156, 190))
    p.rect(300, 76, 312, 84, (255, 214, 150))
    p.rect(300, 76, 312, 77, (200, 164, 120))
    # Water tank on the stairwell roof.
    p.rect(286, 40, 312, 62, (48, 56, 90))
    p.rect(286, 40, 288, 62, (104, 114, 160))
    p.rect(284, 38, 314, 41, (66, 74, 112))
    for lx in (290, 308):
        p.rect(lx, 54, lx + 1, 62, (30, 34, 58))

    # Parapet wall.
    p.rect(0, PARAPET, 320, GROUND, (70, 78, 114))
    p.rect(0, PARAPET, 320, PARAPET + 1, (128, 138, 180))
    p.rect(0, GROUND - 2, 320, GROUND, (52, 58, 90))
    for sx in range(18, 260, 40):
        p.rect(sx, PARAPET + 1, sx + 1, GROUND - 2, (58, 64, 98))

    # Concrete floor with gentle perspective seams.
    p.gradient(GROUND, 180, [(0.0, (60, 66, 98)), (0.5, (44, 50, 78)), (1.0, (30, 34, 56))], band=9)
    p.rect(0, GROUND, 320, GROUND + 1, (38, 42, 66))
    vx = 160.0
    for k in range(-5, 6):
        x0 = vx + k * 34
        x1 = vx + k * 78
        p.line_px(p.x(x0), p.y(GROUND + 1), p.x(x1), p.h - 1, (52, 58, 88))
    for yr in (148, 162):
        p.rect(0, yr, 320, yr + 1, (52, 58, 88))
    if p.detailed:
        p.speckle(GROUND + 2, 180, 30, [(70, 76, 108), (36, 40, 64)], seed=4)

    st = p.finish()
    st.data["stars"] = Stars(h, w, st.s, scaled_count(110, st, 22), seed=505, y1=p.Y(100), sky_mask=st.sky_mask & star_mask)
    st.data["clouds"] = Clouds(
        h, w, seed=8, base_y=58, count=3, tones=((40, 52, 96), (66, 82, 130), (118, 132, 180)), size=5.5, speed=3.0, alpha=0.85
    )
    rng = np.random.default_rng(31)
    if lights:
        pick = rng.choice(len(lights), size=min(len(lights), 10), replace=False)
        st.data["city"] = np.array([lights[i] for i in pick], dtype=np.int64)
    else:
        st.data["city"] = np.zeros((0, 2), np.int64)
    st.data["city_ph"] = rng.uniform(0, 6.28, len(st.data["city"]))
    st.data["tower"] = (p.Y(81), p.X(215))
    return st


def _shooting_star(canvas: np.ndarray, st: Static, t: float) -> None:
    cyc = t % 5.5
    if cyc > 1.0:
        return
    f = cyc / 1.0
    k = st.w / 320.0
    sx = (150 + f * 120) * k
    sy = (14 + f * 36) * st.h / 180.0
    n = max(3, int(14 * st.s))
    off = np.arange(n, dtype=np.float32)
    xs = np.round(sx - off * 2.0 * st.s)
    ys = np.round(sy - off * 0.6 * st.s)
    a = (1.0 - off / n) * (1.0 - f) ** 0.5
    blend_points(canvas, ys, xs, (230, 240, 255), a, st.sky_mask)


def animate_bg(canvas: np.ndarray, st: Static, t: float) -> None:
    st.data["stars"].draw(canvas, t)
    st.data["clouds"].draw(canvas, t, st.sky_mask)
    _shooting_star(canvas, st, t)
    city = st.data["city"]
    if len(city):
        on = np.sin(t * 1.3 + st.data["city_ph"]) > -0.3
        canvas[city[on, 0], city[on, 1]] = (255, 226, 170)
    if (t % 1.4) < 0.6:
        y, x = st.data["tower"]
        if 0 <= y < st.h and 0 <= x < st.w:
            canvas[y, x] = (255, 70, 80)


def animate_fg(canvas: np.ndarray, st: Static, t: float) -> None:
    composite_fg(canvas, st)


SCENE = SceneDef(
    id="rooftop",
    name="Starry Rooftop",
    description="Moonlit school rooftop, chain-link fence, twinkling stars & shooting star",
    ground_ratio=0.76,
    key_light=(188, 208, 255),
    light_dir=-1,
    ambient=(172, 184, 228),
    build=build,
    animate_bg=animate_bg,
    animate_fg=animate_fg,
)
