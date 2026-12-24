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

_LUTS: Dict[Tuple[int, Tuple[int, ...]], Tuple[MaterialTable, np.ndarray, np.ndarray, np.ndarray, np.ndarray]] = {}


def _luts(table: MaterialTable, light: Light) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """(plain palette, palette under the scene's ambient light, the same packed, emissive flags, ambient factors)."""
    amb = 1.0 - (1.0 - np.array(light.ambient, dtype=np.float32) / 255.0) * _AMBIENT_SHARE
    key = (id(table), tuple(light.ambient))
    hit = _LUTS.get(key)
    if hit is None or hit[0] is not table:
        plain, emissive = table.lut(), table.emissive_mask()
        tinted = np.clip(plain.astype(np.float32) * amb, 0, 255).astype(np.uint8)
        tinted[emissive] = plain[emissive]
        if len(_LUTS) > 256:
            _LUTS.clear()
        opaque = np.full((*tinted.shape[:2], 4), 255, dtype=np.uint8)
        opaque[..., :3] = tinted
        packed = opaque.reshape(-1).view(np.uint32).copy()  # whole RGBA pixels, looked up in one go
        hit = _LUTS[key] = (table, plain, tinted, packed, emissive)
    return (*hit[1:], amb)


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


def separation_lines(r: Raster, ids: Optional[np.ndarray] = None, layer: Optional[np.ndarray] = None,
                     mat: Optional[np.ndarray] = None) -> Tuple[np.ndarray, np.ndarray]:
    """(soft, ink) masks of the pixels that lie just behind the edge of a part in front.

    Parts of one material need a line to read as separate (a hand on a sleeve, one lock over
    another), different colours already do, unless the part in front asks for ink.
    """
    ids = r.ids if ids is None else ids
    layer = r.layer[ids] if layer is None else layer
    mat = r.mat[ids] if mat is None else mat
    soft, ink = np.zeros(ids.size, dtype=bool), np.zeros(ids.size, dtype=bool)
    fid, flay, fmat = ids.ravel(), layer.ravel(), mat.ravel()
    for step in (ids.shape[1], 1):  # the pixel below and the pixel to the right
        one = np.flatnonzero(flay[:-step] != flay[step:])  # few pixels lie on a border
        if step == 1:
            one = one[(one + 1) % ids.shape[1] != 0]
        two = one + step
        both = (flay[one] > 0) & (flay[two] > 0)
        one, two = one[both], two[both]
        for back, front in ((one, two), (two, one)):
            behind = flay[back] < flay[front]
            p, q = back[behind], front[behind]
            edge = r.edge[fid[q]]
            ink[p[edge == EDGE_INK]] = True
            soft[p[(edge == EDGE_SOFT) & (fmat[p] == fmat[q])]] = True
    return soft.reshape(ids.shape), ink.reshape(ids.shape)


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
    # Room around the figure for the glow and for looking toward the light without a bounds check.
    far = max(int(r.form.max(initial=0)), int(r.cast.max(initial=0)), int(r.lit.max(initial=0)))
    pad = max(_GLOW_REACH + 1, *(abs(v) for v in _toward_light(far, 1)))
    box = _window(r.ids != 0, _GLOW_REACH + 1)
    if box is None:
        return out
    plain, tinted, packed, emissive, amb = _luts(table, light)
    d = cv.light_dir
    part = r.ids[box]
    ids = np.zeros((part.shape[0] + 2 * pad, part.shape[1] + 2 * pad), dtype=r.ids.dtype)
    inner = (slice(pad, pad + part.shape[0]), slice(pad, pad + part.shape[1]))
    ids[inner] = part
    stride = ids.shape[1]
    filled = ids != 0
    mat = r.mat[ids]
    layer = r.layer[ids]
    is_emissive = emissive[mat]

    # From here on only the covered pixels are looked at, each by its index `at`.
    at = np.flatnonzero(filled)
    sid = ids.ravel()[at]
    here, layers = r.layer[sid], layer.ravel()

    def toward(k: np.ndarray) -> np.ndarray:
        """How far away in memory the pixel `k` steps toward the light is."""
        steps = np.array([dy * stride + dx for dy, dx in (_toward_light(i, d) for i in range(far + 1))], dtype=np.int64)
        return steps[k]

    # Core shadow: pixels whose surface ends within `form` pixels on the side away from the light.
    form = r.form[sid]
    dark = (form > 0) & (layers[at - toward(form)] < here)
    # Shadows thrown by parts in front.
    reach = r.cast[ids].ravel()
    for k in range(1, int(r.cast.max(initial=0)) + 1):
        src = at + int(toward(np.array(k)))
        dark |= (reach[src] >= k) & (layers[src] > here)
    width = r.lit[sid]
    lit = (width > 0) & (layers[at + toward(width)] < here) & ~dark
    level = r.tone[sid].astype(np.int8)
    level -= dark
    level += lit
    tone = np.zeros(ids.shape, dtype=np.int8)
    tone.ravel()[at] = level

    if r.shades:
        full_ids, flat = r.ids.ravel(), tone.ravel()
        shift = (pad - box[0].start) * stride + pad - box[1].start  # from canvas to window coordinates
        for pix, target, amount, absolute in r.shades:
            pix = pix[r.layer[full_ids[pix]] == target]
            row, col = np.divmod(pix, cv.w)
            pix = row * stride + col + shift
            flat[pix] = amount if absolute else flat[pix] + amount

    # A thin rim on the side of the light, except where another part stands in its way.
    rim = filled & ~is_emissive & ~_shift(filled, 0, d)
    row, col = np.nonzero(rim)
    if row.size:
        free = np.ones(row.size, dtype=bool)
        for k in _RIM_CLEARANCE:
            c = col + d * max(2, int(k * cv.scale + 0.5))
            free &= ~(filled[row, np.clip(c, 0, stride - 1)] & (c >= 0) & (c < stride))
        rim[row, col] = free
    tone[rim] += 1
    np.clip(tone, 0, 4, out=tone)
    if lines:
        soft, ink = separation_lines(r, ids, layer, mat)
        tone[soft & ~is_emissive] = 0
        tone[ink & ~is_emissive] = 0

    view = np.zeros((*ids.shape, 4), dtype=np.uint8)
    pixels = view.reshape(-1, 4)
    view.reshape(-1).view(np.uint32)[at] = packed[r.mat[sid].astype(np.intp) * tinted.shape[1] + tone.ravel()[at]]
    if lines and ink.any():
        on = np.flatnonzero(ink & ~is_emissive)
        base = tinted[mat.ravel()[on], 0].astype(np.float32)
        pixels[on, :3] = (base + (_INK - base) * 0.42).astype(np.uint8)

    k_rim = max(0.0, min(1.0, light.rim_strength))
    if k_rim > 0.0 and rim.any():
        key = np.array(light.key, dtype=np.float32)
        on = np.flatnonzero(rim)
        base = pixels[on, :3].astype(np.float32)
        # Dark cloth catches less light than bright hair, and keeps its colour.
        share = k_rim * (0.30 + 0.70 * base.max(axis=1, keepdims=True) / 255.0)
        pixels[on, :3] = np.clip(base + (key - base) * share, 0, 255).astype(np.uint8)

    if glow and is_emissive.any():
        _add_glow(view, plain, mat, is_emissive, filled)

    if outline:
        nb, covered, own = np.zeros(ids.size, dtype=mat.dtype), filled.ravel(), mat.ravel()
        for step in (-stride, stride, -1, 1):  # the last neighbour to claim a pixel colours it
            edge = at[~covered[at - step]]
            nb[edge - step] = own[edge]
        ring = np.flatnonzero(nb)
        nbr = nb[ring]
        em = emissive[nbr]
        base = plain[nbr, 0].astype(np.float32)
        # Selective outline: the edge facing the light keeps more of the local colour.
        pull = np.where(covered[ring - d], 0.46, 0.70)[:, None]
        ol = (base + (_INK - base) * pull) * np.where(em[:, None], 1.0, amb)
        ol[em] = plain[nbr[em], 1]  # lights get a bright contour
        pixels[ring, :3] = np.clip(ol, 0, 255).astype(np.uint8)
        pixels[ring, 3] = 255
    out[box] = view[inner]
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
