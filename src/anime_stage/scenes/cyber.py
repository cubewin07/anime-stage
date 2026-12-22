"""Cyber Rain: hazy far skyline, neon-signed towers framing a wet reflective street."""

from __future__ import annotations

import math
import numpy as np

from anime_stage.scenes.base import (
    RGB,
    Painter,
    SceneDef,
    Static,
    composite_fg,
    mix,
    scaled_count,
    shade,
)
from anime_stage.scenes.props import glyph_sign, rect_indices, reflection
from anime_stage.scenes.weather import Rain, Ripples

GROUND = 137
PINK: RGB = (255, 72, 176)
CYAN: RGB = (64, 228, 255)
AMBER: RGB = (255, 176, 64)
ASPHALT_TOP: RGB = (26, 24, 50)

def _tower(p: Painter, x0: float, top: float, x1: float, seed: int, lit_side: RGB, density: float) -> None:
    body = (16, 16, 38)
    p.rect(x0, top, x1, GROUND, body)
    p.rect(x0, top, x1, top + 2, (28, 26, 58))
    p.rect(x1 - 1, top, x1, GROUND, lit_side)
    rng = np.random.default_rng(seed)
    cols = [(255, 200, 130), (120, 210, 255), (230, 120, 210), (70, 70, 120)]
    weights = [0.35, 0.25, 0.1, 0.3]
    y = top + 6
    while y < GROUND - 8:
        x = x0 + 3
        while x < x1 - 4:
            if rng.random() < density:
                c = cols[int(rng.choice(4, p=weights))]
                p.rect(x, y, x + 2, y + 3, shade(c, 0.85))
            x += 5
        y += 7


def build(h: int, w: int) -> Static:
    p = Painter(h, w)
    p.gradient(0, GROUND, [(0.0, (6, 8, 24)), (0.4, (14, 12, 44)), (0.74, (40, 20, 78)), (1.0, (98, 36, 106))], band=10)
    p.snapshot_sky()

    # Far skyline: low-contrast haze with sparse dim windows.
    rng = np.random.default_rng(3)
    x = -4.0
    antennas = []
    while x < 324:
        bw = rng.uniform(12, 28)
        top = GROUND - rng.uniform(26, 78)
        p.rect(x, top, x + bw, GROUND, (40, 30, 78))
        p.rect(x, top, x + bw, top + 1, (60, 44, 104))
        if rng.random() < 0.3:
            ax = x + bw * 0.5
            p.rect(ax, top - 8, ax + 1, top, (48, 36, 90))
            antennas.append((p.X(ax), p.Y(top - 8)))
        for wy in np.arange(top + 4, GROUND - 3, 5):
            for wx in np.arange(x + 2, x + bw - 2, 4):
                if rng.random() < 0.16:
                    p.rect(wx, wy, wx + 1.4, wy + 2, (104, 88, 166))
        x += bw + rng.uniform(-2, 3)

    # Mid towers framing the view.
    _tower(p, -2, 26, 40, 11, (52, 40, 96), 0.4)
    _tower(p, 34, 60, 82, 12, (60, 70, 120), 0.35)
    _tower(p, 240, 46, 284, 13, (40, 90, 130), 0.35)
    _tower(p, 280, 16, 322, 14, (40, 90, 130), 0.4)
    # Rooftop clutter.
    p.rect(8, 18, 22, 26, (22, 22, 48))
    p.rect(292, 8, 296, 16, (22, 22, 48))

    # Neon signs (glow first, then tubes).
    p.glow(53, 92, 26, PINK, 0.32, steps=3)
    p.glow(266, 82, 26, CYAN, 0.3, steps=3)
    p.glow(302, 104, 18, AMBER, 0.3, steps=3)
    pink = glyph_sign(p, 48, 66, 6, PINK, seed=1)
    cyan = glyph_sign(p, 262, 56, 7, CYAN, seed=2)
    amber = glyph_sign(p, 286, 100, 4, AMBER, seed=3, vertical=False)
    # Horizontal neon strip on the left tower.
    p.rect(34, 58, 82, 59, (255, 110, 200))

    # Street: curb, sidewalk and wet asphalt with neon reflections.
    p.gradient(GROUND, 180, [(0.0, ASPHALT_TOP), (1.0, (10, 10, 24))], band=9)
    p.rect(0, GROUND, 320, GROUND + 3, (44, 40, 82))
    p.rect(0, GROUND, 320, GROUND + 1, (74, 70, 126))
    p.rect(0, GROUND + 3, 320, GROUND + 4, (14, 12, 30))
    reflection(p, 48, 58, GROUND + 4, PINK, 0.42, 1)
    reflection(p, 262, 272, GROUND + 4, CYAN, 0.42, 2)
    reflection(p, 286, 316, GROUND + 4, AMBER, 0.3, 3)
    reflection(p, 34, 82, GROUND + 4, (255, 110, 200), 0.12, 4)
    for dx in range(0, 320, 34):
        p.rect(dx + 6, 163, dx + 22, 164, (54, 52, 88))

    st = p.finish()
    # Flickering sign: remember tube pixels and their on/off colours.
    st.data["pink_idx"] = rect_indices(pink, h, w)
    st.data["pink_off"] = np.array(mix(PINK, (40, 14, 40), 0.75), np.uint8)
    # Blinking windows on the mid towers.
    rng = np.random.default_rng(9)
    wins = []
    for _ in range(scaled_count(14, st, 3)):
        side = rng.random() < 0.5
        wx = rng.uniform(4, 76) if side else rng.uniform(244, 316)
        wy = rng.uniform(64, 128)
        wins.append((p.X(wx), p.Y(wy), max(1, p.R(2)), max(1, p.R(3))))
    st.data["wins"] = wins
    st.data["win_ph"] = rng.uniform(0, 6.28, len(wins))
    st.data["antennas"] = antennas
    st.data["rain"] = Rain(h, w, st.s, scaled_count(150, st, 28), seed=404, color=(140, 160, 226), alpha=0.5)
    st.data["ripples"] = Ripples(
        st.s, scaled_count(16, st, 4), seed=5, region=(0, w, p.y(GROUND + 6), h - 1), color=(120, 140, 210), alpha=0.5
    )
    return st


def animate_bg(canvas: np.ndarray, st: Static, t: float) -> None:
    # Pink sign buzz: brief stutters.
    ph = (t * 0.55) % 1.0
    if ph < 0.05 or 0.09 < ph < 0.12:
        canvas.reshape(-1, 3)[st.data["pink_idx"]] = st.data["pink_off"]
    # Windows switching on and off.
    for (x, y, ww, hh), ph in zip(st.data["wins"], st.data["win_ph"]):
        on = math.sin(t * 0.9 + ph) > 0.2
        canvas[y : y + hh, x : x + ww] = (255, 206, 140) if on else (34, 32, 64)
    # Aviation lights on far antennas.
    blink = (t % 1.6) < 0.5
    if blink:
        for ax, ay in st.data["antennas"]:
            if 0 <= ay < st.h and 0 <= ax < st.w:
                canvas[ay, ax] = (255, 60, 70)
    st.data["ripples"].draw(canvas, t)


def animate_fg(canvas: np.ndarray, st: Static, t: float) -> None:
    composite_fg(canvas, st)
    st.data["rain"].draw(canvas, t)


SCENE = SceneDef(
    id="cyber",
    name="Cyber Rain",
    description="Neon-signed towers, hazy skyline, rain and wet reflective street",
    ground_ratio=0.76,
    key_light=(96, 226, 255),
    light_dir=1,
    ambient=(166, 160, 214),
    build=build,
    animate_bg=animate_bg,
    animate_fg=animate_fg,
)
