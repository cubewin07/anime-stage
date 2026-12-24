"""Batch rasteriser for procedurally drawn pixel-art figures.

A :class:`Canvas` maps a continuous *design space* (x right, y up, feet on y = 0) onto a
small pixel grid.  Drawing calls only *record* closed spline outlines, tapered ribbons and
pixel stamps; :meth:`Canvas.raster` then fills all of them in a single vectorised scanline
pass (non-zero winding, sampled at pixel centres).  A whole character costs about as much
as a handful of separately drawn shapes, which is what lets hair, cloth and bodies be
simulated and redrawn live instead of being played back from a fixed set of frames.

The result is one buffer of shape ids.  Every shape carries its material, base tone and how
it is lit (see :mod:`anime_stage.engine.cel`), so shading happens once per visible pixel.
"""

from __future__ import annotations

import math
from typing import Dict, List, Optional, Sequence, Tuple, Union

import numpy as np

Point = Tuple[float, float]
Clip = Union[int, Sequence[int], None]

MAX_TONE = 4

# How a shape is separated from what lies behind it.
EDGE_NONE, EDGE_SOFT, EDGE_INK = 0, 1, 2


def corner(x: float, y: float) -> Tuple[float, float, int]:
    """An outline point where the curve breaks instead of passing smoothly."""
    return (x, y, 1)


def bezier(p0: Point, p1: Point, p2: Point, n: int = 6) -> List[Point]:
    """n + 1 points on a quadratic Bezier curve."""
    out = []
    for i in range(n + 1):
        t = i / n
        a, b, c = (1 - t) * (1 - t), 2 * (1 - t) * t, t * t
        out.append((a * p0[0] + b * p1[0] + c * p2[0], a * p0[1] + b * p1[1] + c * p2[1]))
    return out


def taper(w0: float, w1: float, n: int, belly: float = 0.0, tip: float = 0.0) -> List[float]:
    """n widths from w0 to w1, swelling by `belly` in between; `tip` > 0 sharpens the end."""
    out = []
    for i in range(n):
        t = i / (n - 1)
        w = w0 + (w1 - w0) * t + belly * math.sin(t * math.pi)
        if tip > 0.0:
            w *= (1.0 - t ** (1.0 / tip)) if t < 1.0 else 0.0
        out.append(max(0.0, w))
    return out


class Raster:
    """What :meth:`Canvas.raster` returns: the visible shape per pixel plus per-shape tables."""

    __slots__ = ("ids", "mat", "tone", "layer", "form", "lit", "cast", "edge", "shades")

    def __init__(self, ids: np.ndarray, attrs: np.ndarray, shades: List[Tuple[np.ndarray, int, int, bool]]) -> None:
        self.ids = ids
        self.mat, self.tone, self.layer, self.form, self.lit, self.cast, self.edge = attrs
        self.shades = shades  # (flat pixel indices, layer they apply to, amount, absolute?)


class Canvas:
    """Records shapes in design units and rasterises them together."""

    def __init__(
        self,
        h: int,
        w: int,
        scale: float,
        origin: Tuple[float, float],
        light_dir: int = 1,
        squash: Tuple[float, float] = (1.0, 1.0),
    ) -> None:
        self.h, self.w = int(h), int(w)
        self.scale = float(scale)
        self.ox, self.oy = float(origin[0]), float(origin[1])
        self.sx = self.scale * float(squash[0])
        self.sy = self.scale * float(squash[1])
        self.px = 1.0 / self.scale  # one pixel in design units
        self.light_dir = 1 if light_dir >= 0 else -1
        self._x: List[float] = []
        self._y: List[float] = []
        self._c: List[int] = []
        self._n: List[int] = []
        # Shape 0 is "nothing"; rows are mat, tone, layer, form, lit, cast, edge.
        self._attrs: List[Tuple[int, ...]] = [(0, 0, 0, 0, 0, 0, 0)]
        self._n.append(0)
        self._clips: Dict[int, Tuple[int, ...]] = {}
        self._shade: Dict[int, Tuple[int, bool]] = {}
        self._runs: List[Tuple[int, int, int, int]] = []  # sid, row, col, length
        self._layers = 0
        self._raster: Optional[Raster] = None

    # ------------------------------------------------------------ recording
    def _shape(self, mat: int, tone: int, form: float, lit: float, cast: float, edge: int,
               clip: Clip, on: Optional[int]) -> int:
        sid = len(self._attrs)
        if clip is not None:
            parents = (clip,) if isinstance(clip, int) else tuple(clip)
            self._clips[sid] = parents
            layer = self._attrs[parents[0]][2]
        elif on is not None:
            layer = self._attrs[on][2]
        else:
            self._layers += 1
            layer = self._layers
        s = self.scale
        self._attrs.append((
            mat, tone, layer,
            0 if form <= 0.0 else max(1, int(form * s + 0.5)),
            0 if lit <= 0.0 else max(1, int(lit * s + 0.5)),
            0 if cast <= 0.0 else max(1, int(cast * s + 0.5)),
            edge,
        ))
        self._raster = None
        return sid

    def shape(self, pts: Sequence[Sequence[float]], mat: int, tone: int = 2, form: float = 0.0,
              lit: float = 0.0, cast: float = 0.0, edge: int = EDGE_SOFT, clip: Clip = None,
              on: Optional[int] = None) -> int:
        """A closed smooth outline through `pts` (use :func:`corner` for sharp points).

        form    width of the shadow along the side facing away from the light
        lit     width of the highlight along the side facing the light
        cast    length of the shadow thrown on whatever lies behind
        clip    paint only inside these earlier shapes, as a pattern on their surface
        on      belong to the surface of an earlier shape without being cut off by it
        """
        sid = self._shape(mat, tone, form, lit, cast, edge, clip, on)
        self._outline(pts)
        return sid

    def _outline(self, pts: Sequence[Sequence[float]]) -> None:
        xs, ys, cs = self._x, self._y, self._c
        for p in pts:
            xs.append(p[0])
            ys.append(p[1])
            cs.append(1 if len(p) > 2 else 0)
        self._n.append(len(pts))

    def poly(self, pts: Sequence[Sequence[float]], mat: int, tone: int = 2, **kw: object) -> int:
        """A closed outline with straight sides."""
        return self.shape([(p[0], p[1], 1) for p in pts], mat, tone, **kw)  # type: ignore[arg-type]

    def ribbon(self, pts: Sequence[Sequence[float]], radii: Sequence[float], mat: int, tone: int = 2,
               form: float = 0.0, lit: float = 0.0, cast: float = 0.0, edge: int = EDGE_SOFT,
               clip: Clip = None, on: Optional[int] = None) -> int:
        """A stroke of varying half-width along a polyline: limbs, locks, tails, cloth ends."""
        sid = self._shape(mat, tone, form, lit, cast, edge, clip, on)
        self._stroke_outline(pts, radii)
        return sid

    def _stroke_outline(self, pts: Sequence[Sequence[float]], radii: Sequence[float]) -> None:
        n = len(pts)
        xs, ys, cs = self._x, self._y, self._c
        right: List[Tuple[float, float, int]] = []
        last = n - 1
        for i in range(n):
            x, y = pts[i][0], pts[i][1]
            a = pts[i - 1] if i else pts[0]
            b = pts[i + 1] if i < last else pts[last]
            tx, ty = b[0] - a[0], b[1] - a[1]
            ln = math.sqrt(tx * tx + ty * ty) or 1.0
            r = radii[i]
            nx, ny = -ty / ln * r, tx / ln * r
            # Ends are cut square on long thin strokes and round off by themselves on stout ones.
            c = 1 if (i == 0 or i == last) and (r < 0.35 or ln > 2.5 * r) else 0
            xs.append(x + nx)
            ys.append(y + ny)
            cs.append(c)
            right.append((x - nx, y - ny, c))
        for x, y, c in reversed(right):
            xs.append(x)
            ys.append(y)
            cs.append(c)
        self._n.append(2 * n)

    def ellipse(self, cx: float, cy: float, rx: float, ry: float, mat: int, tone: int = 2,
                rot: float = 0.0, **kw: object) -> int:
        c, s = math.cos(rot), math.sin(rot)
        k = 0.70710678
        pts = []
        for ux, uy in ((1, 0), (k, k), (0, 1), (-k, k), (-1, 0), (-k, -k), (0, -1), (k, -k)):
            x, y = ux * rx, uy * ry
            pts.append((cx + x * c - y * s, cy + x * s + y * c))
        return self.shape(pts, mat, tone, **kw)  # type: ignore[arg-type]

    def lock(self, p0: Point, p1: Point, p2: Point, w0: float, mat: int, tone: int = 2, w1: float = 0.0,
             belly: float = 0.0, n: int = 6, **kw: object) -> int:
        """A curved strand from p0 to p2, pulled toward p1, tapering from w0 to a point."""
        return self.ribbon(bezier(p0, p1, p2, n - 1), taper(w0, w1, n, belly), mat, tone, **kw)  # type: ignore[arg-type]

    def stroke(self, pts: Sequence[Sequence[float]], mat: int, tone: int = 2, width: float = 0.0,
               **kw: object) -> int:
        """A line through `pts`, never thinner than a pixel."""
        r = max(width * 0.5, 0.56 * self.px)
        return self.ribbon(pts, [r] * len(pts), mat, tone, **kw)  # type: ignore[arg-type]

    def dot(self, x: float, y: float, r: float, mat: int, tone: int = 2, **kw: object) -> int:
        """A round spot, at least one pixel."""
        if r * self.scale < 0.8:
            c, row = self.pixel(x, y)
            return self.stamp(c, row, ("#",), {"#": (mat, tone)}, **kw)[0]  # type: ignore[arg-type]
        return self.ellipse(x, y, r, r, mat, tone, **kw)

    # ------------------------------------------------------------ tone only
    def shade(self, pts: Sequence[Sequence[float]], clip: Clip, amount: int = -1, absolute: bool = False,
              radii: Optional[Sequence[float]] = None) -> None:
        """Darken or lighten part of a surface: folds, shine, painted shadows.

        `pts` is an outline, or a centre line when `radii` are given.
        """
        sid = self._shape(0, 0, 0.0, 0.0, 0.0, 0, clip, None)
        self._shade[sid] = (amount, absolute)
        if radii is None:
            self._outline(pts)
        else:
            self._stroke_outline(pts, radii)

    def fold(self, pts: Sequence[Sequence[float]], clip: Clip, amount: int = -1, width: float = 0.0) -> None:
        """A crease along a line, at least a pixel wide."""
        r = max(width * 0.5, 0.56 * self.px)
        self.shade(pts, clip, amount, radii=[r] * len(pts))

    # ------------------------------------------------------------ pixels
    def pixel(self, x: float, y: float) -> Tuple[int, int]:
        """(column, row) of the pixel at a design-space point."""
        return int(math.floor(self.ox + x * self.sx)), int(math.floor(self.oy - y * self.sy))

    def stamp(self, col: int, row: int, rows: Sequence[str], legend: Dict[str, Tuple[int, int]],
              clip: Clip = None, on: Optional[int] = None, flip: bool = False, edge: int = EDGE_NONE,
              **_: object) -> List[int]:
        """Paint a small hand-placed pixel pattern whose top left corner is (col, row).

        Faces use this: features are fitted to the pixel grid, so they stay crisp and do not
        shimmer while the head moves by fractions of a pixel.
        """
        sids: Dict[str, int] = {}
        for dy, line in enumerate(rows):
            if flip:
                line = line[::-1]
            i, n = 0, len(line)
            while i < n:
                ch = line[i]
                j = i + 1
                while j < n and line[j] == ch:
                    j += 1
                look = legend.get(ch)
                if look is not None:
                    sid = sids.get(ch)
                    if sid is None:
                        base = on if on is not None or not sids else next(iter(sids.values()))
                        sid = sids[ch] = self._shape(look[0], look[1], 0.0, 0.0, 0.0, edge, clip, base)
                        self._n.append(0)
                    self._runs.append((sid, row + dy, col + i, j - i))
                i = j
        return list(sids.values())

    # ------------------------------------------------------------ rasterising
    def _outline_crossings(self) -> np.ndarray:
        """Sorted integer keys (shape, row, column, direction) of all outline crossings."""
        h, w = self.h, self.w
        counts = np.array(self._n, dtype=np.int64)
        total = int(counts.sum())
        parts: List[np.ndarray] = []
        if total:
            x = np.array(self._x, dtype=np.float32) * self.sx + self.ox
            y = self.oy - np.array(self._y, dtype=np.float32) * self.sy
            sharp = np.array(self._c, dtype=bool)
            sid = np.repeat(np.arange(len(counts)), counts)
            ends = np.cumsum(counts)
            has = counts > 0
            first, last = (ends - counts)[has], ends[has] - 1
            nxt = np.arange(1, total + 1)
            nxt[last] = first
            prv = np.arange(-1, total - 1)
            prv[first] = last

            # Chord-length Catmull-Rom: smooth through every point and free of overshoot.
            dx, dy = x[nxt] - x, y[nxt] - y
            d = np.sqrt(dx * dx + dy * dy) + 1e-5
            ux, uy, dp = dx / d, dy / d, d[prv]
            inv = 1.0 / (d + dp)
            vx, vy = (dp * ux + d * ux[prv]) * inv, (dp * uy + d * uy[prv]) * inv
            m0x, m0y, m1x, m1y = vx * d, vy * d, vx[nxt] * d, vy[nxt] * d
            c1 = sharp[nxt]
            only0, only1, both = sharp & ~c1, c1 & ~sharp, sharp & c1
            m0x = np.where(only0, 1.5 * dx - 0.5 * m1x, m0x)
            m0y = np.where(only0, 1.5 * dy - 0.5 * m1y, m0y)
            m1x = np.where(only1, 1.5 * dx - 0.5 * m0x, m1x)
            m1y = np.where(only1, 1.5 * dy - 0.5 * m0y, m1y)
            m0x, m1x = np.where(both, dx, m0x), np.where(both, dx, m1x)
            m0y, m1y = np.where(both, dy, m0y), np.where(both, dy, m1y)

            k = 3 if self.scale < 0.6 else 4 if self.scale < 1.3 else 6
            t = np.arange(k + 1, dtype=np.float32) / k
            t2, t3 = t * t, t * t * t
            h00, h10, h01, h11 = 2 * t3 - 3 * t2 + 1, t3 - 2 * t2 + t, 3 * t2 - 2 * t3, t3 - t2
            qx = x[:, None] * h00 + m0x[:, None] * h10 + x[nxt][:, None] * h01 + m1x[:, None] * h11
            qy = y[:, None] * h00 + m0y[:, None] * h10 + y[nxt][:, None] * h01 + m1y[:, None] * h11
            x0, x1 = qx[:, :-1].ravel(), qx[:, 1:].ravel()
            y0, y1 = qy[:, :-1].ravel(), qy[:, 1:].ravel()
            esid = np.repeat(sid, k)

            # Rows whose centre each edge crosses.
            r0 = np.ceil(np.minimum(y0, y1) - 0.5).astype(np.int64)
            r1 = np.ceil(np.maximum(y0, y1) - 0.5).astype(np.int64)
            np.clip(r0, 0, h, out=r0)
            np.clip(r1, 0, h, out=r1)
            rows = r1 - r0
            live = rows > 0
            if live.any():
                rows, r0, x0, x1, y0, y1, esid = (a[live] for a in (rows, r0, x0, x1, y0, y1, esid))
                offs = np.cumsum(rows) - rows
                row = np.repeat(r0 - offs, rows) + np.arange(int(rows.sum()))
                slope = (x1 - x0) / (y1 - y0)
                cross = np.repeat(x0 - (y0 - 0.5) * slope, rows) + row * np.repeat(slope, rows)
                col = np.ceil(cross - 0.5).astype(np.int64)
                np.clip(col, 0, w, out=col)
                down = np.repeat((y1 > y0).astype(np.int64), rows)
                parts.append((((np.repeat(esid, rows) * h + row) * (w + 1) + col) << 1) + down)
        if self._runs:
            runs = np.array(self._runs, dtype=np.int64)
            runs = runs[(runs[:, 1] >= 0) & (runs[:, 1] < h)]
            base = (runs[:, 0] * h + runs[:, 1]) * (w + 1)
            parts.append((base + np.clip(runs[:, 2], 0, w) << 1) + 1)
            parts.append(base + np.clip(runs[:, 2] + runs[:, 3], 0, w) << 1)
        if not parts:
            return np.zeros(0, dtype=np.int64)
        keys = np.concatenate(parts)
        keys.sort()
        return keys

    def raster(self) -> Raster:
        """Fill everything recorded so far. The result is kept until something is added."""
        if self._raster is not None:
            return self._raster
        h, w = self.h, self.w
        ids = np.zeros(h * w, dtype=np.int16)
        attrs = np.array(self._attrs, dtype=np.int16).T
        shades: List[Tuple[np.ndarray, int, int, bool]] = []
        keys = self._outline_crossings()
        if keys.size:
            # Directions sum to zero along every row of a shape, so one running sum over all
            # crossings is the winding number everywhere.
            wind = np.cumsum(((keys & 1) << 1) - 1)
            pos = keys >> 1
            rowkey, col = np.divmod(pos, w + 1)
            length = np.zeros_like(col)
            length[:-1] = col[1:] - col[:-1]
            keep = (wind != 0) & (length > 0)
            rowkey, col, length = rowkey[keep], col[keep], length[keep]
            sid, row = np.divmod(rowkey, h)
            ends = np.cumsum(length)
            total = int(ends[-1]) if ends.size else 0
            pix = np.repeat(row * w + col - (ends - length), length) + np.arange(total)

            if self._clips:
                bounds = np.searchsorted(sid, np.arange(len(self._attrs) + 1))
                cuts = np.concatenate(([0], ends))[bounds]
                keep_px = np.ones(total, dtype=bool)
                stencils: Dict[int, np.ndarray] = {}
                for child, parents in self._clips.items():
                    a, b = int(cuts[child]), int(cuts[child + 1])
                    if a == b:
                        continue
                    inside = None
                    for parent in parents:
                        st = stencils.get(parent)
                        if st is None:
                            st = np.zeros(h * w, dtype=bool)
                            pa, pb = int(cuts[parent]), int(cuts[parent + 1])
                            span = pix[pa:pb]
                            st[span[keep_px[pa:pb]] if parent in self._clips else span] = True
                            stencils[parent] = st
                        hit = st[pix[a:b]]
                        inside = hit if inside is None else (inside | hit)
                    assert inside is not None
                    change = self._shade.get(child)
                    if change is not None:
                        shades.append((pix[a:b][inside], int(attrs[2, child]), change[0], change[1]))
                        keep_px[a:b] = False
                    else:
                        keep_px[a:b] = inside
                pix = pix[keep_px]
                ids[pix] = np.repeat(sid, length)[keep_px]
            else:
                ids[pix] = np.repeat(sid, length)
        self._raster = Raster(ids.reshape(h, w), attrs, shades)
        return self._raster

    # ------------------------------------------------------------ queries
    def filled(self) -> np.ndarray:
        return self.raster().ids != 0

    def materials(self) -> np.ndarray:
        """Material id per pixel (0 where nothing was painted)."""
        r = self.raster()
        return r.mat[r.ids]
