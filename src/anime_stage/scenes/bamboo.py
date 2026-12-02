"""Firefly Bamboo Forest: moonlit layered bamboo stalks, mossy path, fireflies & mist."""

from __future__ import annotations

import math

import numpy as np

from anime_stage.scenes.base import RGB, Painter, SceneDef, Static, composite_fg, scaled_count
from anime_stage.scenes.weather import Fireflies, Mist, Petals

GROUND = 140


def _stalk(
    p: Painter,
    x: float,
    width: float,
    lean: float,
    body: RGB,
    lit: RGB,
    node: RGB,
    seed: int,
    leaves: RGB = None,
    fg: bool = False,
    bottom: float = GROUND + 1,
) -> None:
    top = -4.0
    p.stroke([(x, bottom), (x + lean, top)], width, body, fg)
    p.stroke([(x + width * 0.3, bottom), (x + lean + width * 0.3, top)], max(0.6, width * 0.22), lit, fg)
    rng = np.random.default_rng(seed)
    y = bottom - rng.uniform(6, 16)
    while y > top:
        f = (bottom - y) / (bottom - top)
        nx = x + lean * f
        p.rect(nx - width / 2 - 0.4, y, nx + width / 2 + 0.4, y + 0.9, node, fg)
        if leaves is not None and rng.random() < 0.45 and y < 100:
            side = 1 if rng.random() < 0.5 else -1
            for k in range(3):
                ang = side * (0.35 + 0.35 * k) + (math.pi if side < 0 else 0)
                L = rng.uniform(7, 12)
                ex = nx + math.cos(ang) * L * side * side
                ey = y + abs(math.sin(ang)) * L * 0.6 + 1.5
                p.stroke([(nx, y), (ex, ey)], [1.6, 0.6], leaves, fg)
        y -= rng.uniform(13, 20)


def build(h: int, w: int) -> Static:
    p = Painter(h, w)
    p.gradient(0, GROUND, [(0.0, (6, 16, 26)), (0.45, (12, 34, 42)), (0.85, (28, 62, 62)), (1.0, (48, 88, 78))], band=10)
    p.glow(218, 26, 34, (110, 168, 150), 0.38, steps=4)
    p.disc(218, 26, 8, (226, 246, 226))
    p.disc(219, 27, 6.5, (200, 230, 210))
    p.snapshot_sky()

    rng = np.random.default_rng(77)
    # Far stalks: thin, hazy.
    for k in range(30):
        x = rng.uniform(-4, 324)
        _stalk(p, x, rng.uniform(1.6, 2.6), rng.uniform(-3, 3), (38, 74, 68), (54, 96, 84), (30, 60, 56), seed=k)
    # Depth haze.
    p.rect(0, 0, 320, GROUND, (40, 80, 72), alpha=0.18)
    # Mid stalks frame the sides, keeping the centre open.
    mids = [8, 26, 44, 66, 90, 232, 252, 274, 296, 314, 140, 186]
    for k, x in enumerate(mids):
        wdt = rng.uniform(3.6, 5.4) if x not in (140, 186) else 2.8
        _stalk(
            p, x, wdt, rng.uniform(-4, 4), (22, 56, 40), (76, 136, 92), (16, 40, 30), seed=100 + k, leaves=(32, 82, 52)
        )
    # Ground: moss with a soft trodden path.
    p.gradient(GROUND, 180, [(0.0, (46, 76, 54)), (0.5, (32, 56, 42)), (1.0, (20, 36, 28))], band=9)
    p.rect(0, GROUND, 320, GROUND + 1, (70, 104, 72))
    yy = np.arange(p.h)[:, None]
    xx = np.arange(p.w)[None, :]
    f = np.clip((yy - p.y(GROUND)) / max(1.0, p.y(180 - GROUND)), 0, 1)
    cxp = p.x(160) + np.sin(f * 2.4) * p.x(14)
    half = p.x(16) + f * p.x(62)
    path = (np.abs(xx - cxp) < half) & (yy > p.Y(GROUND))
    p.paint(path, (84, 98, 74), alpha=0.55)
    if p.detailed:
        p.speckle(GROUND + 2, 180, 50, [(70, 112, 70), (24, 44, 32)], seed=8, size=(1, 2), avoid=(110, 210))
        p.speckle(GROUND + 4, 180, 14, [(120, 126, 108), (90, 96, 84)], seed=9, size=(2, 1), x0=100, x1=220)

    # Near stalks in front of the characters (static foreground framing).
    near_body, near_lit, near_node = (12, 30, 22), (52, 98, 68), (6, 18, 14)
    _stalk(p, 3, 9, 2, near_body, near_lit, near_node, seed=900, leaves=(20, 48, 32), fg=True, bottom=182)
    _stalk(p, 316, 11, -3, near_body, near_lit, near_node, seed=901, leaves=(20, 48, 32), fg=True, bottom=182)

    st = p.finish()
    st.data["mist"] = Mist(h, w, seed=4, y0=p.Y(118), y1=p.Y(150), color=(140, 190, 170), alpha=0.22, speed=3.0, kx=p.kx)
    st.data["ff_bg"] = Fireflies(
        st.s, scaled_count(26, st, 5), seed=11, region=(0, w, p.y(40), p.y(170)), color=(190, 255, 120), drift=12, speed=0.8
    )
    st.data["ff_fg"] = Fireflies(
        st.s, scaled_count(6, st, 1), seed=12, region=(0, w, p.y(90), p.y(176)), color=(220, 255, 150), drift=18, speed=0.7
    )
    st.data["leaves"] = Petals(
        h, w, st.s, scaled_count(8, st, 2), seed=13, colors=[(70, 130, 80), (110, 150, 80)], wind=0.6, fall=0.6
    )
    return st


def animate_bg(canvas: np.ndarray, st: Static, t: float) -> None:
    st.data["mist"].draw(canvas, t)
    st.data["ff_bg"].draw(canvas, t)


def animate_fg(canvas: np.ndarray, st: Static, t: float) -> None:
    composite_fg(canvas, st)
    st.data["leaves"].draw(canvas, t)
    st.data["ff_fg"].draw(canvas, t)


SCENE = SceneDef(
    id="bamboo",
    name="Firefly Bamboo",
    description="Moonlit bamboo grove, mossy path, drifting mist & fireflies",
    ground_ratio=0.78,
    key_light=(176, 240, 196),
    light_dir=1,
    ambient=(160, 198, 186),
    build=build,
    animate_bg=animate_bg,
    animate_fg=animate_fg,
)
