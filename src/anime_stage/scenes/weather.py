"""Reusable, stateless (pure function of ``t``) animated scene elements.

Every system precomputes its particle tables once at build time (they live in
the cached :class:`~anime_stage.scenes.base.Static`) and draws with vectorised
numpy scatter/blend calls each frame.
"""

from __future__ import annotations

import math
from typing import List, Optional, Sequence, Tuple

import numpy as np

from anime_stage.scenes.base import (
    RGB,
    Painter,
    add_points,
    bayer,
    blend_glow,
    blend_points,
    hash01,
    put_points,
    shade,
)

TAU = 2.0 * math.pi


class Petals:
    """Fluttering 1-2px petals / leaves drifting diagonally with sway."""

    def __init__(
        self,
        h: int,
        w: int,
        s: float,
        count: int,
        seed: int,
        colors: Sequence[RGB],
        wind: float = 1.0,
        fall: float = 1.0,
    ) -> None:
        rng = np.random.default_rng(seed)
        self.h, self.w = h, w
        self.x0 = rng.uniform(0, w, count)
        self.y0 = rng.uniform(0, h + 4, count)
        self.vx = rng.uniform(5.0, 13.0, count) * s * wind
        self.vy = rng.uniform(7.0, 14.0, count) * s * fall
        self.amp = rng.uniform(2.0, 5.0, count) * s
        self.freq = rng.uniform(1.0, 2.2, count)
        self.ph = rng.uniform(0.0, TAU, count)
        self.ci = rng.integers(0, len(colors), count)
        self.big = rng.random(count) < (0.6 if s >= 0.5 else 0.0)
        self.pal = np.array(colors, dtype=np.uint8)
        self.dark = np.array([shade(c, 0.78) for c in colors], dtype=np.uint8)

    def draw(self, canvas: np.ndarray, t: float) -> None:
        x = (self.x0 + self.vx * t + self.amp * np.sin(self.freq * t + self.ph)) % self.w
        y = (self.y0 + self.vy * t) % (self.h + 4) - 2
        xi, yi = x.astype(np.int64), y.astype(np.int64)
        put_points(canvas, yi, xi, self.pal[self.ci])
        flip = np.sin(self.freq * 2.3 * t + self.ph * 1.7)
        b = self.big & (flip > -0.4)
        if b.any():
            dx = np.where(flip[b] > 0.35, 1, 0)
            dy = 1 - dx
            put_points(canvas, yi[b] + dy, xi[b] + dx, self.dark[self.ci[b]])


class Snow:
    """Gently swaying snowflakes in two depth layers."""

    def __init__(self, h: int, w: int, s: float, count: int, seed: int, color: RGB = (236, 242, 255)) -> None:
        rng = np.random.default_rng(seed)
        self.h, self.w = h, w
        self.x0 = rng.uniform(0, w, count)
        self.y0 = rng.uniform(0, h + 2, count)
        near = rng.random(count) < 0.3
        self.near = near & (s >= 0.5)
        self.vy = np.where(near, rng.uniform(14, 20, count), rng.uniform(5, 10, count)) * s
        self.amp = rng.uniform(1.0, 3.5, count) * s
        self.freq = rng.uniform(0.6, 1.4, count)
        self.ph = rng.uniform(0, TAU, count)
        self.col = np.array(color, dtype=np.float32)

    def draw(self, canvas: np.ndarray, t: float) -> None:
        x = (self.x0 + self.amp * np.sin(self.freq * t + self.ph)) % self.w
        y = (self.y0 + self.vy * t) % (self.h + 2) - 1
        xi, yi = x.astype(np.int64), y.astype(np.int64)
        a = np.where(self.near, 0.95, 0.6)
        blend_points(canvas, yi, xi, self.col, a)
        n = self.near
        if n.any():
            for dy, dx in ((0, 1), (1, 0), (1, 1)):
                blend_points(canvas, yi[n] + dy, xi[n] + dx, self.col, 0.75)


class Rain:
    """Slanted translucent rain streaks."""

    def __init__(
        self,
        h: int,
        w: int,
        s: float,
        count: int,
        seed: int,
        color: RGB = (150, 170, 225),
        alpha: float = 0.5,
        slant: float = -0.22,
        speed: Tuple[float, float] = (210.0, 270.0),
        length: float = 8.0,
    ) -> None:
        rng = np.random.default_rng(seed)
        self.h, self.w = h, w
        self.L = max(2, int(round(length * s)))
        self.x0 = rng.uniform(0, w, count)
        self.y0 = rng.uniform(0, h + self.L, count)
        self.v = rng.uniform(speed[0], speed[1], count) * s
        self.slant = slant
        self.col = np.array(color, dtype=np.float32)
        k = np.arange(self.L, dtype=np.float32)
        self.k = k
        self.a = (alpha * (1.0 - k / (self.L + 1))).astype(np.float32)
        near = rng.random(count) < 0.25
        self.amul = np.where(near, 1.0, 0.6).astype(np.float32)

    def draw(self, canvas: np.ndarray, t: float) -> None:
        travel = self.v * t
        y = (self.y0 + travel) % (self.h + self.L)
        x = (self.x0 + self.slant * travel) % self.w
        ys = (y[:, None] - self.k[None, :]).astype(np.int64)
        xs = np.round(x[:, None] - self.slant * self.k[None, :]).astype(np.int64) % self.w
        a = self.amul[:, None] * self.a[None, :]
        blend_points(canvas, ys.ravel(), xs.ravel(), self.col, a.ravel())


class Ripples:
    """Expanding elliptical puddle ripples that re-seed each cycle."""

    def __init__(
        self,
        s: float,
        count: int,
        seed: int,
        region: Tuple[float, float, float, float],
        color: RGB = (150, 170, 220),
        alpha: float = 0.55,
        rmax: float = 6.0,
    ) -> None:
        rng = np.random.default_rng(seed)
        self.x0, self.x1, self.y0, self.y1 = region
        self.period = rng.uniform(0.8, 1.5, count)
        self.off = rng.uniform(0, 10, count)
        self.idx = np.arange(count, dtype=np.float64)
        self.rmax = max(1.5, rmax * s)
        n_ang = 16 if s >= 0.5 else 8
        ang = np.linspace(0, TAU, n_ang, endpoint=False)
        self.cos, self.sin = np.cos(ang), np.sin(ang)
        self.col = np.array(color, dtype=np.float32)
        self.alpha = alpha

    def draw(self, canvas: np.ndarray, t: float, mask: Optional[np.ndarray] = None) -> None:
        ph = (t + self.off) / self.period
        n = np.floor(ph)
        age = ph - n
        sx = self.x0 + hash01(n, self.idx) * (self.x1 - self.x0)
        depth = hash01(n, self.idx + 0.37)
        sy = self.y0 + depth * (self.y1 - self.y0)
        r = 0.6 + age * self.rmax * (0.45 + 0.55 * depth)
        xs = np.round(sx[:, None] + r[:, None] * self.cos[None, :])
        ys = np.round(sy[:, None] + r[:, None] * self.sin[None, :] * 0.33)
        a = np.repeat((1.0 - age) * self.alpha, self.cos.size)
        blend_points(canvas, ys.ravel(), xs.ravel(), self.col, a, mask)


class Fireflies:
    """Wandering, pulsing additive light motes."""

    def __init__(
        self,
        s: float,
        count: int,
        seed: int,
        region: Tuple[float, float, float, float],
        color: RGB = (210, 255, 130),
        drift: float = 10.0,
        speed: float = 1.0,
    ) -> None:
        rng = np.random.default_rng(seed)
        x0, x1, y0, y1 = region
        self.cx = rng.uniform(x0, x1, count)
        self.cy = rng.uniform(y0, y1, count)
        d = drift * s
        self.ax, self.bx = rng.uniform(0.4, 1.0, count) * d, rng.uniform(0.2, 0.6, count) * d
        self.ay, self.by = rng.uniform(0.3, 0.8, count) * d * 0.7, rng.uniform(0.1, 0.4, count) * d * 0.7
        self.f = rng.uniform(0.25, 0.7, (4, count)) * speed
        self.p = rng.uniform(0, TAU, (5, count))
        self.fp = rng.uniform(0.8, 2.0, count) * speed
        self.col = np.array(color, dtype=np.float32)
        self.halo = s >= 0.5

    def draw(self, canvas: np.ndarray, t: float) -> None:
        f, p = self.f, self.p
        x = self.cx + self.ax * np.sin(f[0] * t + p[0]) + self.bx * np.sin(f[1] * t * 2.1 + p[1])
        y = self.cy + self.ay * np.sin(f[2] * t + p[2]) + self.by * np.sin(f[3] * t * 1.7 + p[3])
        pulse = np.clip(0.5 + 0.7 * np.sin(self.fp * t + p[4]), 0.08, 1.0)
        xi, yi = np.round(x).astype(np.int64), np.round(y).astype(np.int64)
        add_points(canvas, yi, xi, pulse[:, None] * self.col[None, :])
        if self.halo:
            on = pulse > 0.45
            if on.any():
                hc = (pulse[on, None] * 0.38) * self.col[None, :]
                for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
                    add_points(canvas, yi[on] + dy, xi[on] + dx, hc)


class LanternGlow:
    """Flickering stepped radial glows around fixed light sources (px coords)."""

    def __init__(
        self,
        lights: Sequence[Tuple[float, float, float, RGB]],
        seed: int,
        flicker: float = 0.22,
        strength: float = 0.5,
        steps: int = 4,
    ) -> None:
        rng = np.random.default_rng(seed)
        self.lights = [(x, y, max(1, int(round(r))), c) for x, y, r, c in lights]
        self.ph = rng.uniform(0, TAU, (len(self.lights), 2))
        self.flicker = flicker
        self.strength = strength
        self.steps = steps

    def draw(self, canvas: np.ndarray, t: float) -> None:
        for i, (x, y, r, col) in enumerate(self.lights):
            a, b = self.ph[i]
            n = 0.5 + 0.5 * math.sin(t * 6.1 + a) * math.sin(t * 2.3 + b)
            blend_glow(canvas, x, y, r, col, self.strength * (1.0 - self.flicker * n), self.steps)


class Clouds:
    """A horizontally tiling band of flat-bottomed 3-tone pixel clouds."""

    def __init__(
        self,
        h: int,
        w: int,
        seed: int,
        base_y: float,
        count: int,
        tones: Sequence[RGB],
        light: Tuple[float, float] = (-0.5, -0.85),
        size: float = 9.0,
        speed: float = 3.0,
        alpha: float = 1.0,
        flat: bool = True,
    ) -> None:
        p = Painter(h, w)
        rng = np.random.default_rng(seed)
        blobs = []
        for i in range(count):
            cx = rng.uniform(0, 320)
            span = rng.uniform(3.0, 6.5) * size
            n = max(2, int(span / (size * 0.5)))
            for j in range(n):
                f = j / max(1, n - 1)
                px = cx - span / 2 + span * f
                r = size * (0.45 + 0.65 * math.sin(math.pi * f)) * rng.uniform(0.8, 1.1)
                for wrap in (-320.0, 0.0, 320.0):
                    blobs.append((px + wrap, base_y - r * 0.35, r))
        lx, ly = light
        dark, mid, lite = tones[0], tones[1], tones[2]
        for bx, by, r in blobs:
            p.disc(bx, by, r, dark)
        for bx, by, r in blobs:
            p.disc(bx + lx * r * 0.25, by + ly * r * 0.25, r * 0.72, mid)
        for bx, by, r in blobs:
            if p.r(r) >= 2.5:
                p.disc(bx + lx * r * 0.5, by + ly * r * 0.5, r * 0.32, lite)
        mask = p.img.any(axis=-1)
        if flat:
            mask[p.Y(base_y) + 1 :] = False
        rows = np.flatnonzero(mask.any(axis=1))
        self.speed = speed * p.kx
        if rows.size == 0:
            self.y0 = self.y1 = 0
            self.rgb = np.zeros((0, w, 3), np.uint8)
            self.mask = np.zeros((0, w), bool)
        else:
            self.y0, self.y1 = int(rows[0]), int(rows[-1]) + 1
            self.rgb = p.img[self.y0 : self.y1].copy()
            self.mask = mask[self.y0 : self.y1].copy()
        self.alpha = alpha

    def draw(self, canvas: np.ndarray, t: float, sky_mask: np.ndarray) -> None:
        if self.y1 <= self.y0:
            return
        off = int(t * self.speed) % max(1, canvas.shape[1])
        rgb = np.roll(self.rgb, off, axis=1)
        m = np.roll(self.mask, off, axis=1) & sky_mask[self.y0 : self.y1]
        region = canvas[self.y0 : self.y1]
        if self.alpha >= 1.0:
            region[m] = rgb[m]
        else:
            cur = region[m].astype(np.float32)
            region[m] = (cur + (rgb[m].astype(np.float32) - cur) * self.alpha + 0.5).astype(np.uint8)


class Mist:
    """Drifting, ordered-dithered translucent fog band (tiles horizontally)."""

    def __init__(
        self,
        h: int,
        w: int,
        seed: int,
        y0: int,
        y1: int,
        color: RGB,
        alpha: float = 0.35,
        speed: float = 4.0,
        kx: float = 1.0,
        mask: Optional[np.ndarray] = None,
    ) -> None:
        y0, y1 = max(0, y0), min(h, y1)
        self.mask = None if mask is None else mask[y0:y1, :, None].astype(np.float32)
        self.y0, self.y1 = y0, y1
        bh = max(0, y1 - y0)
        rng = np.random.default_rng(seed)
        xs = np.arange(w, dtype=np.float32) / max(1, w)
        n = np.zeros(w, np.float32)
        for k, amp in ((1, 0.5), (2, 0.3), (3, 0.25), (5, 0.15)):
            n += amp * np.sin(TAU * (k * xs) + rng.uniform(0, TAU))
        n = (n - n.min()) / max(1e-5, n.max() - n.min())
        if bh:
            v = np.linspace(0.0, 1.0, bh, dtype=np.float32)
            prof = np.clip(np.sin(np.pi * v), 0.0, 1.0) ** 0.8
            field = prof[:, None] * (0.35 + 0.65 * n[None, :])
            lvl = field * 2.0
            q = np.floor(lvl) + (lvl - np.floor(lvl) > bayer(bh, w))
            self.a = (np.clip(q, 0, 2) / 2.0 * alpha).astype(np.float32)
        else:
            self.a = np.zeros((0, w), np.float32)
        self.col = np.array(color, dtype=np.float32)
        self.speed = speed * kx

    def draw(self, canvas: np.ndarray, t: float) -> None:
        if self.y1 <= self.y0:
            return
        off = int(t * self.speed) % max(1, canvas.shape[1])
        a = np.roll(self.a, off, axis=1)[..., None]
        if self.mask is not None:
            a = a * self.mask
        region = canvas[self.y0 : self.y1].astype(np.float32)
        canvas[self.y0 : self.y1] = (region + (self.col - region) * a + 0.5).astype(np.uint8)


class Steam:
    """Soft rising steam / smoke puffs from fixed sources (px coords)."""

    def __init__(
        self,
        sources: Sequence[Tuple[float, float]],
        s: float,
        seed: int,
        per_source: int = 5,
        height: float = 26.0,
        color: RGB = (230, 225, 220),
        alpha: float = 0.35,
        rate: float = 0.45,
    ) -> None:
        rng = np.random.default_rng(seed)
        self.items: List[Tuple[float, float, float, float]] = []
        for sx, sy in sources:
            for k in range(per_source):
                self.items.append((sx, sy, k / per_source + rng.uniform(-0.05, 0.05), rng.uniform(0, TAU)))
        self.height = height * s
        self.r0 = max(1.0, 2.5 * s)
        self.amp = 3.0 * s
        self.col = color
        self.alpha = alpha
        self.rate = rate

    def draw(self, canvas: np.ndarray, t: float) -> None:
        for sx, sy, off, ph in self.items:
            age = (t * self.rate + off) % 1.0
            y = sy - age * self.height
            x = sx + math.sin(age * 5.0 + ph + t * 0.7) * self.amp * age
            r = int(round(self.r0 * (0.6 + age * 1.4)))
            a = self.alpha * (1.0 - age) * min(1.0, age * 5.0)
            blend_glow(canvas, x, y, max(1, r), self.col, a, steps=2)


class Stars:
    """Twinkling 1px stars with occasional 4-point sparkles (only on open sky)."""

    def __init__(
        self,
        h: int,
        w: int,
        s: float,
        count: int,
        seed: int,
        y1: int,
        sky_mask: np.ndarray,
        tint: RGB = (220, 228, 255),
    ) -> None:
        rng = np.random.default_rng(seed)
        y1 = max(1, min(h, y1))
        xs = rng.integers(0, max(1, w), count)
        # Bias toward the top of the sky band.
        ys = (rng.random(count) ** 1.4 * y1).astype(np.int64)
        keep = sky_mask[np.clip(ys, 0, h - 1), np.clip(xs, 0, w - 1)]
        self.x, self.y = xs[keep], ys[keep]
        k = self.x.size
        self.base = rng.uniform(0.35, 1.0, k).astype(np.float32)
        self.sp = rng.uniform(1.0, 3.2, k)
        self.ph = rng.uniform(0, TAU, k)
        self.big = (rng.random(k) < 0.12) & (s >= 0.55)
        self.tint = np.array(tint, dtype=np.float32)

    def draw(self, canvas: np.ndarray, t: float) -> None:
        if self.x.size == 0:
            return
        tw = 0.5 + 0.5 * np.sin(self.sp * t + self.ph)
        b = self.base * (0.45 + 0.55 * tw)
        blend_points(canvas, self.y, self.x, self.tint, b)
        sp = self.big & (tw > 0.7)
        if sp.any():
            a = (b[sp] * 0.55).astype(np.float32)
            for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
                blend_points(canvas, self.y[sp] + dy, self.x[sp] + dx, self.tint, a)
            blend_points(canvas, self.y[sp], self.x[sp], (255, 255, 245), 1.0)


class Fireworks:
    """Periodic radial bursts restricted to open sky."""

    def __init__(
        self,
        s: float,
        seed: int,
        region: Tuple[float, float, float, float],
        launch_y: float,
        palette: Sequence[RGB],
        shells: int = 2,
        period: float = 3.2,
        sparks: int = 22,
        radius: float = 20.0,
    ) -> None:
        self.x0, self.x1, self.y0, self.y1 = region
        self.launch_y = launch_y
        self.palette = [np.array(c, dtype=np.float32) for c in palette]
        self.shells = shells
        self.period = period
        self.seed = seed
        n = sparks if s >= 0.5 else max(8, sparks // 2)
        ang = np.linspace(0, TAU, n, endpoint=False)
        self.cos, self.sin = np.cos(ang), np.sin(ang)
        self.R = max(3.0, radius * s)
        self.g = 9.0 * s

    def draw(self, canvas: np.ndarray, t: float, sky_mask: np.ndarray) -> None:
        for j in range(self.shells):
            ph = (t + j * self.period / self.shells + self.seed * 0.13) / self.period
            n = math.floor(ph)
            age = ph - n
            hx = float(hash01(np.array(n), np.array(j + self.seed)))
            hy = float(hash01(np.array(n + 0.5), np.array(j * 3.1 + self.seed)))
            hc = float(hash01(np.array(n + 0.25), np.array(j * 7.7)))
            cx = self.x0 + hx * (self.x1 - self.x0)
            cy = self.y0 + hy * (self.y1 - self.y0)
            col = self.palette[int(hc * len(self.palette)) % len(self.palette)]
            if age < 0.16:
                f = age / 0.16
                y = self.launch_y + (cy - self.launch_y) * (1 - (1 - f) ** 2)
                ys = np.array([y, y + 1, y + 2])
                xs = np.full(3, cx)
                blend_points(canvas, ys, xs, (255, 230, 190), np.array([1.0, 0.6, 0.3]), sky_mask)
                continue
            a = (age - 0.16) / 0.84
            if a > 0.85:
                continue
            r = self.R * (1.0 - (1.0 - a) ** 2.2)
            drop = self.g * a * a
            fade = (1.0 - a / 0.85) ** 0.8
            for ring, rk in ((1.0, 1.0), (0.62, 0.7)):
                xs = np.round(cx + r * ring * self.cos)
                ys = np.round(cy + r * ring * self.sin + drop)
                c = col if ring == 1.0 else np.minimum(255, col * 0.6 + 110)
                blend_points(canvas, ys, xs, c, fade * rk, sky_mask)
            if a < 0.12:
                blend_glow(canvas, cx, cy, max(1, int(self.R * 0.35)), (255, 245, 220), 0.6 * (1 - a / 0.12), 2)
