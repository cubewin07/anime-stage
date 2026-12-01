"""Shared build-time props drawn by several scenes."""

from __future__ import annotations

import math
from typing import Tuple

import numpy as np

from anime_stage.scenes.base import RGB, Painter, shade

STONE = ((92, 76, 104), (58, 46, 72), (132, 108, 136))


def stone_lantern(
    p: Painter,
    x: float,
    base: float,
    tones: Tuple[RGB, RGB, RGB] = STONE,
    window: RGB = (255, 208, 132),
) -> Tuple[float, float]:
    """Small toro-style stone lantern; returns the firebox centre in canvas px."""
    stone, dark, lit = tones
    p.rect(x - 7, base - 3, x + 7, base, dark)
    p.rect(x - 2, base - 13, x + 2, base - 3, stone)
    p.rect(x - 2, base - 13, x - 1, base - 3, lit)
    p.rect(x - 6, base - 15, x + 6, base - 13, dark)
    p.rect(x - 5, base - 22, x + 5, base - 15, stone)
    p.rect(x - 3, base - 21, x + 3, base - 16, window)
    p.rect(x - 9, base - 25, x + 9, base - 22, dark)
    p.rect(x - 9, base - 25, x + 9, base - 24, lit)
    p.rect(x - 3, base - 28, x + 3, base - 25, dark)
    return (p.x(x), p.y(base - 18.5))


def chochin(p: Painter, cx: float, cy: float, rx: float, ry: float, body: RGB, fg: bool = False) -> None:
    """Paper festival lantern: ribbed oval body, lit core, dark caps."""
    p.ellipse(cx, cy, rx, ry, shade(body, 0.72), fg)
    p.ellipse(cx - rx * 0.12, cy, rx * 0.78, ry * 0.92, body, fg)
    p.ellipse(cx - rx * 0.2, cy - ry * 0.05, rx * 0.36, ry * 0.6, (255, 236, 190), fg)
    if p.detailed and ry >= 4:
        for k in (-0.45, 0.0, 0.45):
            y = cy + ry * k
            p.rect(cx - rx * 0.9, y, cx + rx * 0.9, y + 0.6, shade(body, 0.8), fg)
    cap = (34, 22, 26)
    p.rect(cx - rx * 0.6, cy - ry - 1.2, cx + rx * 0.6, cy - ry + 0.6, cap, fg)
    p.rect(cx - rx * 0.6, cy + ry - 0.6, cx + rx * 0.6, cy + ry + 1.2, cap, fg)


def reflection(p: Painter, x0: float, x1: float, y_top: float, col: RGB, strength: float, seed: int) -> None:
    """Broken vertical light reflection streaks on a wet ground plane."""
    rng = np.random.default_rng(seed)
    ix0, ix1 = p.X(x0), max(p.X(x0) + 1, p.X(x1))
    top = p.Y(y_top)
    for yy in range(top, p.h):
        f = (yy - top) / max(1, p.h - top)
        if rng.random() < 0.28 + 0.3 * f:
            continue
        wob = int(round(math.sin(yy * 1.7 + seed) * 1.2 * p.s))
        a = strength * (1.0 - 0.75 * f)
        p.rect_px(ix0 + wob, yy, ix1 + wob, yy + 1, col, alpha=a)


def glyph_sign(
    p: Painter, x0: float, y0: float, cells: int, col: RGB, seed: int, vertical: bool = True
) -> list:
    """Abstract neon glyph sign (no real text); returns lit stroke rects in px."""
    glyphs = [
        ("111", "010", "111"),
        ("101", "111", "101"),
        ("110", "011", "110"),
        ("111", "101", "101"),
        ("010", "111", "010"),
        ("100", "111", "001"),
    ]
    rng = np.random.default_rng(seed)
    cell = 7.0
    if vertical:
        x1, y1 = x0 + 9, y0 + cells * cell + 2
    else:
        x1, y1 = x0 + cells * cell + 2, y0 + 9
    p.rect(x0 - 1, y0 - 1, x1 + 1, y1 + 1, shade(col, 0.35))
    p.rect(x0, y0, x1, y1, (22, 10, 30))
    rects = []
    unit = 5.0 / 3.0
    for k in range(cells):
        g = glyphs[int(rng.integers(len(glyphs)))]
        ox = x0 + 2 + (0 if vertical else k * cell)
        oy = y0 + 2 + (k * cell if vertical else 0)
        for gy, row in enumerate(g):
            for gx, ch in enumerate(row):
                if ch == "1":
                    rx0, ry0 = p.X(ox + gx * unit), p.Y(oy + gy * unit)
                    rx1 = max(rx0 + 1, p.X(ox + (gx + 1) * unit))
                    ry1 = max(ry0 + 1, p.Y(oy + (gy + 1) * unit))
                    rects.append((rx0, ry0, rx1, ry1))
    for r in rects:
        p.rect_px(*r, col)
    return rects


def rect_indices(rects: list, h: int, w: int) -> np.ndarray:
    """Flat pixel indices covered by a list of (x0, y0, x1, y1) px rects."""
    idx = []
    for x0, y0, x1, y1 in rects:
        yy, xx = np.mgrid[max(0, y0) : min(h, y1), max(0, x0) : min(w, x1)]
        idx.append((yy * w + xx).ravel())
    return np.unique(np.concatenate(idx)) if idx else np.zeros(0, np.int64)
