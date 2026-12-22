"""Shrine Dawn: misty layered peaks, sunrise behind a vermilion torii, cedar framing."""

from __future__ import annotations

import numpy as np

from anime_stage.scenes.base import Painter, SceneDef, Static, composite_fg, scaled_count
from anime_stage.scenes.props import stone_lantern
from anime_stage.scenes.weather import Fireflies, Mist, Petals

GROUND = 137
VERM = (204, 62, 46)
VERM_LIT = (240, 116, 76)
VERM_SH = (146, 38, 40)
CAP = (42, 28, 34)
CEDAR = ((26, 52, 50), (40, 74, 64), (66, 102, 80))


def _cedar(p: Painter, x: float, top: float, bottom: float, width: float, seed: int) -> None:
    p.stroke([(x, bottom), (x, top + 10)], [4, 2.5], (52, 36, 34))
    tiers = 6
    for k in range(tiers):
        f = k / (tiers - 1)
        cy = bottom - 24 - (bottom - 24 - top) * f
        rx = width * (1.0 - 0.75 * f)
        p.foliage(x, cy, rx, 5 + 3 * (1 - f), int(6 + 6 * (1 - f)), seed + k, 5.5 - 2 * f, CEDAR, (0.6, -0.8))


def _torii(p: Painter) -> None:
    # Pillars (slightly tapered) with dark nemaki bases.
    for px in (124.0, 196.0):
        p.stroke([(px, GROUND - 4), (px, 61)], [7.5, 6.5], VERM)
        p.stroke([(px - 3.0, GROUND - 4), (px - 2.6, 61)], 1.2, VERM_LIT)
        p.stroke([(px + 3.0, GROUND - 4), (px + 2.6, 61)], 1.2, VERM_SH)
        p.rect(px - 4.4, GROUND - 7, px + 4.4, GROUND + 1, CAP)
    # Nuki (lower tie beam) and gakuzuka (centre strut).
    p.rect(110, 74, 210, 79, VERM)
    p.rect(110, 78, 210, 79, VERM_SH)
    p.rect(157, 62, 163, 74, VERM)
    p.rect(157, 62, 158, 74, VERM_LIT)
    # Shimaki + kasagi with gently upturned ends.
    p.rect(108, 57, 212, 62, VERM)
    p.rect(108, 61, 212, 62, VERM_SH)
    p.rect(104, 52, 216, 57, CAP)
    p.rect(98, 50, 106, 54, CAP)
    p.rect(214, 50, 222, 54, CAP)
    p.rect(95, 48, 100, 51, CAP)
    p.rect(220, 48, 225, 51, CAP)
    p.rect(104, 52, 216, 53, (92, 60, 60))


def build(h: int, w: int) -> Static:
    p = Painter(h, w)
    p.gradient(
        0,
        GROUND,
        [(0.0, (30, 64, 90)), (0.34, (70, 118, 128)), (0.66, (164, 180, 156)), (0.86, (244, 204, 152)), (1.0, (255, 226, 172))],
        band=10,
    )
    p.glow(160, 96, 64, (255, 222, 164), 0.42, steps=4)
    p.disc(160, 96, 15, (255, 240, 196))
    p.disc(161, 97, 12, (255, 230, 170))
    p.snapshot_sky()

    far = p.ridge(114, 20, 80, seed=41, shape=lambda x: 14 * np.exp(-((x - 250) / 40) ** 2) - 6 * np.exp(-((x - 160) / 30) ** 2))
    m = p.silhouette(far, GROUND, (136, 164, 156))
    p.rim(m, (206, 210, 180), light_dir=0)
    mid = p.ridge(122, 16, 46, seed=42, shape=lambda x: 8 * np.exp(-((x - 60) / 36) ** 2))
    m = p.silhouette(mid, GROUND, (98, 130, 124))
    p.rim(m, (150, 170, 150), light_dir=0)
    # Static mist veil over the far ranges.
    p.rect(0, 116, 320, GROUND, (210, 214, 196), alpha=0.22)
    trees = p.ridge(133, 9, 7, seed=43, octaves=2)
    p.silhouette(trees, GROUND, (56, 88, 80))

    # Ground: gravel, with a stone approach path into the gate.
    p.gradient(GROUND, 180, [(0.0, (120, 126, 106)), (0.5, (96, 104, 90)), (1.0, (72, 80, 70))], band=9)
    yy = np.arange(p.h)[:, None]
    xx = np.arange(p.w)[None, :]
    f = np.clip((yy - p.y(GROUND)) / max(1.0, p.y(180 - GROUND)), 0, 1)
    half = p.x(30) + f * p.x(66)
    path = (np.abs(xx - p.x(160)) < half) & (yy >= p.Y(GROUND))
    p.paint(path, (176, 166, 144))
    edge = path & ~(np.abs(xx - p.x(160)) < half - max(1, p.R(1.5)))
    p.paint(edge, (138, 130, 114))
    # Perspective seams on the path.
    rows = [GROUND + d for d in (4, 9, 15, 22, 30, 39)]
    for k, r in enumerate(rows):
        p.paint(path & (yy == p.Y(r)), (146, 138, 120))
    if p.detailed:
        p.speckle(GROUND + 2, 180, 50, [(140, 146, 124), (80, 88, 76)], seed=5, avoid=(70, 250))
    p.rect(0, GROUND, 320, GROUND + 1, (146, 150, 124))

    far_snap = p.img.copy()
    _torii(p)
    lantern_tones = ((150, 150, 132), (100, 104, 94), (196, 194, 172))
    stone_lantern(p, 74, GROUND + 6, lantern_tones, (255, 226, 160))
    stone_lantern(p, 246, GROUND + 6, lantern_tones, (255, 226, 160))
    _cedar(p, 14, 6, GROUND + 2, 26, seed=60)
    _cedar(p, 306, 14, GROUND + 2, 24, seed=70)
    _cedar(p, 40, 52, GROUND, 14, seed=80)

    far_mask = np.all(p.img == far_snap, axis=-1)
    st = p.finish()
    st.data["mist"] = Mist(
        h, w, seed=3, y0=p.Y(100), y1=p.Y(134), color=(236, 232, 214), alpha=0.32, speed=4.0, kx=p.kx, mask=far_mask
    )
    st.data["motes"] = Fireflies(
        st.s, scaled_count(14, st, 3), seed=606, region=(p.x(40), p.x(280), p.y(60), p.y(150)), color=(170, 140, 60), drift=12, speed=0.6
    )
    st.data["leaves"] = Petals(
        h, w, st.s, scaled_count(12, st, 3), seed=707, colors=[(214, 150, 64), (190, 86, 52), (120, 150, 70)], wind=1.4, fall=0.7
    )
    return st


def animate_bg(canvas: np.ndarray, st: Static, t: float) -> None:
    st.data["mist"].draw(canvas, t)
    st.data["motes"].draw(canvas, t)


def animate_fg(canvas: np.ndarray, st: Static, t: float) -> None:
    composite_fg(canvas, st)
    st.data["leaves"].draw(canvas, t)


SCENE = SceneDef(
    id="shrine",
    name="Shrine Dawn",
    description="Sunrise behind a vermilion torii, misty peaks, cedars & drifting leaves",
    ground_ratio=0.76,
    key_light=(255, 214, 160),
    light_dir=1,
    ambient=(236, 232, 214),
    build=build,
    animate_bg=animate_bg,
    animate_fg=animate_fg,
)
