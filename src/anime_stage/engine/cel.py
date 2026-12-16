"""Resolve a painted :class:`Canvas` into a finished RGBA sprite.

Passes, in order: key-light rim, separation lines between overlapping parts, palette
lookup, scene ambient tint, a coloured outer outline (darker on the shadow side), and an
optional soft glow halo around emissive materials.
"""

from __future__ import annotations

from typing import Dict, Tuple

import numpy as np

from anime_stage.engine.palette import INK_RGB, NEUTRAL_LIGHT, Light, MaterialTable
from anime_stage.engine.raster import Canvas

_INK = np.array(INK_RGB, dtype=np.float32)

_LUT_CACHE: Dict[int, Tuple[MaterialTable, np.ndarray, np.ndarray]] = {}


def _luts(table: MaterialTable) -> Tuple[np.ndarray, np.ndarray]:
    hit = _LUT_CACHE.get(id(table))
    if hit is not None and hit[0] is table:
        return hit[1], hit[2]
    lut = table.lut()
    emis = table.emissive_mask()
    if len(_LUT_CACHE) > 64:
        _LUT_CACHE.clear()
    _LUT_CACHE[id(table)] = (table, lut, emis)
    return lut, emis


def _shift(a: np.ndarray, dy: int, dx: int) -> np.ndarray:
    """b[y, x] = a[y + dy, x + dx], zero outside."""
    h, w = a.shape
    out = np.zeros_like(a)
    ys = slice(max(0, dy), h + min(0, dy))
    yd = slice(max(0, -dy), h + min(0, -dy))
    xs = slice(max(0, dx), w + min(0, dx))
    xd = slice(max(0, -dx), w + min(0, -dx))
    out[yd, xd] = a[ys, xs]
    return out


def separation_lines(cv: Canvas) -> np.ndarray:
    """Mask of pixels that should carry an inner line.

    A line is drawn where two different part groups of the *same material* touch (an arm
    across a torso, bangs over back hair, chin over neck); differently coloured parts
    already separate by contrast.  The line sits on whichever part was painted first, so
    the part in front keeps its full silhouette.
    """
    mat, grp, seq = cv.mat, cv.grp, cv.seq
    line = np.zeros(mat.shape, dtype=bool)
    for axis in (0, 1):
        a = (slice(None, -1), slice(None)) if axis == 0 else (slice(None), slice(None, -1))
        b = (slice(1, None), slice(None)) if axis == 0 else (slice(None), slice(1, None))
        cond = (grp[a] != grp[b]) & (grp[a] > 0) & (grp[b] > 0) & (mat[a] == mat[b])
        a_behind = seq[a] < seq[b]
        line[a] |= cond & a_behind
        line[b] |= cond & ~a_behind
    return line


def resolve(
    cv: Canvas,
    table: MaterialTable,
    light: Light = NEUTRAL_LIGHT,
    outline: bool = True,
    lines: bool = True,
    glow: bool = True,
) -> np.ndarray:
    """Finished (h, w, 4) uint8 RGBA sprite."""
    lut, emissive = _luts(table)
    mat = cv.mat
    tone = cv.tone.copy()
    filled = mat != 0
    is_emissive = emissive[mat]
    d = cv.light_dir

    # Key-light rim: silhouette pixels on the lit side step up one shade.
    open_side = ~_shift(filled, 0, d)
    rim = filled & ~is_emissive & open_side
    tone[rim] = np.minimum(4, tone[rim] + 1)

    if lines:
        ln = separation_lines(cv) & ~is_emissive & ~rim
        tone[ln] = 0

    rgb = lut[mat, tone].astype(np.float32)

    amb = np.array(light.ambient, dtype=np.float32) / 255.0
    lit = filled & ~is_emissive
    rgb[lit] *= amb
    k = max(0.0, min(1.0, light.rim_strength)) * 0.6
    if k > 0.0 and rim.any():
        key = np.array(light.key, dtype=np.float32)
        rgb[rim] += (key - rgb[rim]) * k

    h, w = mat.shape
    out = np.zeros((h, w, 4), dtype=np.uint8)
    out[..., :3] = np.clip(rgb, 0, 255).astype(np.uint8)
    out[..., 3] = np.where(filled, 255, 0)

    if glow and is_emissive.any():
        _add_glow(out, lut, mat, is_emissive, filled)

    if outline:
        nb = np.zeros_like(mat)
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            s = _shift(mat, dy, dx)
            take = (nb == 0) & (s != 0)
            nb[take] = s[take]
        ring = ~filled & (nb != 0)
        if ring.any():
            base = lut[nb, 0].astype(np.float32)
            # Selective outline: the edge facing the light keeps more of the local colour.
            lit_edge = _shift(filled, 0, -d)
            pull = np.where(lit_edge, 0.38, 0.62)[..., None]
            ol = (base + (_INK - base) * pull) * np.where(emissive[nb][..., None], 1.0, amb)
            # Emissive parts get a softer, brighter contour so they read as light sources.
            em = emissive[nb]
            ol[em] = lut[nb[em], 1]
            out[ring, :3] = np.clip(ol[ring], 0, 255).astype(np.uint8)
            out[ring, 3] = 255
    return out


def _add_glow(out: np.ndarray, lut: np.ndarray, mat: np.ndarray, is_emissive: np.ndarray,
              filled: np.ndarray) -> None:
    """Paint a two-pixel translucent halo around emissive pixels (outside the sprite)."""
    src = np.where(is_emissive, mat, 0).astype(np.uint8)
    near = np.zeros_like(src)
    far = np.zeros_like(src)
    for dy, dx in ((0, 2), (0, -2), (2, 0), (-2, 0), (1, 1), (1, -1), (-1, 1), (-1, -1)):
        s = _shift(src, dy, dx)
        take = (near == 0) & (s != 0)
        near[take] = s[take]
    for dy, dx in ((0, 3), (0, -3), (3, 0), (-3, 0), (2, 2), (2, -2), (-2, 2), (-2, -2),
                   (1, 2), (2, 1), (-1, 2), (-2, 1), (1, -2), (2, -1), (-1, -2), (-2, -1)):
        s = _shift(src, dy, dx)
        take = (far == 0) & (s != 0)
        far[take] = s[take]
    for ring_mat, alpha in ((far, 46), (near, 104)):
        m = (ring_mat != 0) & ~filled
        if m.any():
            out[m, :3] = lut[ring_mat[m], 2]
            out[m, 3] = alpha
