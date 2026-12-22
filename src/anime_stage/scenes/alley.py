"""Rainy Alley: narrow back street, glowing ramen stand, red lantern, wet reflections."""

from __future__ import annotations

import numpy as np

from anime_stage.scenes.base import RGB, Painter, SceneDef, Static, composite_fg, scaled_count, shade
from anime_stage.scenes.props import chochin, glyph_sign, rect_indices, reflection
from anime_stage.scenes.weather import LanternGlow, Rain, Ripples, Steam

GROUND = 140
NOREN: RGB = (178, 42, 44)
WARM: RGB = (255, 196, 120)
COLD: RGB = (120, 206, 255)


def _facade(p: Painter, x0: float, x1: float, top: float, body: RGB, seed: int) -> None:
    p.rect(x0, top, x1, GROUND, body)
    if p.detailed:
        for y in np.arange(top + 3, GROUND, 4.0):
            p.rect(x0, y, x1, y + 0.6, shade(body, 0.86))


def _ramen_stand(p: Painter) -> None:
    x0, x1 = 14.0, 118.0
    # Interior glow + back wall.
    p.rect(x0 + 2, 96, x1 - 2, 124, (150, 86, 52))
    p.rect(x0 + 2, 112, x1 - 2, 124, WARM)
    # Pot, bowls and a ladle silhouette in the warm light.
    p.rect(38, 115, 54, 124, (80, 78, 92))
    p.rect(38, 115, 54, 116, (150, 150, 164))
    p.rect(60, 119, 66, 124, (240, 236, 226))
    p.rect(68, 119, 74, 124, (240, 236, 226))
    p.rect(88, 113, 108, 115, (120, 70, 44))
    # Eave.
    p.rect(x0 - 4, 90, x1 + 4, 96, (58, 36, 32))
    p.rect(x0 - 4, 90, x1 + 4, 91, (110, 72, 56))
    p.rect(x0 - 4, 95, x1 + 4, 96, (34, 22, 22))
    # Noren curtain panels (lit from behind at the hem).
    panels = 5
    pw = (x1 - x0 - 8) / panels
    for k in range(panels):
        px0 = x0 + 4 + k * pw
        p.rect(px0, 96, px0 + pw - 1, 112, NOREN)
        p.rect(px0, 110, px0 + pw - 1, 112, (214, 74, 62))
        p.rect(px0 + pw - 2, 96, px0 + pw - 1, 112, shade(NOREN, 0.7))
    # Abstract white emblem on the centre panel.
    cx = x0 + 4 + 2.5 * pw - 0.5
    p.disc(cx, 103, 4.0, (240, 232, 220))
    p.disc(cx, 103, 2.4, NOREN)
    # Counter.
    p.rect(x0, 124, x1, 127, (196, 138, 86))
    p.rect(x0, 124, x1, 125, (236, 184, 120))
    p.rect(x0, 127, x1, GROUND, (92, 56, 40))
    for sx in np.arange(x0 + 5, x1, 9):
        p.rect(sx, 128, sx + 1, GROUND, (70, 42, 32))
    # Stools.
    for sx in (34, 62, 90):
        p.rect(sx - 1, 132, sx + 1, GROUND, (40, 30, 30))
        p.ellipse(sx, 131, 5, 1.6, (186, 54, 46))


def build(h: int, w: int) -> Static:
    p = Painter(h, w)
    p.gradient(0, GROUND, [(0.0, (10, 10, 28)), (0.5, (26, 22, 54)), (1.0, (64, 42, 84))], band=10)
    p.snapshot_sky()

    # Far end of the alley: distant buildings and a lit cross street.
    rng = np.random.default_rng(14)
    x = 112.0
    while x < 232:
        bw = rng.uniform(12, 22)
        top = rng.uniform(26, 56)
        p.rect(x, top, x + bw, GROUND, (36, 32, 62))
        for wy in np.arange(top + 4, 96, 6):
            for wx in np.arange(x + 2, x + bw - 2, 5):
                if rng.random() < 0.25:
                    p.rect(wx, wy, wx + 2, wy + 2, (150, 120, 120) if rng.random() < 0.6 else (90, 130, 170))
        x += bw
    # Lit cross street at the far end: banded warm haze, a lamp post.
    for k, y in enumerate(np.arange(92, GROUND, 4.0)):
        f = k / 11.0
        p.rect(118, y, 226, y + 4, (int(54 + 90 * f), int(46 + 52 * f), int(78 + 20 * f)))
    p.rect(118, 126, 226, GROUND, (70, 56, 82))
    p.rect(118, 126, 226, 127, (170, 120, 110))
    p.rect(186, 96, 187.5, 126, (40, 34, 56))
    p.rect(182, 94, 192, 96, (40, 34, 56))
    p.glow(187, 97, 12, (255, 220, 170), 0.5, steps=3)
    p.rect(184, 96, 190, 97.5, (255, 236, 200))
    for px, ph in ((150, 14), (160, 12), (208, 13)):
        p.rect(px, 126 - ph, px + 3, 126, (40, 32, 52))
        p.disc(px + 1.5, 126 - ph - 1.5, 1.8, (40, 32, 52))

    # Left building + ramen stand.
    _facade(p, -2, 122, 0, (38, 30, 48), 1)
    p.rect(18, 20, 40, 40, (255, 200, 140))
    p.rect(18, 29, 40, 31, (38, 30, 48))
    p.rect(28, 20, 30, 40, (38, 30, 48))
    p.rect(60, 18, 80, 40, (52, 44, 70))
    p.rect(66, 50, 88, 64, (74, 76, 92))
    for gy in np.arange(52, 63, 2.5):
        p.rect(68, gy, 86, gy + 0.8, (46, 48, 62))
    p.rect(104, 0, 107, GROUND, (60, 56, 72))
    p.rect(104, 0, 105, GROUND, (96, 92, 110))
    sign = glyph_sign(p, 110, 24, 6, (255, 84, 70), seed=21)
    _ramen_stand(p)

    # Right building: fire escape, cold-lit door, bins.
    _facade(p, 222, 322, 0, (30, 30, 46), 2)
    for py in (52, 92):
        p.rect(226, py, 306, py + 2, (64, 64, 84))
        for rx in np.arange(228, 306, 6):
            p.rect(rx, py - 8, rx + 0.8, py, (54, 54, 74))
        p.rect(226, py - 8, 306, py - 7, (64, 64, 84))
    p.line_px(p.x(240), p.y(94), p.x(290), p.y(54), (64, 64, 84))
    p.line_px(p.x(241), p.y(94), p.x(291), p.y(54), (46, 46, 64))
    p.rect(250, 14, 270, 34, (90, 170, 210))
    p.rect(250, 23, 270, 25, (30, 30, 46))
    p.rect(268, 106, 290, GROUND, (22, 22, 36))
    p.rect(268, 100, 290, 106, COLD)
    p.glow(279, 103, 26, COLD, 0.25, steps=3)
    p.rect(232, 124, 252, GROUND, (54, 66, 76))
    p.rect(231, 122, 253, 125, (74, 88, 98))
    p.rect(300, 128, 316, GROUND, (88, 62, 46))
    p.rect(300, 128, 316, 129, (130, 96, 70))

    # Power lines.
    p.wire(-10, 10, 330, 16, 10, (16, 14, 26))
    p.wire(-10, 22, 330, 14, 12, (16, 14, 26))

    # Wet asphalt with puddle reflections.
    p.gradient(GROUND, 180, [(0.0, (42, 38, 60)), (0.5, (28, 26, 44)), (1.0, (16, 16, 30))], band=9)
    p.rect(0, GROUND, 320, GROUND + 1, (66, 58, 84))
    for cx, cy, rx, ry in ((70, 156, 40, 5), (200, 166, 50, 6), (282, 150, 26, 4)):
        p.ellipse(cx, cy, rx, ry, (54, 52, 86), alpha=0.7)
    reflection(p, 14, 118, GROUND + 2, WARM, 0.18, 1)
    reflection(p, 119, 127, GROUND + 2, (255, 90, 70), 0.42, 2)
    reflection(p, 268, 290, GROUND + 2, COLD, 0.25, 3)
    reflection(p, 110, 120, GROUND + 20, (255, 84, 70), 0.12, 4)
    p.ellipse(172, 172, 12, 2.6, (22, 20, 34))
    p.ellipse(172, 171.5, 10, 1.8, (52, 48, 70))

    # Big red lantern hanging from the eave.
    p.rect(122.6, 82, 123.4, 89, (30, 22, 26))
    chochin(p, 123, 98, 6.5, 8.5, (226, 58, 46))

    st = p.finish()
    st.data["sign_idx"] = rect_indices(sign, h, w)
    st.data["glow"] = LanternGlow(
        [(p.x(123), p.y(98), p.r(24), (255, 140, 96)), (p.x(66), p.y(116), p.r(22), WARM)], seed=6, strength=0.3, flicker=0.25
    )
    st.data["steam"] = Steam([(p.x(46), p.y(114)), (p.x(52), p.y(114))], st.s, seed=7, per_source=4, height=20, alpha=0.32)
    st.data["rain"] = Rain(h, w, st.s, scaled_count(130, st, 26), seed=9, color=(150, 160, 210), alpha=0.45, slant=-0.15)
    st.data["ripples"] = Ripples(
        st.s, scaled_count(14, st, 4), seed=10, region=(0, w, p.y(GROUND + 5), h - 1), color=(140, 140, 200), alpha=0.5
    )
    st.data["drips"] = [(p.x(x), p.y(96)) for x in (12, 40, 72, 102, 120)]
    return st


def animate_bg(canvas: np.ndarray, st: Static, t: float) -> None:
    ph = (t * 0.4 + 0.3) % 1.0
    if ph < 0.06:
        idx = st.data["sign_idx"]
        canvas.reshape(-1, 3)[idx] = (90, 34, 36)
    st.data["glow"].draw(canvas, t)
    st.data["steam"].draw(canvas, t)
    st.data["ripples"].draw(canvas, t)
    # Drips falling from the eave.
    for i, (x, y0) in enumerate(st.data["drips"]):
        f = (t * 0.9 + i * 0.37) % 1.0
        y = int(y0 + f * f * (st.h * 0.24))
        xi = int(x)
        if 0 <= y < st.h and 0 <= xi < st.w:
            canvas[y, xi] = (180, 190, 230)


def animate_fg(canvas: np.ndarray, st: Static, t: float) -> None:
    composite_fg(canvas, st)
    st.data["rain"].draw(canvas, t)


SCENE = SceneDef(
    id="alley",
    name="Rainy Alley",
    description="Rain-soaked back alley, glowing ramen stand, red lantern & puddle ripples",
    ground_ratio=0.78,
    key_light=(255, 172, 112),
    light_dir=-1,
    ambient=(152, 156, 204),
    build=build,
    animate_bg=animate_bg,
    animate_fg=animate_fg,
)
