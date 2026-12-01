"""Finishing passes: rim light, selective outline (sel-out), lighting, palette resolve."""

from __future__ import annotations

from typing import Dict, Tuple

import numpy as np

from anime_stage.engine.palette import (
    EMPTY,
    FIRST_MATERIAL,
    INK_RGB,
    LINE,
    NEUTRAL_LIGHT,
    Light,
    MaterialTable,
)
from anime_stage.engine.rig import IndexedCanvas, _neighbour_material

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


def _shift(a: np.ndarray, dy: int, dx: int, fill: int = 0) -> np.ndarray:
    """Return array b where b[y, x] = a[y + dy, x + dx] (out-of-range -> fill)."""
    h, w = a.shape
    out = np.full_like(a, fill)
    ys = slice(max(0, dy), h + min(0, dy))
    yd = slice(max(0, -dy), h + min(0, -dy))
    xs = slice(max(0, dx), w + min(0, dx))
    xd = slice(max(0, -dx), w + min(0, -dx))
    out[yd, xd] = a[ys, xs]
    return out


def finish(
    canvas: IndexedCanvas,
    table: MaterialTable,
    light: Light = NEUTRAL_LIGHT,
    outline: bool = True,
    rim: bool = True,
) -> np.ndarray:
    """Resolve an indexed sprite into a finished (h, w, 4) uint8 RGBA image."""
    lut, emissive = _luts(table)
    mat = canvas.mat
    shade = canvas.shade.copy()
    filled = mat != EMPTY
    solid = mat >= FIRST_MATERIAL
    is_emissive = emissive[mat]
    d = 1 if light.direction >= 0 else -1

    rim_mask = np.zeros_like(solid)
    if rim:
        side_open = _shift(mat, 0, d) == EMPTY
        top_open = _shift(mat, -1, 0) == EMPTY
        rim_mask = solid & ~is_emissive & (side_open | top_open)
        shade[rim_mask] = np.minimum(4, shade[rim_mask] + 1)
        # Opposite side falls into shadow by one step for a sculpted read.
        far_open = _shift(mat, 0, -d) == EMPTY
        shadow_mask = solid & ~is_emissive & far_open & ~rim_mask
        shade[shadow_mask] = np.maximum(0, shade[shadow_mask].astype(np.int16) - 1).astype(np.uint8)

    rgb = lut[mat, np.minimum(shade, 4)].astype(np.float32)

    # Internal separation lines: deepest shade of the source material, pulled toward ink.
    line_mask = mat == LINE
    if np.any(line_mask):
        src = canvas.aux.copy()
        missing = line_mask & (src == 0)
        if np.any(missing):
            nb = _neighbour_material(mat, solid)
            src[missing] = nb[missing]
        line_rgb = lut[src, 0].astype(np.float32)
        line_rgb = line_rgb + (_INK - line_rgb) * 0.5
        line_rgb[src == 0] = _INK
        rgb[line_mask] = line_rgb[line_mask]

    # Ambient tint and key-light rim.
    lit = filled & ~is_emissive
    amb = np.array(light.ambient, dtype=np.float32) / 255.0
    rgb[lit] *= amb
    if rim and np.any(rim_mask):
        key = np.array(light.key, dtype=np.float32)
        k = max(0.0, min(1.0, light.rim_strength)) * 0.55
        rgb[rim_mask] = rgb[rim_mask] + (key - rgb[rim_mask]) * k

    h, w = mat.shape
    out = np.zeros((h, w, 4), dtype=np.uint8)
    out[..., :3] = np.clip(rgb, 0, 255).astype(np.uint8)
    out[..., 3] = np.where(filled, 255, 0).astype(np.uint8)

    if outline:
        ring = ~filled & (
            (_shift(mat, 0, 1) != EMPTY)
            | (_shift(mat, 0, -1) != EMPTY)
            | (_shift(mat, 1, 0) != EMPTY)
            | (_shift(mat, -1, 0) != EMPTY)
        )
        if np.any(ring):
            src_mat = np.where(solid, mat, 0).astype(np.uint8)
            nb = _neighbour_material(src_mat, solid)
            base = lut[nb, 0].astype(np.float32)
            # Sel-out: the outline on the lit side keeps more of the material colour.
            lit_side = _shift(mat, 0, -d) != EMPTY  # body lies away from the light
            pull = np.where(lit_side, 0.42, 0.62)[..., None]
            ol = base + (_INK - base) * pull
            ol[nb == 0] = _INK
            ol = ol * amb
            out[ring, :3] = np.clip(ol[ring], 0, 255).astype(np.uint8)
            out[ring, 3] = 255
    return out
