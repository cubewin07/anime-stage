"""The egg a buddy hatches from: tinted in its colours, wobbling, cracking and bursting."""

from __future__ import annotations

import math
from functools import lru_cache
from typing import Tuple

import numpy as np

from anime_stage.engine.cel import resolve
from anime_stage.engine.palette import NEUTRAL_LIGHT, Light, Material, MaterialTable, blend
from anime_stage.engine.raster import Canvas, sd_capsule, sd_circle

RGB = Tuple[int, int, int]

STEPS = 40  # frames of the whole hatching
_CRACK_FROM = 0.55
_BURST_FROM = 0.85
_WIDTH, _HEIGHT = 21.0, 54.0  # design units; a character is about 100 tall
_SPOTS = ((-9.0, 15.0, 5.0), (8.0, 23.0, 4.2), (-3.0, 35.0, 3.6), (12.0, 9.0, 3.4), (4.0, 46.0, 2.6), (-14.0, 27.0, 3.0))
_CRACK = ((-20.0, 27.0), (-13.0, 31.0), (-8.0, 25.0), (-2.0, 31.5), (4.0, 25.5), (10.0, 31.0), (15.0, 26.0), (20.0, 30.0))


def _lean(p: float) -> float:
    """Three bursts of wobbling, each stronger than the last, with rests in between."""
    burst = max(0.0, math.sin(p * 6.0 * math.pi - 0.6)) ** 0.5
    return (0.14 + 0.16 * p) * burst * math.sin(p * 60.0)


@lru_cache(maxsize=256)
def _render(accent: RGB, size: int, step: int, light: Light) -> np.ndarray:
    p = step / (STEPS - 1)
    table = MaterialTable.build([
        Material.from_base("shell", blend((250, 244, 232), accent, 0.22)),
        Material.from_base("spot", accent),
        Material.from_base("crack", (58, 42, 74)),
        Material.from_base("glow", (255, 246, 190), emissive=True),
    ])
    shell, spot, crack, glow = (table.id_of(n) for n in ("shell", "spot", "crack", "glow"))
    w = max(2, int(round(size * 1.25 / 2.0)) * 2)
    cv = Canvas(size, w, size * 0.80 / 100.0, (w / 2.0, size - 1.0), light_dir=light.direction)
    reg = cv.region(-34, 0, 34, _HEIGHT + 6)
    assert reg is not None

    # Rock around the point where the egg touches the ground.
    a = _lean(p)
    ca, sa = math.cos(a), math.sin(a)
    X, Y = reg.X * ca - reg.Y * sa, reg.X * sa + reg.Y * ca
    half = _HEIGHT * 0.5
    v = (Y - half) / half
    width = _WIDTH * (1.0 - 0.16 * v)  # narrower at the top
    d = (np.sqrt((X / width) ** 2 + v**2) - 1.0) * _WIDTH
    cv.paint(reg, d, shell, 2, grp=1, form=1.0, bevel=14.0, lo=-0.34, hi=0.55)
    for x, y, r in _SPOTS:
        cv.paint(reg, sd_circle(X, Y, x, y, r), spot, 2, only=shell)

    if p >= _CRACK_FROM:
        grown = min(1.0, (p - _CRACK_FROM) / (_BURST_FROM - _CRACK_FROM))
        shown = max(1, int(round(grown * (len(_CRACK) - 1))))
        bursting = p >= _BURST_FROM
        width = cv.thin(1.1 + (3.2 * (p - _BURST_FROM) / (1.0 - _BURST_FROM) if bursting else 0.0))
        for start, end in list(zip(_CRACK, _CRACK[1:]))[:shown]:
            line = sd_capsule(X, Y, start, end, width, width)
            cv.paint(reg, line, glow if bursting else crack, 3 if bursting else 1, only=(shell, spot))
    return resolve(cv, table, light)


def render_egg(accent: RGB, size: int, progress: float, light: Light = NEUTRAL_LIGHT) -> np.ndarray:
    """RGBA egg `size` pixels tall, on the same ground line as a character of that size.

    `progress` runs from 0 (resting) over 0.55 (first crack) to 1 (about to burst).
    """
    step = int(max(0.0, min(1.0, progress)) * (STEPS - 1))
    return _render(accent, max(8, int(size)), step, light)
