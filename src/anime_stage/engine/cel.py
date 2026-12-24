"""Cel shading: turn a rasterised :class:`Canvas` into a finished RGBA sprite.

Works on the buffer of visible shapes, so every pass is a handful of array shifts for the
whole figure.  In order: core shadow and highlight along each surface's edges, shadows that
parts throw on each other, folds and shine, lines between overlapping parts, palette lookup
with the scene's ambient tint, a coloured rim light, the outer outline, and a glow around
emissive materials.
"""

from __future__ import annotations

from typing import Dict, Optional, Tuple

import numpy as np

from anime_stage.engine.palette import INK_RGB, NEUTRAL_LIGHT, Light, MaterialTable
from anime_stage.engine.raster import EDGE_INK, EDGE_SOFT, Canvas, Raster

_INK = np.array(INK_RGB, dtype=np.float32)

# Characters take on only part of the scene's tint, so they stay vivid against it.
_AMBIENT_SHARE = 0.62

_LUTS: Dict[Tuple[int, Tuple[int, int, int]], Tuple[MaterialTable, np.ndarray, np.ndarray, np.ndarray]] = {}


def _luts(table: MaterialTable, light: Light) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """(plain palette, palette under the scene's ambient light, emissive flags, ambient factors)."""
    amb = 1.0 - (1.0 - np.array(light.ambient, dtype=np.float32) / 255.0) * _AMBIENT_SHARE
    key = (id(table), tuple(light.ambient))
    hit = _LUTS.get(key)
    if hit is None or hit[0] is not table:
        plain, emissive = table.lut(), table.emissive_mask()
        tinted = np.clip(plain.astype(np.float32) * amb, 0, 255).astype(np.uint8)
        tinted[emissive] = plain[emissive]
        if len(_LUTS) > 256:
            _LUTS.clear()
        hit = _LUTS[key] = (table, plain, tinted, emissive)
    return hit[1], hit[2], hit[3], amb


def _shift(a: np.ndarray, dy: int, dx: int) -> np.ndarray:
    """b[y, x] = a[y + dy, x + dx], zero outside."""
    h, w = a.shape
    out = np.zeros_like(a)
    if abs(dy) >= h or abs(dx) >= w:
        return out
    out[max(0, -dy) : h - max(0, dy), max(0, -dx) : w - max(0, dx)] = a[
        max(0, dy) : h - max(0, -dy), max(0, dx) : w - max(0, -dx)
    ]
    return out


def _toward_light(k: int, d: int) -> Tuple[int, int]:
    """(row, column) offset of k pixels toward a light that comes from above and side d."""
    return -max(1, int(k * 0.80 + 0.5)), d * max(1, int(k * 0.62 + 0.5))


def _window(filled: np.ndarray, pad: int) -> Optional[Tuple[slice, slice]]:
    rows = np.flatnonzero(filled.any(axis=1))
    if rows.size == 0:
        return None
    cols = np.flatnonzero(filled.any(axis=0))
    h, w = filled.shape
    return (
        slice(max(0, int(rows[0]) - pad), min(h, int(rows[-1]) + 1 + pad)),
        slice(max(0, int(cols[0]) - pad), min(w, int(cols[-1]) + 1 + pad)),
    )


def separation_lines(r: Raster, win: Tuple[slice, slice] = (slice(None), slice(None))) -> Tuple[np.ndarray, np.ndarray]:
    """(soft, ink) masks of the pixels that lie just behind the edge of a part in front.

    Parts of one material need a line to read as separate (a hand on a sleeve, one lock over
    another), different colours already do, unless the part in front asks for ink.
    """
    ids = r.ids[win]
    layer, mat, edge = r.layer[ids], r.mat[ids], r.edge[ids]
    soft = np.zeros(ids.shape, dtype=bool)
    ink = np.zeros(ids.shape, dtype=bool)
    for axis in (0, 1):
        a = (slice(None, -1), slice(None)) if axis == 0 else (slice(None), slice(None, -1))
        b = (slice(1, None), slice(None)) if axis == 0 else (slice(None), slice(1, None))
        both = (layer[a] != layer[b]) & (layer[a] > 0) & (layer[b] > 0)
        same = both & (mat[a] == mat[b])
        for back, front in ((a, b), (b, a)):
            behind = layer[back] < layer[front]
            ink[back] |= both & behind & (edge[front] == EDGE_INK)
            soft[back] |= same & behind & (edge[front] == EDGE_SOFT)
    return soft, ink


_RIM_CLEARANCE = (4.0, 9.0, 15.0)  # design units toward the light that must be free for a rim
_GLOW_REACH = 3  # pixels a glow halo extends past the silhouette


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
    r = cv.raster()
    win = _window(r.ids != 0, _GLOW_REACH + 1)
    if win is None:
        return out
    plain, tinted, emissive, amb = _luts(table, light)
    d = cv.light_dir
    ids = r.ids[win]
    filled = ids != 0
    mat = r.mat[ids]
    layer = r.layer[ids]
    tone = r.tone[ids].astype(np.int8)
    is_emissive = emissive[mat]

    # Core shadow: pixels whose surface ends within `form` pixels on the side away from the light.
    dark = np.zeros(ids.shape, dtype=bool)
    form = r.form[ids]
    for k in np.unique(r.form):
        if k > 0:
            dy, dx = _toward_light(int(k), d)
            dark |= (form == k) & (_shift(layer, -dy, -dx) < layer)
    # Shadows thrown by parts in front.
    reach = r.cast[ids]
    for k in range(1, int(r.cast.max(initial=0)) + 1):
        dy, dx = _toward_light(k, d)
        dark |= (_shift(reach, dy, dx) >= k) & (_shift(layer, dy, dx) > layer) & filled
    lit = np.zeros(ids.shape, dtype=bool)
    width = r.lit[ids]
    for k in np.unique(r.lit):
        if k > 0:
            dy, dx = _toward_light(int(k), d)
            lit |= (width == k) & (_shift(layer, dy, dx) < layer)
    tone -= dark
    tone += lit & ~dark

    if r.shades:
        full = np.full(r.ids.shape, -1, dtype=np.int8)
        full[win] = tone
        flat, layers = full.reshape(-1), r.layer[r.ids.reshape(-1)]
        for pix, target, amount, absolute in r.shades:
            pix = pix[layers[pix] == target]
            flat[pix] = amount if absolute else flat[pix] + amount
        tone = full[win]

    # A thin rim on the side of the light, except where another part stands in its way.
    rim = filled & ~is_emissive & ~_shift(filled, 0, d)
    if rim.any():
        for k in _RIM_CLEARANCE:
            rim &= ~_shift(filled, 0, d * max(2, int(k * cv.scale + 0.5)))
    tone[rim] += 1
    np.clip(tone, 0, 4, out=tone)
    if lines:
        soft, ink = separation_lines(r, win)
        tone[soft & ~is_emissive] = 0
        tone[ink & ~is_emissive] = 0

    view = out[win]
    view[..., :3] = tinted[mat, tone]
    view[..., 3] = np.where(filled, 255, 0)
    if lines and ink.any():
        ink &= ~is_emissive
        base = tinted[mat[ink], 0].astype(np.float32)
        view[ink, :3] = (base + (_INK - base) * 0.42).astype(np.uint8)

    k_rim = max(0.0, min(1.0, light.rim_strength))
    if k_rim > 0.0 and rim.any():
        key = np.array(light.key, dtype=np.float32)
        base = view[rim, :3].astype(np.float32)
        # Dark cloth catches less light than bright hair, and keeps its colour.
        share = k_rim * (0.30 + 0.70 * base.max(axis=1, keepdims=True) / 255.0)
        view[rim, :3] = np.clip(base + (key - base) * share, 0, 255).astype(np.uint8)

    if glow and is_emissive.any():
        _add_glow(view, plain, mat, is_emissive, filled)

    if outline:
        nb = np.zeros_like(mat)
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            np.copyto(nb, _shift(mat, dy, dx), where=(nb == 0))
        ring = ~filled & (nb != 0)
        nbr = nb[ring]
        em = emissive[nbr]
        base = plain[nbr, 0].astype(np.float32)
        # Selective outline: the edge facing the light keeps more of the local colour.
        pull = np.where(_shift(filled, 0, -d)[ring], 0.46, 0.70)[:, None]
        ol = (base + (_INK - base) * pull) * np.where(em[:, None], 1.0, amb)
        ol[em] = plain[nbr[em], 1]  # lights get a bright contour
        view[ring, :3] = np.clip(ol, 0, 255).astype(np.uint8)
        view[ring, 3] = 255
    return out


def _add_glow(out: np.ndarray, lut: np.ndarray, mat: np.ndarray, is_emissive: np.ndarray,
              filled: np.ndarray) -> None:
    """Paint a two-step translucent halo around emissive pixels (outside the sprite)."""
    src = np.where(is_emissive, mat, 0).astype(np.uint8)
    near = np.zeros_like(src)
    far = np.zeros_like(src)
    for dy, dx in ((0, 2), (0, -2), (2, 0), (-2, 0), (1, 1), (1, -1), (-1, 1), (-1, -1)):
        np.maximum(near, _shift(src, dy, dx), out=near)
    for dy, dx in ((0, 3), (0, -3), (3, 0), (-3, 0), (2, 2), (2, -2), (-2, 2), (-2, -2),
                   (1, 2), (2, 1), (-1, 2), (-2, 1), (1, -2), (2, -1), (-1, -2), (-2, -1)):
        np.maximum(far, _shift(src, dy, dx), out=far)
    for ring_mat, alpha in ((far, 52), (near, 112)):
        m = (ring_mat != 0) & ~filled
        if m.any():
            out[m, :3] = lut[ring_mat[m], 2]
            out[m, 3] = alpha
