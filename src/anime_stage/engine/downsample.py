"""Pixel-art-aware half-scale (mip) of indexed sprites for small panels / half-block mode.

Down-sampling happens on the *indexed* canvas (material + shade), not RGB, so the result
is re-finished with fresh outlines and rim light at the smaller size instead of smearing.
"""

from __future__ import annotations

from typing import Optional

import numpy as np

from anime_stage.engine.palette import EMPTY, LINE, MaterialTable
from anime_stage.engine.rig import IndexedCanvas

# Small features that must survive down-sampling (eyes, mouths) get extra weight.
_DETAIL_WEIGHTS = {"ink": 3.2, "mouth": 3.1, "white": 0.9}


def half_scale(canvas: IndexedCanvas, table: Optional[MaterialTable] = None) -> IndexedCanvas:
    h, w = canvas.shape
    h2, w2 = h // 2, w // 2
    m = canvas.mat[: h2 * 2, : w2 * 2].reshape(h2, 2, w2, 2).transpose(0, 2, 1, 3).reshape(h2, w2, 4)
    s = canvas.shade[: h2 * 2, : w2 * 2].reshape(h2, 2, w2, 2).transpose(0, 2, 1, 3).reshape(h2, w2, 4)
    a = canvas.aux[: h2 * 2, : w2 * 2].reshape(h2, 2, w2, 2).transpose(0, 2, 1, 3).reshape(h2, w2, 4)

    weights = np.ones(256, dtype=np.float32)
    weights[EMPTY] = 0.0
    weights[LINE] = 0.55
    if table is not None:
        for name, wt in _DETAIL_WEIGHTS.items():
            if table.has(name):
                weights[table.id_of(name)] = wt

    eq = m[..., :, None] == m[..., None, :]
    counts = eq.sum(-1).astype(np.float32)
    score = counts * weights[m]
    best = np.argmax(score, axis=-1)
    chosen = np.take_along_axis(m, best[..., None], axis=-1)[..., 0]

    nonempty = (m != EMPTY).sum(-1)
    solid_single = (nonempty == 1) & (chosen != LINE)
    keep = (nonempty >= 2) | solid_single
    chosen = np.where(keep, chosen, EMPTY).astype(np.uint8)

    same = m == chosen[..., None]
    shade_sum = np.where(same, s, 0).sum(-1).astype(np.float32)
    n_same = np.maximum(1, same.sum(-1))
    shade = np.round(shade_sum / n_same).astype(np.uint8)
    aux = np.take_along_axis(a, best[..., None], axis=-1)[..., 0].astype(np.uint8)
    aux = np.where(chosen == LINE, aux, 0).astype(np.uint8)
    shade = np.where(chosen == EMPTY, 0, shade).astype(np.uint8)
    return IndexedCanvas(chosen, shade, aux)
