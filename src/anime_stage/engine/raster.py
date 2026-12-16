"""Signed-distance shape rasteriser for procedurally drawn pixel-art figures.

A :class:`Canvas` maps a continuous *design space* (x right, y up, feet on y = 0) onto a
small pixel grid.  Shapes are described by signed-distance fields sampled once per pixel
centre, so every curve is drawn crisply at whatever size the sprite is rendered — there is
no source bitmap to scale.  Each paint records, per pixel:

* ``mat``   material id (palette ramp)
* ``tone``  shade index on that ramp (cel-shaded from the shape's own form)
* ``grp``   part group, used to draw separation lines between overlapping parts
* ``seq``   paint order, so lines land on the part that sits *behind*

Form shading comes from the distance field itself: its gradient is the outward normal at
the edge, and the depth inside the shape says how much the surface has turned toward the
viewer.  Dotting that pseudo-normal with the light gives soft-looking volumes that are then
snapped to discrete cel bands.
"""

from __future__ import annotations

import math
from typing import Iterable, Optional, Sequence, Tuple, Union

import numpy as np

Point = Tuple[float, float]
MatSel = Union[int, Sequence[int], None]

MAX_TONE = 4


# --------------------------------------------------------------------------- distance fields
def sd_circle(X: np.ndarray, Y: np.ndarray, cx: float, cy: float, r: float) -> np.ndarray:
    return np.hypot(X - cx, Y - cy) - r


def _clip01(a: np.ndarray) -> np.ndarray:
    """Clamp a freshly computed array to 0..1 in place (cheaper than ``np.clip`` on small windows)."""
    np.maximum(a, 0.0, out=a)
    np.minimum(a, 1.0, out=a)
    return a


def sd_ellipse(
    X: np.ndarray, Y: np.ndarray, cx: float, cy: float, rx: float, ry: float, rot: float = 0.0
) -> np.ndarray:
    """Approximate ellipse distance (exact on the boundary, smooth inside)."""
    dx, dy = X - cx, Y - cy
    if rot:
        c, s = math.cos(rot), math.sin(rot)
        dx, dy = dx * c + dy * s, -dx * s + dy * c
    return (np.hypot(dx / rx, dy / ry) - 1.0) * min(rx, ry)


def sd_capsule(
    X: np.ndarray, Y: np.ndarray, a: Point, b: Point, ra: float, rb: Optional[float] = None
) -> np.ndarray:
    """Tapered capsule from `a` (radius ra) to `b` (radius rb)."""
    rb = ra if rb is None else rb
    ex, ey = b[0] - a[0], b[1] - a[1]
    ll = ex * ex + ey * ey
    wx, wy = X - a[0], Y - a[1]
    if ll < 1e-9:
        return np.hypot(wx, wy) - max(ra, rb)
    t = _clip01((wx * ex + wy * ey) / ll)
    return np.hypot(wx - ex * t, wy - ey * t) - (ra + (rb - ra) * t)


def sd_poly(X: np.ndarray, Y: np.ndarray, pts: Sequence[Point], r: float = 0.0) -> np.ndarray:
    """Polygon distance (any simple polygon), optionally inflated/rounded by `r`."""
    V = np.asarray(pts, dtype=np.float32)
    Vj = np.roll(V, 1, axis=0)
    ex = (Vj[:, 0] - V[:, 0])[:, None, None]
    ey = (Vj[:, 1] - V[:, 1])[:, None, None]
    vy = V[:, 1][:, None, None]
    vjy = Vj[:, 1][:, None, None]
    wx = X[None] - V[:, 0][:, None, None]
    wy = Y[None] - vy
    t = _clip01((wx * ex + wy * ey) / np.maximum(ex * ex + ey * ey, 1e-9))
    bx, by = wx - ex * t, wy - ey * t
    d2 = (bx * bx + by * by).min(axis=0)
    c1 = Y[None] >= vy
    c2 = Y[None] < vjy
    c3 = ex * wy > ey * wx
    crossings = ((c1 & c2 & c3) | (~c1 & ~c2 & ~c3)).sum(axis=0)
    return np.where(crossings % 2 == 1, -1.0, 1.0) * np.sqrt(d2) - r


def sd_ribbon(X: np.ndarray, Y: np.ndarray, pts: np.ndarray, radii: np.ndarray) -> np.ndarray:
    """Union of tapered capsules along a polyline: a smooth variable-width stroke."""
    P = np.asarray(pts, dtype=np.float32)
    R = np.asarray(radii, dtype=np.float32)
    ax = P[:-1, 0][:, None, None]
    ay = P[:-1, 1][:, None, None]
    ex = (P[1:, 0] - P[:-1, 0])[:, None, None]
    ey = (P[1:, 1] - P[:-1, 1])[:, None, None]
    ra = R[:-1][:, None, None]
    dr = (R[1:] - R[:-1])[:, None, None]
    wx, wy = X[None] - ax, Y[None] - ay
    t = _clip01((wx * ex + wy * ey) / np.maximum(ex * ex + ey * ey, 1e-9))
    d = np.hypot(wx - ex * t, wy - ey * t) - (ra + dr * t)
    return d.min(axis=0)


def smin(a: np.ndarray, b: np.ndarray, k: float) -> np.ndarray:
    """Smooth union of two distance fields (blend radius k)."""
    h = _clip01(0.5 + 0.5 * (b - a) / k)
    return b + (a - b) * h - k * h * (1.0 - h)


def bezier(p0: Point, p1: Point, p2: Point, n: int = 6) -> np.ndarray:
    """Sample a quadratic Bezier at n + 1 points -> (n + 1, 2)."""
    t = np.linspace(0.0, 1.0, n + 1, dtype=np.float32)[:, None]
    a = np.asarray(p0, dtype=np.float32)
    b = np.asarray(p1, dtype=np.float32)
    c = np.asarray(p2, dtype=np.float32)
    return (1 - t) ** 2 * a + 2 * (1 - t) * t * b + t**2 * c


def taper(w0: float, w1: float, n: int = 6, belly: float = 0.0) -> np.ndarray:
    """Width profile from w0 to w1 over n + 1 samples, optionally swelling in the middle."""
    t = np.linspace(0.0, 1.0, n + 1, dtype=np.float32)
    return w0 + (w1 - w0) * t + belly * np.sin(t * math.pi)


# --------------------------------------------------------------------------- canvas
def _gradient(d: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """(d/dx, d/dy) of a field sampled on the pixel grid, y up; central differences inside,
    one-sided at the borders (what ``np.gradient`` computes, without its overhead)."""
    gx = np.empty_like(d)
    gx[:, 1:-1] = (d[:, 2:] - d[:, :-2]) * 0.5
    gx[:, 0] = d[:, 1] - d[:, 0]
    gx[:, -1] = d[:, -1] - d[:, -2]
    gy = np.empty_like(d)
    gy[1:-1] = (d[:-2] - d[2:]) * 0.5
    gy[0] = d[0] - d[1]
    gy[-1] = d[-2] - d[-1]
    return gx, gy


class Region:
    """A clipped pixel window of the canvas with its design-space coordinates."""

    __slots__ = ("rows", "cols", "X", "Y")

    def __init__(self, rows: slice, cols: slice, X: np.ndarray, Y: np.ndarray) -> None:
        self.rows, self.cols, self.X, self.Y = rows, cols, X, Y

    @property
    def sl(self) -> Tuple[slice, slice]:
        return self.rows, self.cols


class Canvas:
    """Indexed pixel canvas addressed in design units."""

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
        self.xs = ((np.arange(self.w, dtype=np.float32) + 0.5) - self.ox) / self.sx
        self.ys = (self.oy - (np.arange(self.h, dtype=np.float32) + 0.5)) / self.sy
        self.mat = np.zeros((self.h, self.w), dtype=np.uint8)
        self.tone = np.zeros((self.h, self.w), dtype=np.uint8)
        self.grp = np.zeros((self.h, self.w), dtype=np.uint8)
        self.seq = np.zeros((self.h, self.w), dtype=np.uint16)
        self.shadowed = np.zeros((self.h, self.w), dtype=bool)
        self.light_dir = 1 if light_dir >= 0 else -1
        self.L = (0.58 * self.light_dir, 0.81)  # toward the light, design space (y up)
        self._n = 0

    # ------------------------------------------------------------ helpers
    def thin(self, r: float, px: float = 0.56) -> float:
        """Clamp a radius so strokes stay at least ~1 pixel wide at any sprite size."""
        return max(r, px * self.px)

    def region(self, x0: float, y0: float, x1: float, y1: float, pad: float = 0.0) -> Optional[Region]:
        """Pixel window covering the design-space box (x0, y0)-(x1, y1)."""
        if x1 < x0:
            x0, x1 = x1, x0
        if y1 < y0:
            y0, y1 = y1, y0
        pad += self.px
        c0 = max(0, int(math.floor(self.ox + (x0 - pad) * self.sx)))
        c1 = min(self.w, int(math.ceil(self.ox + (x1 + pad) * self.sx)) + 1)
        r0 = max(0, int(math.floor(self.oy - (y1 + pad) * self.sy)))
        r1 = min(self.h, int(math.ceil(self.oy - (y0 - pad) * self.sy)) + 1)
        if c1 <= c0 or r1 <= r0:
            return None
        return Region(slice(r0, r1), slice(c0, c1), self.xs[None, c0:c1], self.ys[r0:r1, None])

    def region_pts(self, pts: Iterable[Point], pad: float = 0.0) -> Optional[Region]:
        arr = np.asarray(list(pts) if not isinstance(pts, np.ndarray) else pts, dtype=np.float32)
        return self.region(
            float(arr[:, 0].min()), float(arr[:, 1].min()), float(arr[:, 0].max()), float(arr[:, 1].max()), pad
        )

    def _select(self, sl: Tuple[slice, slice], mats: MatSel, grps: MatSel) -> Optional[np.ndarray]:
        sel: Optional[np.ndarray] = None
        if mats is not None:
            m = self.mat[sl]
            sel = (m == mats) if isinstance(mats, (int, np.integer)) else np.isin(m, list(mats))
        if grps is not None:
            g = self.grp[sl]
            gs = (g == grps) if isinstance(grps, (int, np.integer)) else np.isin(g, list(grps))
            sel = gs if sel is None else (sel & gs)
        return sel

    # ------------------------------------------------------------ painting
    def paint(
        self,
        reg: Optional[Region],
        d: Optional[np.ndarray],
        mat: int,
        shade: int = 2,
        grp: Optional[int] = None,
        form: float = 0.0,
        bevel: float = 4.0,
        cast: float = 0.0,
        only: MatSel = None,
        only_grp: MatSel = None,
        lo: float = -0.32,
        hi: float = 0.58,
    ) -> None:
        """Fill where d < 0.

        grp     part group for separation lines; None paints a decal that keeps whatever
                group (and paint order) the pixels underneath already have
        form    strength of the shape's own volume shading (0 = flat)
        bevel   depth (design units) over which the surface turns to face the viewer
        cast    length of the drop shadow this part throws on whatever lies behind it
        only    restrict to pixels already holding these materials (decals, patterns)
        """
        if reg is None or d is None:
            return
        sl = reg.sl
        mask = d < 0.0
        sel = self._select(sl, only, only_grp)
        if sel is not None:
            mask = mask & sel
        if not mask.any():
            return
        self._n += 1

        if cast > 0.0:
            self._cast_shadow(reg, mask, -1 if grp is None else grp, cast)

        if form > 0.0 and d.shape[0] >= 2 and d.shape[1] >= 2:
            gx, gy = _gradient(d)
            inv = 1.0 / (np.sqrt(gx * gx + gy * gy) + 1e-6)
            k = _clip01(1.0 + d / max(bevel, 1e-3))
            f = (gx * self.L[0] + gy * self.L[1]) * inv * k * form
            t = np.full(d.shape, shade, dtype=np.int16)
            t += f > hi
            t -= f < lo
            np.maximum(t, 0, out=t)
            np.minimum(t, MAX_TONE, out=t)
            np.copyto(self.tone[sl], t, where=mask, casting="unsafe")
        else:
            np.putmask(self.tone[sl], mask, shade)
        np.putmask(self.mat[sl], mask, mat)
        if grp is not None:
            np.putmask(self.grp[sl], mask, grp)
            np.putmask(self.seq[sl], mask, self._n)
        np.putmask(self.shadowed[sl], mask, False)

    def _cast_shadow(self, reg: Region, mask: np.ndarray, grp: int, length: float) -> None:
        """Darken what lies behind `mask`, offset away from the light (down and to the far side)."""
        dx = int(round(-self.L[0] * length * self.sx))
        dy = int(round(self.L[1] * length * self.sy))  # rows grow downward
        if dx == 0 and dy == 0:
            dy = 1
        r0, r1 = reg.rows.start + dy, reg.rows.stop + dy
        c0, c1 = reg.cols.start + dx, reg.cols.stop + dx
        tr0, tr1 = max(0, r0), min(self.h, r1)
        tc0, tc1 = max(0, c0), min(self.w, c1)
        if tr1 <= tr0 or tc1 <= tc0:
            return
        src = mask[tr0 - r0 : tr1 - r0, tc0 - c0 : tc1 - c0]
        tsl = (slice(tr0, tr1), slice(tc0, tc1))
        # Pixels the caster itself will cover are skipped: build its footprint in target space.
        own = np.zeros(src.shape, dtype=bool)
        or0, or1 = max(tr0, reg.rows.start), min(tr1, reg.rows.stop)
        oc0, oc1 = max(tc0, reg.cols.start), min(tc1, reg.cols.stop)
        if or1 > or0 and oc1 > oc0:
            own[or0 - tr0 : or1 - tr0, oc0 - tc0 : oc1 - tc0] = mask[
                or0 - reg.rows.start : or1 - reg.rows.start, oc0 - reg.cols.start : oc1 - reg.cols.start
            ]
        hit = src & ~own & (self.mat[tsl] != 0) & (self.grp[tsl] != grp) & ~self.shadowed[tsl]
        if not hit.any():
            return
        t = self.tone[tsl]
        t[hit] = np.maximum(t[hit], 1) - 1
        self.shadowed[tsl][hit] = True

    def shade(
        self,
        reg: Optional[Region],
        d: Optional[np.ndarray],
        delta: int = -1,
        mats: MatSel = None,
        grps: MatSel = None,
        set_to: Optional[int] = None,
    ) -> None:
        """Shift (or set) the tone of already-painted pixels inside d < 0."""
        if reg is None or d is None:
            return
        sl = reg.sl
        mask = (d < 0.0) & (self.mat[sl] != 0)
        sel = self._select(sl, mats, grps)
        if sel is not None:
            mask &= sel
        if not mask.any():
            return
        t = self.tone[sl]
        if set_to is not None:
            t[mask] = set_to
        else:
            t[mask] = np.clip(t[mask].astype(np.int16) + delta, 0, MAX_TONE).astype(np.uint8)

    # ------------------------------------------------------------ shape conveniences
    def ellipse(self, cx: float, cy: float, rx: float, ry: float, mat: int, shade: int = 2,
                rot: float = 0.0, **kw: object) -> None:
        r = max(rx, ry)
        reg = self.region(cx - r, cy - r, cx + r, cy + r)
        if reg is not None:
            kw.setdefault("bevel", min(rx, ry))
            self.paint(reg, sd_ellipse(reg.X, reg.Y, cx, cy, rx, ry, rot), mat, shade, **kw)  # type: ignore[arg-type]

    def capsule(self, a: Point, b: Point, ra: float, rb: Optional[float], mat: int, shade: int = 2,
                **kw: object) -> None:
        rb_ = ra if rb is None else rb
        r = max(ra, rb_)
        reg = self.region(min(a[0], b[0]) - r, min(a[1], b[1]) - r, max(a[0], b[0]) + r, max(a[1], b[1]) + r)
        if reg is not None:
            kw.setdefault("bevel", r)
            self.paint(reg, sd_capsule(reg.X, reg.Y, a, b, ra, rb_), mat, shade, **kw)  # type: ignore[arg-type]

    def poly(self, pts: Sequence[Point], mat: int, shade: int = 2, r: float = 0.0, **kw: object) -> None:
        reg = self.region_pts(pts, pad=r)
        if reg is not None:
            self.paint(reg, sd_poly(reg.X, reg.Y, pts, r), mat, shade, **kw)  # type: ignore[arg-type]

    def ribbon(self, pts: np.ndarray, radii: np.ndarray, mat: int, shade: int = 2, **kw: object) -> None:
        rmax = float(np.max(radii))
        reg = self.region_pts(pts, pad=rmax)
        if reg is not None:
            kw.setdefault("bevel", rmax)
            self.paint(reg, sd_ribbon(reg.X, reg.Y, pts, radii), mat, shade, **kw)  # type: ignore[arg-type]

    def lock(self, p0: Point, p1: Point, p2: Point, w0: float, w1: float, mat: int, shade: int = 2,
             n: int = 6, belly: float = 0.0, **kw: object) -> None:
        """A tapered curved lock (hair strand, tail, ribbon end) along a quadratic Bezier."""
        self.ribbon(bezier(p0, p1, p2, n), np.maximum(taper(w0, w1, n, belly), 0.05), mat, shade, **kw)

    def stroke(self, pts: Sequence[Point], mat: int, shade: int = 2, width: float = 0.0,
               **kw: object) -> None:
        """Thin line through `pts`, never thinner than a pixel."""
        arr = np.asarray(pts, dtype=np.float32)
        r = self.thin(width * 0.5)
        self.ribbon(arr, np.full(len(arr), r, dtype=np.float32), mat, shade, **kw)

    def curve(self, p0: Point, p1: Point, p2: Point, mat: int, shade: int = 2, width: float = 0.0,
              n: int = 5, **kw: object) -> None:
        self.stroke(bezier(p0, p1, p2, n), mat, shade, width, **kw)  # type: ignore[arg-type]

    def dot(self, x: float, y: float, mat: int, shade: int = 2, r: float = 0.0, **kw: object) -> None:
        rr = self.thin(r)
        reg = self.region(x - rr, y - rr, x + rr, y + rr)
        if reg is not None:
            self.paint(reg, sd_circle(reg.X, reg.Y, x, y, rr), mat, shade, **kw)  # type: ignore[arg-type]

    def tone_ellipse(self, cx: float, cy: float, rx: float, ry: float, delta: int = -1,
                     rot: float = 0.0, **kw: object) -> None:
        r = max(rx, ry)
        reg = self.region(cx - r, cy - r, cx + r, cy + r)
        if reg is not None:
            self.shade(reg, sd_ellipse(reg.X, reg.Y, cx, cy, rx, ry, rot), delta, **kw)  # type: ignore[arg-type]

    def tone_ribbon(self, pts: np.ndarray, radii: np.ndarray, delta: int = -1, **kw: object) -> None:
        reg = self.region_pts(pts, pad=float(np.max(radii)))
        if reg is not None:
            self.shade(reg, sd_ribbon(reg.X, reg.Y, pts, radii), delta, **kw)  # type: ignore[arg-type]

    def tone_curve(self, p0: Point, p1: Point, p2: Point, delta: int = -1, width: float = 0.0,
                   n: int = 5, **kw: object) -> None:
        pts = bezier(p0, p1, p2, n)
        self.tone_ribbon(pts, np.full(len(pts), self.thin(width * 0.5), dtype=np.float32), delta, **kw)

    def tone_poly(self, pts: Sequence[Point], delta: int = -1, r: float = 0.0, **kw: object) -> None:
        reg = self.region_pts(pts, pad=r)
        if reg is not None:
            self.shade(reg, sd_poly(reg.X, reg.Y, pts, r), delta, **kw)  # type: ignore[arg-type]

    # ------------------------------------------------------------ queries
    def filled(self) -> np.ndarray:
        return self.mat != 0
