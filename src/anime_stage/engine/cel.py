"""Resolve a painted :class:`Canvas` into a finished RGBA sprite.

Passes, in order: key-light rim, separation lines between overlapping parts, palette
lookup, scene ambient tint, a coloured outer outline (darker on the shadow side), and an
optional soft glow halo around emissive materials.
"""

from __future__ import annotations

from typing import Dict, Optional, Tuple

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


_AMBIENT_CACHE: Dict[Tuple[int, Tuple[int, int, int]], Tuple[MaterialTable, np.ndarray]] = {}


def _ambient_lut(table: MaterialTable, lut: np.ndarray, emissive: np.ndarray, light: Light) -> np.ndarray:
    """The palette table pre-multiplied by the scene's ambient tint (emissive rows untouched)."""
    key = (id(table), tuple(light.ambient))
    hit = _AMBIENT_CACHE.get(key)
    if hit is not None and hit[0] is table:
        return hit[1]
    amb = np.array(light.ambient, dtype=np.float32) / 255.0
    lit = np.clip(lut.astype(np.float32) * amb, 0, 255).astype(np.uint8)
    lit[emissive] = lut[emissive]
    if len(_AMBIENT_CACHE) > 256:
        _AMBIENT_CACHE.clear()
    _AMBIENT_CACHE[key] = (table, lit)
    return lit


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
    return _separation(cv.mat, cv.grp, cv.seq)


def _separation(mat: np.ndarray, grp: np.ndarray, seq: np.ndarray) -> np.ndarray:
    line = np.zeros(mat.shape, dtype=bool)
    for axis in (0, 1):
        a = (slice(None, -1), slice(None)) if axis == 0 else (slice(None), slice(None, -1))
        b = (slice(1, None), slice(None)) if axis == 0 else (slice(None), slice(1, None))
        cond = (grp[a] != grp[b]) & (grp[a] > 0) & (grp[b] > 0) & (mat[a] == mat[b])
        a_behind = seq[a] < seq[b]
        line[a] |= cond & a_behind
        line[b] |= cond & ~a_behind
    return line


_GLOW_REACH = 3  # pixels a glow halo extends past the silhouette


def _bounds(filled: np.ndarray, pad: int) -> Optional[Tuple[slice, slice]]:
    """Window around the painted pixels, grown by `pad` and clipped to the canvas."""
    rows = np.flatnonzero(filled.any(axis=1))
    if rows.size == 0:
        return None
    cols = np.flatnonzero(filled.any(axis=0))
    h, w = filled.shape
    return (
        slice(max(0, int(rows[0]) - pad), min(h, int(rows[-1]) + 1 + pad)),
        slice(max(0, int(cols[0]) - pad), min(w, int(cols[-1]) + 1 + pad)),
    )


def resolve(
    cv: Canvas,
    table: MaterialTable,
    light: Light = NEUTRAL_LIGHT,
    outline: bool = True,
    lines: bool = True,
    glow: bool = True,
) -> np.ndarray:
    """Finished (h, w, 4) uint8 RGBA sprite."""
    out = np.zeros((cv.h, cv.w, 4), dtype=np.uint8)
    # A figure covers well under half of its canvas, so every pass works on its bounding
    # window only (padded so the outline and glow halo still have room).
    win = _bounds(cv.mat != 0, _GLOW_REACH + 1)
    if win is None:
        return out
    lut, emissive = _luts(table)
    lut_lit = _ambient_lut(table, lut, emissive, light)
    mat = cv.mat[win]
    tone = cv.tone[win].copy()
    filled = mat != 0
    is_emissive = emissive[mat]
    d = cv.light_dir
    view = out[win]

    # Key-light rim: silhouette pixels on the lit side step up one shade.
    rim = filled & ~is_emissive & ~_shift(filled, 0, d)
    tone[rim] = np.minimum(4, tone[rim] + 1)

    if lines:
        ln = _separation(mat, cv.grp[win], cv.seq[win]) & ~is_emissive & ~rim
        tone[ln] = 0

    # Palette lookup with the scene's ambient tint already baked into the table.
    view[..., :3] = lut_lit[mat, tone]
    view[..., 3] = np.where(filled, 255, 0)

    amb = np.array(light.ambient, dtype=np.float32) / 255.0
    if cv.fades:
        _apply_fades(view, cv, win, table, mat, tone, amb)
    k = max(0.0, min(1.0, light.rim_strength)) * 0.6
    if k > 0.0 and rim.any():
        key = np.array(light.key, dtype=np.float32)
        base = view[rim, :3].astype(np.float32)
        view[rim, :3] = np.clip(base + (key - base) * k, 0, 255).astype(np.uint8)

    if glow and is_emissive.any():
        _add_glow(view, lut, mat, is_emissive, filled)

    if outline:
        nb = np.zeros_like(mat)
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            s = _shift(mat, dy, dx)
            np.copyto(nb, s, where=(nb == 0))
        ring = ~filled & (nb != 0)
        if ring.any():
            nbr = nb[ring]
            em = emissive[nbr]
            base = lut[nbr, 0].astype(np.float32)
            # Selective outline: the edge facing the light keeps more of the local colour.
            pull = np.where(_shift(filled, 0, -d)[ring], 0.38, 0.62)[:, None]
            ol = (base + (_INK - base) * pull) * np.where(em[:, None], 1.0, amb)
            # Emissive parts get a softer, brighter contour so they read as light sources.
            ol[em] = lut[nbr[em], 1]
            view[ring, :3] = np.clip(ol, 0, 255).astype(np.uint8)
            view[ring, 3] = 255
    return out


_TIP_CACHE: Dict[int, Tuple[MaterialTable, np.ndarray]] = {}
_FADE_STEPS = 9  # colour steps in a fade: enough to look smooth, few enough to stay pixel art


def _apply_fades(view: np.ndarray, cv: Canvas, win: Tuple[slice, slice], table: MaterialTable, mat: np.ndarray,
                 tone: np.ndarray, amb: np.ndarray) -> None:
    """Shift fading materials towards their tip colour, row by row."""
    hit = _TIP_CACHE.get(id(table))
    if hit is None or hit[0] is not table:
        if len(_TIP_CACHE) > 64:
            _TIP_CACHE.clear()
        hit = _TIP_CACHE[id(table)] = (table, table.tip_lut())
    tips = hit[1]
    ys = cv.ys[win[0]]
    for m, (y0, y1) in cv.fades.items():
        r, c = np.nonzero(mat == m)
        if r.size == 0:
            continue
        g = np.clip((ys - y0) / ((y1 - y0) or 1e-6), 0.0, 1.0)
        g = np.round(g * g * (3.0 - 2.0 * g) * _FADE_STEPS) / _FADE_STEPS
        k = g[r][:, None]
        view[r, c, :3] = np.clip(view[r, c, :3] * (1.0 - k) + tips[m, tone[r, c]] * amb * k, 0, 255).astype(np.uint8)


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
