"""Core types, pixel-art painting primitives and the static-layer cache.

A scene is split into two kinds of work:

* ``build(h, w) -> Static``: paints everything that never changes (sky, far and
  mid parallax layers, ground plane, static foreground framing) exactly once per
  ``(scene_id, h, w)``. The result is kept in a bounded LRU cache.
* ``animate_bg`` / ``animate_fg``: per-frame callbacks that only touch the pixels
  that move (stars, glows, weather, flicker). ``bg`` runs before characters are
  composited, ``fg`` after.

Painting is authored in a 320x180 reference frame and scaled to the target
canvas, so the same scene reads at both Kitty (~320x180) and half-block (~80x48)
sizes.
"""

from __future__ import annotations

import math
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Optional, Sequence, Tuple

import numpy as np

RGB = Tuple[int, int, int]

REF_W = 320.0
REF_H = 180.0

# 4x4 ordered-dither thresholds in (0, 1).
BAYER4 = (
    np.array(
        [[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]],
        dtype=np.float32,
    )
    + 0.5
) / 16.0


def bayer(h: int, w: int) -> np.ndarray:
    return np.tile(BAYER4, ((h + 3) // 4, (w + 3) // 4))[:h, :w]


def mix(a: Sequence[float], b: Sequence[float], t: float) -> RGB:
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))  # type: ignore[return-value]


def shade(c: Sequence[float], f: float) -> RGB:
    return tuple(int(max(0, min(255, round(c[i] * f)))) for i in range(3))  # type: ignore[return-value]


def interp_stops(stops: Sequence[Tuple[float, RGB]], p: np.ndarray) -> np.ndarray:
    """Piecewise-linear colour lookup for positions ``p`` in [0, 1] -> (N, 3) float."""
    pos = np.array([s[0] for s in stops], dtype=np.float32)
    cols = np.array([s[1] for s in stops], dtype=np.float32)
    out = np.empty((p.size, 3), dtype=np.float32)
    for c in range(3):
        out[:, c] = np.interp(p, pos, cols[:, c])
    return out


def smooth_noise(n: int, feature: float, seed: int) -> np.ndarray:
    """Deterministic 1D value noise in [-1, 1] with roughly ``feature`` px wavelength."""
    feature = max(1.0, feature)
    rng = np.random.default_rng(seed)
    k = int(n / feature) + 3
    pts = rng.uniform(-1.0, 1.0, size=k)
    x = np.arange(n, dtype=np.float32) / feature
    i = np.floor(x).astype(np.int64)
    f = x - i
    f = f * f * (3.0 - 2.0 * f)
    return pts[i] * (1.0 - f) + pts[i + 1] * f


def hash01(*vals: np.ndarray) -> np.ndarray:
    """Cheap deterministic hash of float arrays to [0, 1)."""
    acc = np.zeros(np.broadcast(*vals).shape, dtype=np.float64)
    for k, v in enumerate(vals):
        acc = acc + np.asarray(v, dtype=np.float64) * (12.9898 + 65.233 * k)
    return np.modf(np.abs(np.sin(acc) * 43758.5453))[0]


# --------------------------------------------------------------------------- #
# Static layer container + per-frame point/patch blending
# --------------------------------------------------------------------------- #


@dataclass
class Static:
    """Cached, pre-rendered state for one (scene, h, w)."""

    h: int
    w: int
    s: float
    base: np.ndarray  # (H, W, 3) uint8: sky + far + mid + ground
    sky_mask: np.ndarray  # (H, W) bool: pixels where open sky is visible
    fg_idx: Optional[np.ndarray] = None  # flat pixel indices of static foreground
    fg_val: Optional[np.ndarray] = None  # (N, 3) uint8 colours for fg_idx
    data: Dict[str, Any] = field(default_factory=dict)


def clip_points(h: int, w: int, ys: np.ndarray, xs: np.ndarray, *extra: np.ndarray):
    m = (ys >= 0) & (ys < h) & (xs >= 0) & (xs < w)
    return (ys[m], xs[m]) + tuple(e[m] if np.ndim(e) else e for e in extra)


def put_points(canvas: np.ndarray, ys: np.ndarray, xs: np.ndarray, cols: np.ndarray) -> None:
    """Opaque write of per-point colours (cols: (N,3) or (3,))."""
    h, w, _ = canvas.shape
    ys = ys.astype(np.int64)
    xs = xs.astype(np.int64)
    m = (ys >= 0) & (ys < h) & (xs >= 0) & (xs < w)
    if not m.any():
        return
    cols = np.asarray(cols)
    canvas[ys[m], xs[m]] = cols[m] if cols.ndim == 2 else cols


def blend_points(
    canvas: np.ndarray,
    ys: np.ndarray,
    xs: np.ndarray,
    col: Sequence[float],
    alpha: Any,
    mask: Optional[np.ndarray] = None,
) -> None:
    """Alpha-blend ``col`` onto points. ``alpha`` scalar or (N,). ``mask`` (H,W) gate."""
    h, w, _ = canvas.shape
    ys = ys.astype(np.int64)
    xs = xs.astype(np.int64)
    a = np.broadcast_to(np.asarray(alpha, dtype=np.float32), ys.shape)
    c = np.asarray(col, dtype=np.float32)
    m = (ys >= 0) & (ys < h) & (xs >= 0) & (xs < w) & (a > 0.0)
    ys, xs, a = ys[m], xs[m], a[m]
    if c.ndim == 2:
        c = c[m]
    if mask is not None and ys.size:
        g = mask[ys, xs]
        ys, xs, a = ys[g], xs[g], a[g]
        if c.ndim == 2:
            c = c[g]
    if not ys.size:
        return
    cur = canvas[ys, xs].astype(np.float32)
    canvas[ys, xs] = (cur + (c - cur) * a[:, None] + 0.5).astype(np.uint8)


def add_points(canvas: np.ndarray, ys: np.ndarray, xs: np.ndarray, cols: np.ndarray) -> None:
    """Additive light at points; cols (N,3) float (may be per-point scaled)."""
    h, w, _ = canvas.shape
    ys = ys.astype(np.int64)
    xs = xs.astype(np.int64)
    m = (ys >= 0) & (ys < h) & (xs >= 0) & (xs < w)
    if not m.any():
        return
    cols = np.asarray(cols, dtype=np.float32)
    cols = cols[m] if cols.ndim == 2 else cols
    cur = canvas[ys[m], xs[m]].astype(np.float32)
    canvas[ys[m], xs[m]] = np.minimum(255.0, cur + cols).astype(np.uint8)


_KERNELS: Dict[Tuple[int, int], np.ndarray] = {}


def glow_kernel(r: int, steps: int = 4) -> np.ndarray:
    """Stepped (posterised) radial falloff in [0,1], shape (2r+1, 2r+1)."""
    key = (r, steps)
    k = _KERNELS.get(key)
    if k is None:
        yy, xx = np.mgrid[-r : r + 1, -r : r + 1].astype(np.float32)
        d = np.sqrt(xx * xx + yy * yy) / max(1.0, r + 0.5)
        lin = np.clip(1.0 - d, 0.0, 1.0)
        k = np.ceil(lin * steps) / steps
        k = (k * k).astype(np.float32)
        _KERNELS[key] = k
    return k


def blend_glow(
    canvas: np.ndarray, cx: float, cy: float, r: int, col: Sequence[float], strength: float, steps: int = 4
) -> None:
    """Blend a stepped radial glow of ``col`` toward the canvas (lighten only)."""
    if r < 1 or strength <= 0:
        return
    h, w, _ = canvas.shape
    k = glow_kernel(int(r), steps)
    cx_i, cy_i = int(round(cx)), int(round(cy))
    x0, y0 = cx_i - r, cy_i - r
    x1, y1 = x0 + k.shape[1], y0 + k.shape[0]
    cx0, cy0, cx1, cy1 = max(0, x0), max(0, y0), min(w, x1), min(h, y1)
    if cx1 <= cx0 or cy1 <= cy0:
        return
    kk = k[cy0 - y0 : cy1 - y0, cx0 - x0 : cx1 - x0, None] * float(strength)
    patch = canvas[cy0:cy1, cx0:cx1].astype(np.float32)
    c = np.asarray(col, dtype=np.float32)
    out = patch + np.maximum(c - patch, 0.0) * kk
    canvas[cy0:cy1, cx0:cx1] = (out + 0.5).astype(np.uint8)


# --------------------------------------------------------------------------- #
# Painter: build-time drawing in a 320x180 reference frame
# --------------------------------------------------------------------------- #


class Painter:
    """Build-time pixel painter. Coordinates are in 320x180 reference units."""

    def __init__(self, h: int, w: int) -> None:
        self.h = max(1, int(h))
        self.w = max(1, int(w))
        self.kx = self.w / REF_W
        self.ky = self.h / REF_H
        self.s = max(0.15, min(self.kx, self.ky))
        self.img = np.zeros((self.h, self.w, 3), dtype=np.uint8)
        self.sky_ref: Optional[np.ndarray] = None
        self.fg = np.zeros((self.h, self.w, 3), dtype=np.uint8)
        self.fg_mask = np.zeros((self.h, self.w), dtype=bool)

    # -- coordinate helpers ------------------------------------------------- #
    def x(self, v: float) -> float:
        return v * self.kx

    def y(self, v: float) -> float:
        return v * self.ky

    def r(self, v: float) -> float:
        return v * self.s

    def X(self, v: float) -> int:
        return int(round(v * self.kx))

    def Y(self, v: float) -> int:
        return int(round(v * self.ky))

    def R(self, v: float, lo: int = 1) -> int:
        return max(lo, int(round(v * self.s)))

    @property
    def detailed(self) -> bool:
        """True for canvases large enough for 1px texture detail."""
        return self.s >= 0.55

    def target(self, fg: bool) -> np.ndarray:
        return self.fg if fg else self.img

    def _mark(self, ys: Any, xs: Any, mask: Optional[np.ndarray], fg: bool) -> None:
        if fg:
            if mask is None:
                self.fg_mask[ys, xs] = True
            else:
                self.fg_mask[ys, xs] |= mask

    # -- fills -------------------------------------------------------------- #
    def gradient(
        self,
        y0: float,
        y1: float,
        stops: Sequence[Tuple[float, RGB]],
        band: float = 8.0,
        dither: float = 0.34,
    ) -> None:
        """Posterised vertical gradient in ref-y [y0, y1) with dithering only in
        narrow transition rows between bands."""
        iy0 = max(0, self.Y(y0))
        iy1 = min(self.h, self.Y(y1))
        H = iy1 - iy0
        if H <= 0:
            return
        band_px = max(3.0, band * self.ky)
        n = max(2, int(round(H / band_px)))
        c = (np.arange(H, dtype=np.float32) + 0.5) / H * n
        k = np.minimum(np.floor(c).astype(np.int64), n - 1)
        frac = c - k
        d = float(np.clip(dither, 0.05, 0.9))
        tr = np.clip((frac - (1.0 - d)) / d, 0.0, 1.0)
        th = bayer(H, self.w)
        idx = k[:, None] + ((tr[:, None] > th) & (k[:, None] < n - 1))
        pal = interp_stops(stops, (np.arange(n, dtype=np.float32) + 0.5) / n)
        self.img[iy0:iy1] = (pal[idx] + 0.5).astype(np.uint8)

    def snapshot_sky(self) -> None:
        """Remember the current image as 'open sky' for the sky mask."""
        self.sky_ref = self.img.copy()

    def rect(
        self, x0: float, y0: float, x1: float, y1: float, col: RGB, fg: bool = False, alpha: float = 1.0
    ) -> None:
        ix0, iy0 = max(0, self.X(x0)), max(0, self.Y(y0))
        ix1, iy1 = min(self.w, self.X(x1)), min(self.h, self.Y(y1))
        self.rect_px(ix0, iy0, ix1, iy1, col, fg, alpha)

    def rect_px(
        self, x0: int, y0: int, x1: int, y1: int, col: RGB, fg: bool = False, alpha: float = 1.0
    ) -> None:
        x0, y0 = max(0, int(x0)), max(0, int(y0))
        x1, y1 = min(self.w, int(x1)), min(self.h, int(y1))
        if x1 <= x0 or y1 <= y0:
            return
        img = self.target(fg)
        if alpha >= 1.0:
            img[y0:y1, x0:x1] = col
        else:
            p = img[y0:y1, x0:x1].astype(np.float32)
            img[y0:y1, x0:x1] = (p + (np.array(col, np.float32) - p) * alpha + 0.5).astype(np.uint8)
        if fg:
            self.fg_mask[y0:y1, x0:x1] = True

    def paint(self, mask: np.ndarray, col: Any, fg: bool = False, alpha: float = 1.0) -> None:
        img = self.target(fg)
        if alpha >= 1.0:
            img[mask] = col
        else:
            p = img[mask].astype(np.float32)
            img[mask] = (p + (np.asarray(col, np.float32) - p) * alpha + 0.5).astype(np.uint8)
        if fg:
            self.fg_mask |= mask

    def disc_px(self, cx: float, cy: float, r: float, col: RGB, fg: bool = False) -> None:
        """Crisp pixel disc in canvas pixels."""
        img = self.target(fg)
        if r < 0.75:
            ix, iy = int(round(cx)), int(round(cy))
            if 0 <= ix < self.w and 0 <= iy < self.h:
                img[iy, ix] = col
                if fg:
                    self.fg_mask[iy, ix] = True
            return
        rr = int(math.ceil(r)) + 1
        x0, x1 = max(0, int(cx) - rr), min(self.w, int(cx) + rr + 1)
        y0, y1 = max(0, int(cy) - rr), min(self.h, int(cy) + rr + 1)
        if x1 <= x0 or y1 <= y0:
            return
        yy, xx = np.ogrid[y0:y1, x0:x1]
        m = (xx - cx) ** 2 + (yy - cy) ** 2 <= r * r + r * 0.6
        img[y0:y1, x0:x1][m] = col
        if fg:
            self.fg_mask[y0:y1, x0:x1] |= m

    def disc(self, cx: float, cy: float, r: float, col: RGB, fg: bool = False) -> None:
        self.disc_px(self.x(cx), self.y(cy), self.r(r), col, fg)

    def ellipse(
        self, cx: float, cy: float, rx: float, ry: float, col: RGB, fg: bool = False, alpha: float = 1.0
    ) -> None:
        pcx, pcy = self.x(cx), self.y(cy)
        prx, pry = max(0.5, self.r(rx)), max(0.5, self.r(ry))
        x0, x1 = max(0, int(pcx - prx) - 1), min(self.w, int(pcx + prx) + 2)
        y0, y1 = max(0, int(pcy - pry) - 1), min(self.h, int(pcy + pry) + 2)
        if x1 <= x0 or y1 <= y0:
            return
        yy, xx = np.ogrid[y0:y1, x0:x1]
        m = ((xx - pcx) / prx) ** 2 + ((yy - pcy) / pry) ** 2 <= 1.0
        img = self.target(fg)
        sub = img[y0:y1, x0:x1]
        if alpha >= 1.0:
            sub[m] = col
        else:
            p = sub[m].astype(np.float32)
            sub[m] = (p + (np.array(col, np.float32) - p) * alpha + 0.5).astype(np.uint8)
        if fg:
            self.fg_mask[y0:y1, x0:x1] |= m

    def puff(
        self,
        cx: float,
        cy: float,
        r: float,
        tones: Sequence[RGB],
        light: Tuple[float, float] = (-0.6, -0.8),
        fg: bool = False,
    ) -> None:
        """Clumpy 3-tone foliage/cloud blob (ref coords) lit from ``light`` vector."""
        dark, mid, lite = tones[0], tones[1], tones[2]
        lx, ly = light
        self.disc(cx, cy, r, dark, fg)
        if self.r(r) >= 1.5:
            self.disc(cx + lx * r * 0.22, cy + ly * r * 0.22, r * 0.76, mid, fg)
        if self.r(r) >= 2.5:
            self.disc(cx + lx * r * 0.46, cy + ly * r * 0.46, r * 0.4, lite, fg)

    def foliage(
        self,
        cx: float,
        cy: float,
        rx: float,
        ry: float,
        n: int,
        seed: int,
        size: float,
        tones: Sequence[RGB],
        light: Tuple[float, float] = (-0.6, -0.8),
        fringe: int = 0,
        fg: bool = False,
    ) -> None:
        """A unified clumpy mass: all-dark pass, then mid, then lit clusters.

        Shading by layered passes (rather than per-blob) keeps one readable
        silhouette with internal clump texture instead of a pile of bubbles.
        """
        rng = np.random.default_rng(seed)
        a = rng.uniform(0, 2 * math.pi, n)
        d = np.sqrt(rng.uniform(0, 1, n))
        xs = cx + np.cos(a) * rx * d
        ys = cy + np.sin(a) * ry * d
        rs = size * rng.uniform(0.65, 1.15, n)
        lx, ly = light
        # How much each clump faces the light (relative to the mass centre).
        facing = ((xs - cx) / max(1.0, rx)) * lx + ((ys - cy) / max(1.0, ry)) * ly
        order = np.argsort(ys)
        dark, mid, lite = tones[0], tones[1], tones[2]
        for i in order:
            self.disc(xs[i], ys[i], rs[i], dark, fg)
        for i in order:
            if facing[i] > -0.55:
                self.disc(xs[i] + lx * rs[i] * 0.3, ys[i] + ly * rs[i] * 0.3, rs[i] * 0.68, mid, fg)
        for i in order:
            if facing[i] > 0.05:
                self.disc(xs[i] + lx * rs[i] * 0.5, ys[i] + ly * rs[i] * 0.5, rs[i] * 0.3, lite, fg)
        if fringe and self.detailed:
            fa = rng.uniform(0, 2 * math.pi, fringe)
            fd = rng.uniform(0.85, 1.12, fringe)
            fx = self.x(cx + np.cos(fa) * (rx + size * 0.7) * fd)
            fy = self.y(cy + np.sin(fa) * (ry + size * 0.7) * fd)
            img = self.target(fg)
            put_points(img, fy, fx, np.array(mid, np.uint8))
            if fg:
                m = (fy >= 0) & (fy < self.h) & (fx >= 0) & (fx < self.w)
                self.fg_mask[fy[m].astype(int), fx[m].astype(int)] = True

    def stroke(
        self, pts: Sequence[Tuple[float, float]], width: Any, col: RGB, fg: bool = False
    ) -> None:
        """Thick polyline in ref coords. ``width`` scalar or per-vertex list."""
        widths = list(width) if isinstance(width, (list, tuple)) else [width] * len(pts)
        img = self.target(fg)
        for i in range(len(pts) - 1):
            ax, ay = self.x(pts[i][0]), self.y(pts[i][1])
            bx, by = self.x(pts[i + 1][0]), self.y(pts[i + 1][1])
            ra = max(0.4, self.r(widths[i] * 0.5))
            rb = max(0.4, self.r(widths[i + 1] * 0.5))
            rm = max(ra, rb) + 1.0
            x0, x1 = max(0, int(min(ax, bx) - rm)), min(self.w, int(max(ax, bx) + rm) + 2)
            y0, y1 = max(0, int(min(ay, by) - rm)), min(self.h, int(max(ay, by) + rm) + 2)
            if x1 <= x0 or y1 <= y0:
                continue
            yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
            dx, dy = bx - ax, by - ay
            L2 = dx * dx + dy * dy
            if L2 < 1e-6:
                f = np.zeros_like(xx)
            else:
                f = np.clip(((xx - ax) * dx + (yy - ay) * dy) / L2, 0.0, 1.0)
            px, py = ax + f * dx, ay + f * dy
            rr = ra + (rb - ra) * f
            m = (xx - px) ** 2 + (yy - py) ** 2 <= rr * rr + rr * 0.6
            img[y0:y1, x0:x1][m] = col
            if fg:
                self.fg_mask[y0:y1, x0:x1] |= m

    def line_px(self, x0: float, y0: float, x1: float, y1: float, col: RGB, fg: bool = False) -> None:
        """1px line in canvas pixels."""
        n = int(max(abs(x1 - x0), abs(y1 - y0))) + 1
        xs = np.round(np.linspace(x0, x1, n)).astype(np.int64)
        ys = np.round(np.linspace(y0, y1, n)).astype(np.int64)
        m = (xs >= 0) & (xs < self.w) & (ys >= 0) & (ys < self.h)
        self.target(fg)[ys[m], xs[m]] = col
        if fg:
            self.fg_mask[ys[m], xs[m]] = True

    def catenary(self, x0: float, y0: float, x1: float, y1: float, sag: float) -> Tuple[np.ndarray, np.ndarray]:
        """Pixel path (xs, ys) of a sagging wire between two ref points."""
        px0, px1 = self.x(x0), self.x(x1)
        n = int(abs(px1 - px0)) + 1
        f = np.linspace(0.0, 1.0, max(2, n))
        xs = px0 + (px1 - px0) * f
        ys = self.y(y0) + (self.y(y1) - self.y(y0)) * f + self.y(sag) * 4.0 * f * (1.0 - f)
        return xs, ys

    def wire(self, x0: float, y0: float, x1: float, y1: float, sag: float, col: RGB, fg: bool = False) -> None:
        xs, ys = self.catenary(x0, y0, x1, y1, sag)
        xi = np.round(xs).astype(np.int64)
        yi = np.round(ys).astype(np.int64)
        # Fill vertical gaps so steep sections stay connected.
        img = self.target(fg)
        for i in range(len(xi)):
            ya = yi[i]
            yb = yi[i + 1] if i + 1 < len(xi) else ya
            lo, hi = min(ya, yb), max(ya, yb)
            for yy in range(lo, max(lo, hi - 1) + 1):
                if 0 <= xi[i] < self.w and 0 <= yy < self.h:
                    img[yy, xi[i]] = col
                    if fg:
                        self.fg_mask[yy, xi[i]] = True

    def ridge(
        self,
        base: float,
        amp: float,
        feature: float,
        seed: int,
        octaves: int = 3,
        shape: Optional[Callable[[np.ndarray], np.ndarray]] = None,
    ) -> np.ndarray:
        """Per-column top y (canvas px, int) of a noisy ridge line in ref units."""
        n = np.zeros(self.w, dtype=np.float32)
        a, f, tot = 1.0, self.x(feature), 0.0
        for o in range(octaves):
            n += a * smooth_noise(self.w, f, seed + o * 31)
            tot += a
            a *= 0.45
            f *= 0.45
        n /= tot
        top = self.y(base) - self.y(amp) * (0.5 + 0.5 * n)
        if shape is not None:
            xr = np.arange(self.w, dtype=np.float32) / self.kx
            top = top - self.y(1.0) * shape(xr)
        return np.round(top).astype(np.int64)

    def silhouette(self, tops: np.ndarray, bottom: float, col: RGB, fg: bool = False) -> np.ndarray:
        yy = np.arange(self.h)[:, None]
        m = (yy >= tops[None, :]) & (yy < self.Y(bottom))
        self.paint(m, col, fg)
        return m

    def rim(self, mask: np.ndarray, col: RGB, light_dir: int, thick: int = 1, top: bool = True) -> None:
        """Highlight mask pixels whose up/side neighbour (toward light) is outside."""
        edge = np.zeros_like(mask)
        for k in range(1, thick + 1):
            if top:
                up = np.zeros_like(mask)
                up[k:] = mask[:-k]
                edge |= mask & ~up
            if light_dir:
                side = np.zeros_like(mask)
                if light_dir < 0:
                    side[:, k:] = mask[:, :-k]
                else:
                    side[:, :-k] = mask[:, k:]
                edge |= mask & ~side
        self.img[edge] = col

    def speckle(
        self,
        y0: float,
        y1: float,
        count: int,
        cols: Sequence[RGB],
        seed: int,
        x0: float = 0.0,
        x1: float = REF_W,
        size: Tuple[int, int] = (1, 1),
        avoid: Optional[Tuple[float, float]] = None,
    ) -> None:
        """Sparse deterministic pixel details (pebbles, grass, petals)."""
        rng = np.random.default_rng(seed)
        n = max(1, int(count * self.kx * self.ky)) if count else 0
        if n == 0:
            return
        xs = rng.uniform(self.x(x0), self.x(x1), n)
        ys = rng.uniform(self.y(y0), self.y(y1), n)
        ci = rng.integers(0, len(cols), n)
        if avoid is not None:
            a0, a1 = self.x(avoid[0]), self.x(avoid[1])
            keep = (xs < a0) | (xs > a1) | (rng.random(n) < 0.35)
            xs, ys, ci = xs[keep], ys[keep], ci[keep]
        pal = np.array(cols, dtype=np.uint8)
        sw, sh = size
        for dy in range(sh):
            for dx in range(sw):
                put_points(self.img, ys.astype(np.int64) + dy, xs.astype(np.int64) + dx, pal[ci])

    def glow(self, cx: float, cy: float, r: float, col: RGB, strength: float, steps: int = 4) -> None:
        blend_glow(self.img, self.x(cx), self.y(cy), max(1, int(round(self.r(r)))), col, strength, steps)

    # -- finish ------------------------------------------------------------- #
    def finish(self) -> Static:
        if self.sky_ref is None:
            sky_mask = np.zeros((self.h, self.w), dtype=bool)
        else:
            sky_mask = np.all(self.img == self.sky_ref, axis=-1)
        st = Static(h=self.h, w=self.w, s=self.s, base=self.img, sky_mask=sky_mask)
        if self.fg_mask.any():
            st.fg_idx = np.flatnonzero(self.fg_mask)
            st.fg_val = self.fg.reshape(-1, 3)[st.fg_idx].copy()
        return st


# --------------------------------------------------------------------------- #
# Scene registry types + cache
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class SceneMeta:
    """Metadata and renderer callback for a full-bleed animated pixel backdrop.

    Lighting (read by the character engine for rim light / sprite tint):
      key_light: colour of the dominant light source.
      light_dir: -1 when the key light comes from the left, +1 from the right.
      ambient:   multiplicative tint; (255, 255, 255) is neutral.
    """

    id: str
    name: str
    description: str
    ground_ratio: float
    render_fn: Callable[[int, int, float], np.ndarray]
    key_light: RGB = (255, 255, 255)
    light_dir: int = -1
    ambient: RGB = (255, 255, 255)


@dataclass(frozen=True)
class SceneDef:
    id: str
    name: str
    description: str
    ground_ratio: float
    key_light: RGB
    light_dir: int
    ambient: RGB
    build: Callable[[int, int], Static]
    animate_bg: Callable[[np.ndarray, Static, float], None]
    animate_fg: Optional[Callable[[np.ndarray, Static, float], None]] = None


CACHE_SIZE = 48
_CACHE: "OrderedDict[Tuple[str, int, int], Static]" = OrderedDict()


def get_static(scene: SceneDef, h: int, w: int) -> Static:
    key = (scene.id, int(h), int(w))
    st = _CACHE.get(key)
    if st is not None:
        _CACHE.move_to_end(key)
        return st
    st = scene.build(int(h), int(w))
    _CACHE[key] = st
    while len(_CACHE) > CACHE_SIZE:
        _CACHE.popitem(last=False)
    return st


def clear_cache() -> None:
    _CACHE.clear()


def cache_len() -> int:
    return len(_CACHE)


def composite_fg(canvas: np.ndarray, st: Static) -> None:
    if st.fg_idx is not None and st.fg_val is not None:
        canvas.reshape(-1, 3)[st.fg_idx] = st.fg_val


def scaled_count(base: int, st: Static, lo: int = 1) -> int:
    """Scale a particle count authored for 320x180 to the canvas area."""
    return max(lo, int(round(base * (st.w * st.h) / (REF_W * REF_H))))

