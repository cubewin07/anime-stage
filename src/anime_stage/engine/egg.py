"""The egg a buddy hatches from: tinted in its colours, wobbling, cracking and bursting."""

from __future__ import annotations

import math
from functools import lru_cache
from typing import Tuple

import numpy as np

from anime_stage.engine.cel import resolve
from anime_stage.engine.figure import Frame, corner, lerp2
from anime_stage.engine.palette import NEUTRAL_LIGHT, Light, Material, MaterialTable, blend
from anime_stage.engine.raster import EDGE_INK, EDGE_NONE, Canvas

RGB = Tuple[int, int, int]

STEPS = 60  # frames of the whole hatching
_CRACK_FROM = 0.55
_BURST_FROM = 0.85
# The right half of the shell from the bottom to the top; a character is about 100 tall.
_SHELL = ((9.0, 0.3), (18.0, 4.4), (22.4, 14.0), (22.0, 25.0), (18.0, 38.0), (10.4, 49.6))
_TOP = 54.0
_SPOTS = ((-10.0, 14.0, 5.4), (8.0, 23.0, 4.6), (-4.0, 36.0, 4.0), (14.0, 8.0, 3.8), (5.0, 47.0, 2.8), (-17.0, 28.0, 3.2), (17.0, 34.0, 3.0))
_CRACK = ((-24.0, 27.0), (-15.0, 32.0), (-9.0, 24.5), (-2.0, 32.0), (4.0, 24.5), (11.0, 31.5), (16.0, 25.5), (24.0, 30.0))


def _rock(p: float) -> Tuple[float, float]:
    """(tilt, hop): three bursts of wobbling, each stronger than the last, with rests in between."""
    burst = max(0.0, math.sin(p * 6.0 * math.pi - 0.6)) ** 0.5
    swing = math.sin(p * 60.0)
    return (0.12 + 0.18 * p) * burst * swing, 5.0 * p * p * burst * abs(swing)


@lru_cache(maxsize=256)
def _render(accent: RGB, size: int, step: int, light: Light) -> np.ndarray:
    p = step / (STEPS - 1)
    table = MaterialTable.build([
        Material.from_base("shell", blend((250, 244, 232), accent, 0.20)),
        Material.from_base("spot", accent),
        Material.from_base("crack", (58, 42, 74)),
        Material.from_base("glow", (255, 246, 190), emissive=True),
    ])
    shell, spot, crack, glow = (table.id_of(n) for n in ("shell", "spot", "crack", "glow"))
    w = max(2, int(round(size * 1.25 / 2.0)) * 2)
    tilt, hop = _rock(p)
    flat = 1.0 + 0.05 * abs(tilt) / 0.3
    cv = Canvas(size, w, size * 0.80 / 100.0, (w / 2.0, size - 1.0), light_dir=light.direction, squash=(flat, 2.0 - flat))
    f = Frame((tilt * 22.0, hop), -tilt)  # it rolls over its round bottom
    grown = max(0.0, min(1.0, (p - _CRACK_FROM) / (_BURST_FROM - _CRACK_FROM)))
    burst = max(0.0, (p - _BURST_FROM) / (1.0 - _BURST_FROM))

    if burst > 0.0:  # light pours out before the cap flies off
        c = f.pt(0.0, 30.0)
        for i in range(10):
            a = i * math.pi / 5 + 0.2
            r = (26.0 + 16.0 * burst) * (1.0 if i % 2 else 0.8)
            cv.poly([(c[0] + math.cos(a - 0.09) * 14, c[1] + math.sin(a - 0.09) * 14), (c[0] + math.cos(a) * r, c[1] + math.sin(a) * r),
                     (c[0] + math.cos(a + 0.09) * 14, c[1] + math.sin(a + 0.09) * 14)], glow, 2, edge=EDGE_NONE)
    outline = list(_SHELL) + [(0.0, _TOP)] + [(-x, y) for x, y in reversed(_SHELL)]
    egg = cv.shape(f.pts(outline), shell, 2, form=4.6, lit=1.6, edge=EDGE_INK)
    for x, y, r in _SPOTS:
        c = f.pt(x, y)
        cv.ellipse(c[0], c[1], r, r * 1.12, spot, 2, form=1.4, clip=egg)
    d = light.direction
    for x, y, r in ((9.0, 42.0, 3.6), (13.6, 33.0, 1.3)):  # shine
        c = f.pt(d * x, y)
        cv.ellipse(c[0], c[1], r, min(r, 2.2), shell, 4, rot=-d * 0.8, clip=egg)
    if grown > 0.0:
        n = grown * (len(_CRACK) - 1)
        line = [_CRACK[0]]
        for i in range(len(_CRACK) - 1):
            if n <= i:
                break
            line.append(lerp2(_CRACK[i], _CRACK[i + 1], min(1.0, n - i)))
        r = 0.8 + 3.4 * burst
        cv.ribbon([corner(*q) for q in f.pts(line)], [0.2] + [r + 0.6] * (len(line) - 2) + [0.2 if grown < 1.0 else r], crack, 1, clip=egg)
        if burst > 0.0:
            cv.ribbon([corner(*q) for q in f.pts(line)], [r] * len(line), glow, 3, clip=egg, edge=EDGE_NONE)
    return resolve(cv, table, light)


def render_egg(accent: RGB, size: int, progress: float, light: Light = NEUTRAL_LIGHT) -> np.ndarray:
    """RGBA egg `size` pixels tall, on the same ground line as a character of that size.

    `progress` runs from 0 (resting) over 0.55 (first crack) to 1 (about to burst).
    """
    step = int(max(0.0, min(1.0, progress)) * (STEPS - 1))
    return _render(accent, max(8, int(size)), step, light)
