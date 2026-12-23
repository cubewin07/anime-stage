"""World-space particle and anime VFX engine."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from functools import lru_cache
from typing import List, Tuple

import numpy as np

RGB = Tuple[int, int, int]

BG_KINDS = {"magic_circle", "ring", "eq_bar", "spotlight"}


@dataclass
class Particle:
    """Single world-space particle in normalized [0..1] canvas coordinates."""

    x: float
    y: float
    vx: float
    vy: float
    gravity: float
    drag: float
    age: float
    life: float
    color: RGB
    kind: str = "dot"
    size: float = 1.0
    angle: float = 0.0


def _rect(canvas: np.ndarray, x: int, y: int, w: int, h: int, col: RGB, alpha: float) -> None:
    """Blend a w x h block of one colour whose top-left pixel is (x, y)."""
    ch, cw, _ = canvas.shape
    x0, y0, x1, y1 = max(0, x), max(0, y), min(cw, x + w), min(ch, y + h)
    if x1 <= x0 or y1 <= y0 or alpha <= 0.01:
        return
    a = min(1.0, alpha)
    patch = canvas[y0:y1, x0:x1]
    patch[:] = patch * (1.0 - a) + np.multiply(col, a)


def _stamp(canvas: np.ndarray, cx: int, cy: int, mask: np.ndarray, col: RGB, alpha: float) -> None:
    """Blend one colour through a mask centred on (cx, cy)."""
    ch, cw, _ = canvas.shape
    mh, mw = mask.shape
    x, y = cx - mw // 2, cy - mh // 2
    x0, y0, x1, y1 = max(0, x), max(0, y), min(cw, x + mw), min(ch, y + mh)
    if x1 <= x0 or y1 <= y0 or alpha <= 0.01:
        return
    a = min(1.0, alpha)
    m = mask[y0 - y : y1 - y, x0 - x : x1 - x]
    patch = canvas[y0:y1, x0:x1]
    patch[m] = patch[m] * (1.0 - a) + np.multiply(col, a)


@lru_cache(maxsize=128)
def _shape(kind: str, r: int) -> np.ndarray:
    """Small centred pixel shapes of radius r."""
    yy, xx = np.mgrid[-r : r + 1, -r : r + 1]
    d2 = xx * xx + yy * yy
    if kind == "disc":
        return d2 <= r * r
    if kind == "circle":
        return (d2 >= r * r - r) & (d2 <= r * r + 1)
    if kind == "diamond":
        return np.abs(xx) + np.abs(yy) <= r
    if kind == "sparkle":  # four thin points with hollow sides
        return np.sqrt(np.abs(xx)) + np.sqrt(np.abs(yy)) <= math.sqrt(r) + 1e-6
    # heart: two round lobes above a point
    lobe = max(1.0, r * 0.56)
    lobes = np.hypot(np.abs(xx) - r * 0.46, yy + r * 0.34) <= lobe
    return lobes | ((yy > -r * 0.34) & (np.abs(xx) <= (r - yy) * 0.74))


@lru_cache(maxsize=16)
def _letter_z(size: int, thick: int) -> np.ndarray:
    mask = np.zeros((size, size), dtype=bool)
    mask[:thick] = mask[-thick:] = True
    for row in range(size):
        x = size - 1 - row
        mask[row, max(0, x - thick + 1) : x + 1] = True
    return mask


def _draw_line_alpha(
    canvas: np.ndarray,
    x0: int,
    y0: int,
    x1: int,
    y1: int,
    col: RGB,
    alpha: float,
    thickness: int = 1,
) -> None:
    r = max(0, thickness // 2)
    left, top = min(x0, x1) - r, min(y0, y1) - r
    mask = np.zeros((abs(y1 - y0) + 2 * r + 1, abs(x1 - x0) + 2 * r + 1), dtype=bool)
    t = np.linspace(0.0, 1.0, max(abs(x1 - x0), abs(y1 - y0), 1) + 1)
    xs = np.rint(x0 + (x1 - x0) * t).astype(int) - left
    ys = np.rint(y0 + (y1 - y0) * t).astype(int) - top
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            mask[ys + dy, xs + dx] = True
    # A brush dragged along a line lays its paint down several times over.
    solid = 1.0 - (1.0 - min(1.0, max(0.0, alpha))) ** (2 * r + 1)
    _stamp(canvas, left + mask.shape[1] // 2, top + mask.shape[0] // 2, mask, col, solid)


class ParticleSystem:
    """Manages and renders world-space anime VFX particles."""

    def __init__(self, max_particles: int = 140, seed: int = 77) -> None:
        self.max_particles = max_particles
        self.particles: List[Particle] = []
        self._rng = random.Random(seed)

    def clear(self) -> None:
        self.particles.clear()

    def spawn(self, p: Particle) -> None:
        if len(self.particles) >= self.max_particles:
            self.particles.pop(0)
        self.particles.append(p)

    def step(self, dt: float) -> None:
        if dt <= 0.0:
            return
        alive: List[Particle] = []
        for p in self.particles:
            p.age += dt
            if p.age >= p.life:
                continue
            damp = max(0.0, 1.0 - p.drag * dt)
            p.vx *= damp
            p.vy = p.vy * damp + p.gravity * dt
            p.x += p.vx * dt
            p.y += p.vy * dt
            if -0.15 <= p.x <= 1.15 and -0.25 <= p.y <= 1.25:
                alive.append(p)
        self.particles = alive

    def emit_dust(self, x: float, y: float, count: int = 5) -> None:
        for _ in range(count):
            ang = self._rng.uniform(-math.pi, 0.0)
            spd = self._rng.uniform(0.04, 0.14)
            self.spawn(
                Particle(
                    x=x + self._rng.uniform(-0.02, 0.02),
                    y=y - 0.01,
                    vx=math.cos(ang) * spd,
                    vy=-abs(math.sin(ang)) * spd * 0.45,
                    gravity=0.12,
                    drag=3.2,
                    age=0.0,
                    life=self._rng.uniform(0.32, 0.55),
                    color=(215, 206, 232),
                    kind="dust",
                    size=self._rng.uniform(1.0, 1.8),
                )
            )

    def emit_foxfire(self, x: float, y: float, burst: bool = False) -> None:
        n = 10 if burst else 3
        for i in range(n):
            ang = self._rng.uniform(0.0, 2.0 * math.pi)
            spd = self._rng.uniform(0.06, 0.18 if burst else 0.10)
            is_petal = (i % 2 == 0)
            self.spawn(
                Particle(
                    x=x + math.cos(ang) * 0.03,
                    y=y - 0.08 + math.sin(ang) * 0.03,
                    vx=math.cos(ang) * spd,
                    vy=math.sin(ang) * spd * 0.6 - 0.06,
                    gravity=0.04 if is_petal else -0.04,
                    drag=1.2,
                    age=0.0,
                    life=self._rng.uniform(0.6, 1.2),
                    color=(255, 166, 214) if is_petal else (122, 240, 255),
                    kind="petal" if is_petal else "dot",
                    size=1.6 if burst else 1.2,
                    angle=ang,
                )
            )
        if burst:
            self.spawn(
                Particle(
                    x=x,
                    y=y - 0.08,
                    vx=0.0,
                    vy=0.0,
                    gravity=0.0,
                    drag=0.0,
                    age=0.0,
                    life=0.65,
                    color=(255, 178, 224),
                    kind="ring",
                    size=2.2,
                )
            )

    def emit_neon_beat(self, x: float, y: float, burst: bool = False) -> None:
        bar_count = 5 if burst else 3
        for i in range(bar_count):
            offset = (i - (bar_count - 1) / 2.0) * 0.022
            col = (0, 242, 255) if i % 2 == 0 else (255, 78, 194)
            self.spawn(
                Particle(
                    x=x + offset,
                    y=y - 0.02,
                    vx=0.0,
                    vy=0.0,
                    gravity=0.0,
                    drag=0.0,
                    age=0.0,
                    life=0.45,
                    color=col,
                    kind="eq_bar",
                    size=self._rng.uniform(0.8, 1.8),
                )
            )
        for _ in range(4 if burst else 1):
            self.spawn(
                Particle(
                    x=x + self._rng.uniform(-0.04, 0.04),
                    y=y - 0.14,
                    vx=self._rng.uniform(-0.04, 0.04),
                    vy=self._rng.uniform(-0.16, -0.09),
                    gravity=-0.02,
                    drag=0.6,
                    age=0.0,
                    life=self._rng.uniform(0.7, 1.1),
                    color=(110, 245, 255) if self._rng.random() < 0.5 else (255, 118, 214),
                    kind="note",
                    size=1.2,
                )
            )

    def emit_lightning_slash(self, x: float, y: float, facing: int, burst: bool = False) -> None:
        self.spawn(
            Particle(
                x=x + facing * 0.05,
                y=y - 0.10,
                vx=facing * 0.05,
                vy=-0.02,
                gravity=0.0,
                drag=2.0,
                age=0.0,
                life=0.28 if not burst else 0.42,
                color=(150, 244, 255),
                kind="slash",
                size=1.8 if burst else 1.2,
                angle=0.55 * facing,
            )
        )
        for _ in range(9 if burst else 4):
            ang = self._rng.uniform(-1.2, 1.2)
            spd = self._rng.uniform(0.10, 0.28 if burst else 0.18)
            self.spawn(
                Particle(
                    x=x + facing * 0.04,
                    y=y - 0.10,
                    vx=facing * math.cos(ang) * spd,
                    vy=math.sin(ang) * spd,
                    gravity=0.18,
                    drag=2.5,
                    age=0.0,
                    life=self._rng.uniform(0.28, 0.55),
                    color=(125, 238, 255) if self._rng.random() < 0.65 else (255, 238, 120),
                    kind="spark",
                    size=1.4,
                    angle=ang,
                )
            )

    def emit_star_spell(self, x: float, y: float, burst: bool = False) -> None:
        self.spawn(
            Particle(
                x=x,
                y=y - 0.02,
                vx=0.0,
                vy=0.0,
                gravity=0.0,
                drag=0.0,
                age=0.0,
                life=0.85 if burst else 0.55,
                color=(220, 172, 255),
                kind="magic_circle",
                size=2.0 if burst else 1.3,
            )
        )
        for i in range(8 if burst else 3):
            ang = self._rng.uniform(0.0, 2.0 * math.pi)
            spd = self._rng.uniform(0.05, 0.18 if burst else 0.10)
            self.spawn(
                Particle(
                    x=x + math.cos(ang) * 0.02,
                    y=y - 0.12 + math.sin(ang) * 0.02,
                    vx=math.cos(ang) * spd,
                    vy=math.sin(ang) * spd * 0.5 - 0.09,
                    gravity=0.02,
                    drag=0.9,
                    age=0.0,
                    life=self._rng.uniform(0.6, 1.05),
                    color=(255, 236, 128) if i % 2 == 0 else (204, 168, 255),
                    kind="spark",
                    size=1.3,
                )
            )

    def emit_thruster(self, x: float, y: float, facing: int, burst: bool = False) -> None:
        if burst:
            self.spawn(
                Particle(
                    x=x,
                    y=y - 0.08,
                    vx=0.0,
                    vy=0.0,
                    gravity=0.0,
                    drag=0.0,
                    age=0.0,
                    life=0.55,
                    color=(76, 255, 198),
                    kind="ring",
                    size=2.2,
                )
            )
        for _ in range(7 if burst else 3):
            self.spawn(
                Particle(
                    x=x - facing * 0.02 + self._rng.uniform(-0.015, 0.015),
                    y=y - 0.06,
                    vx=-facing * self._rng.uniform(0.06, 0.18) + self._rng.uniform(-0.03, 0.03),
                    vy=self._rng.uniform(0.04, 0.14),
                    gravity=-0.02,
                    drag=1.8,
                    age=0.0,
                    life=self._rng.uniform(0.28, 0.50),
                    color=(64, 235, 255) if self._rng.random() < 0.7 else (255, 168, 72),
                    kind="dot",
                    size=1.5,
                )
            )

    def emit_slime_splash(self, x: float, y: float, burst: bool = False) -> None:
        for i in range(9 if burst else 4):
            ang = self._rng.uniform(-math.pi, 0.0)
            spd = self._rng.uniform(0.07, 0.22 if burst else 0.14)
            col = (88, 232, 255) if i % 3 != 0 else (218, 255, 140)
            self.spawn(
                Particle(
                    x=x + self._rng.uniform(-0.02, 0.02),
                    y=y - 0.04,
                    vx=math.cos(ang) * spd,
                    vy=math.sin(ang) * spd,
                    gravity=0.45,
                    drag=0.8,
                    age=0.0,
                    life=self._rng.uniform(0.45, 0.85),
                    color=col,
                    kind="dot",
                    size=1.4,
                )
            )

    def emit_taiko_rings(self, x: float, y: float, burst: bool = False) -> None:
        self.spawn(
            Particle(
                x=x,
                y=y - 0.06,
                vx=0.0,
                vy=0.0,
                gravity=0.0,
                drag=0.0,
                age=0.0,
                life=0.65 if burst else 0.45,
                color=(255, 110, 72),
                kind="ring",
                size=2.6 if burst else 1.8,
            )
        )
        if burst:
            self.spawn(
                Particle(
                    x=x,
                    y=y - 0.06,
                    vx=0.0,
                    vy=0.0,
                    gravity=0.0,
                    drag=0.0,
                    age=0.0,
                    life=0.8,
                    color=(255, 214, 92),
                    kind="ring",
                    size=3.2,
                )
            )
        for _ in range(7 if burst else 3):
            ang = self._rng.uniform(-math.pi, 0.0)
            spd = self._rng.uniform(0.08, 0.22 if burst else 0.14)
            self.spawn(
                Particle(
                    x=x + self._rng.uniform(-0.02, 0.02),
                    y=y - 0.09,
                    vx=math.cos(ang) * spd,
                    vy=math.sin(ang) * spd - 0.03,
                    gravity=0.14,
                    drag=1.6,
                    age=0.0,
                    life=self._rng.uniform(0.35, 0.65),
                    color=(255, 224, 108) if self._rng.random() < 0.6 else (255, 92, 92),
                    kind="spark",
                    size=1.4,
                )
            )

    def emit_idol_spotlight(self, x: float, y: float, burst: bool = False) -> None:
        self.spawn(
            Particle(
                x=x,
                y=y - 0.02,
                vx=0.0,
                vy=0.0,
                gravity=0.0,
                drag=0.0,
                age=0.0,
                life=0.85 if burst else 0.55,
                color=(255, 236, 168),
                kind="spotlight",
                size=2.0 if burst else 1.4,
            )
        )
        for i in range(8 if burst else 3):
            self.spawn(
                Particle(
                    x=x + self._rng.uniform(-0.08, 0.08),
                    y=y - self._rng.uniform(0.18, 0.30),
                    vx=self._rng.uniform(-0.025, 0.025),
                    vy=self._rng.uniform(0.04, 0.10),
                    gravity=0.02,
                    drag=0.4,
                    age=0.0,
                    life=self._rng.uniform(0.7, 1.2),
                    color=(255, 118, 186) if i % 2 == 0 else (255, 194, 228),
                    kind="heart",
                    size=1.3 if burst else 1.0,
                )
            )

    def emit_hitodama_wisps(self, x: float, y: float, burst: bool = False) -> None:
        for i in range(7 if burst else 3):
            ang = self._rng.uniform(0.0, 2.0 * math.pi)
            spd = self._rng.uniform(0.03, 0.09 if burst else 0.06)
            self.spawn(
                Particle(
                    x=x + math.cos(ang) * 0.035,
                    y=y - 0.10 + math.sin(ang) * 0.035,
                    vx=math.cos(ang) * spd,
                    vy=math.sin(ang) * spd * 0.5 - 0.045,
                    gravity=-0.03,
                    drag=0.8,
                    age=0.0,
                    life=self._rng.uniform(0.7, 1.2),
                    color=(110, 248, 224) if i % 2 == 0 else (188, 220, 255),
                    kind="wisp",
                    size=1.4 if burst else 1.1,
                )
            )

    def emit_tengu_feathers(self, x: float, y: float, facing: int, burst: bool = False) -> None:
        if burst:
            self.spawn(
                Particle(
                    x=x + facing * 0.04,
                    y=y - 0.10,
                    vx=facing * 0.16,
                    vy=-0.02,
                    gravity=0.0,
                    drag=1.4,
                    age=0.0,
                    life=0.45,
                    color=(158, 242, 186),
                    kind="slash",
                    size=1.9,
                    angle=0.18 * facing,
                )
            )
        for i in range(9 if burst else 3):
            self.spawn(
                Particle(
                    x=x + self._rng.uniform(-0.04, 0.04),
                    y=y - self._rng.uniform(0.08, 0.18),
                    vx=facing * self._rng.uniform(0.05, 0.18) + self._rng.uniform(-0.04, 0.04),
                    vy=self._rng.uniform(-0.09, 0.03),
                    gravity=0.06,
                    drag=1.4,
                    age=0.0,
                    life=self._rng.uniform(0.65, 1.15),
                    color=(54, 62, 92) if i % 3 != 0 else (126, 222, 152),
                    kind="feather",
                    size=1.3,
                    angle=self._rng.uniform(-0.6, 0.6),
                )
            )

    def emit_ninja_smoke(self, x: float, y: float, burst: bool = False) -> None:
        for i in range(9 if burst else 4):
            ang = self._rng.uniform(0.0, 2.0 * math.pi)
            spd = self._rng.uniform(0.04, 0.16 if burst else 0.09)
            self.spawn(
                Particle(
                    x=x + self._rng.uniform(-0.025, 0.025),
                    y=y - self._rng.uniform(0.03, 0.11),
                    vx=math.cos(ang) * spd,
                    vy=math.sin(ang) * spd * 0.6 - 0.03,
                    gravity=-0.02,
                    drag=2.4,
                    age=0.0,
                    life=self._rng.uniform(0.45, 0.85),
                    color=(214, 222, 238) if i % 2 == 0 else (152, 166, 192),
                    kind="smoke",
                    size=1.7 if burst else 1.2,
                )
            )
        for _ in range(4 if burst else 1):
            ang = self._rng.uniform(-1.0, 1.0)
            spd = self._rng.uniform(0.12, 0.24)
            self.spawn(
                Particle(
                    x=x,
                    y=y - 0.09,
                    vx=math.cos(ang) * spd,
                    vy=math.sin(ang) * spd,
                    gravity=0.1,
                    drag=2.0,
                    age=0.0,
                    life=0.35,
                    color=(86, 236, 218),
                    kind="spark",
                    size=1.3,
                )
            )

    def emit_bubble_fire(self, x: float, y: float, facing: int, burst: bool = False) -> None:
        for i in range(9 if burst else 4):
            spd = self._rng.uniform(0.08, 0.22 if burst else 0.14)
            spread = self._rng.uniform(-0.35, 0.35)
            is_bubble = (i % 2 == 0)
            self.spawn(
                Particle(
                    x=x + facing * 0.04,
                    y=y - 0.07,
                    vx=facing * math.cos(spread) * spd,
                    vy=math.sin(spread) * spd - 0.03,
                    gravity=-0.04 if is_bubble else 0.05,
                    drag=1.5,
                    age=0.0,
                    life=self._rng.uniform(0.45, 0.90),
                    color=(118, 240, 255) if is_bubble else (255, 146, 56),
                    kind="bubble" if is_bubble else "spark",
                    size=1.5 if burst else 1.2,
                )
            )

    def emit_zzz(self, x: float, y: float) -> None:
        self.spawn(
            Particle(
                x=x + self._rng.uniform(-0.01, 0.02),
                y=y - 0.14,
                vx=0.015,
                vy=-0.065,
                gravity=-0.01,
                drag=0.2,
                age=0.0,
                life=1.1,
                color=(208, 198, 255),
                kind="zzz",
                size=1.0,
            )
        )

    def emit_social_burst(self, x: float, y: float, kind: str) -> None:
        palette = {
            "heart": ((255, 108, 162), (255, 186, 214)),
            "note": ((108, 240, 255), (255, 138, 224)),
            "sparkle": ((255, 234, 118), (192, 244, 255)),
        }
        c1, c2 = palette.get(kind, palette["sparkle"])
        p_kind = "note" if kind == "note" else "spark"
        for i in range(6):
            ang = self._rng.uniform(-math.pi, 0.0)
            spd = self._rng.uniform(0.05, 0.14)
            self.spawn(
                Particle(
                    x=x + self._rng.uniform(-0.02, 0.02),
                    y=y - 0.14,
                    vx=math.cos(ang) * spd,
                    vy=math.sin(ang) * spd - 0.04,
                    gravity=0.08,
                    drag=1.0,
                    age=0.0,
                    life=self._rng.uniform(0.55, 0.9),
                    color=c1 if i % 2 == 0 else c2,
                    kind=p_kind,
                    size=1.3,
                )
            )

    def render(self, canvas_rgb: np.ndarray, layer: str = "fg") -> None:
        """Render background or foreground particles onto an (H, W, 3) uint8 canvas."""
        if not self.particles:
            return
        h, w, _ = canvas_rgb.shape
        scale_unit = max(1.0, min(w, h) * 0.04)
        u = max(1, int(round(min(w, h) / 110.0)))
        thin = (u + 1) // 2  # line width of the finer details

        for p in self.particles:
            is_bg = p.kind in BG_KINDS
            if (layer == "bg" and not is_bg) or (layer == "fg" and is_bg):
                continue

            prog = min(1.0, max(0.0, p.age / max(1e-4, p.life)))
            alpha = 1.0 - (prog ** 1.4)
            px = int(round(p.x * w))
            py = int(round(p.y * h))

            if p.kind in ("ring", "magic_circle"):
                rad_x = max(2, int(round((0.35 + prog * 1.4) * scale_unit * p.size)))
                rad_y = max(1, int(round(rad_x * (0.38 if p.kind == "magic_circle" else 0.72))))
                pts = 20 if p.kind == "magic_circle" else 16
                for i in range(pts):
                    a = i * (2.0 * math.pi / pts) + prog * 3.0
                    rx = px + int(round(math.cos(a) * rad_x))
                    ry = py + int(round(math.sin(a) * rad_y))
                    _rect(canvas_rgb, rx, ry, u, u, p.color, alpha * 0.9)
                    if p.kind == "magic_circle" and i % 3 == 0:
                        _rect(canvas_rgb, rx, ry - u, thin, thin, (255, 245, 180), alpha * 0.8)
            elif p.kind == "eq_bar":
                bar_h = max(2, int(round((1.0 - prog * 0.6) * scale_unit * 0.9 * p.size)))
                _rect(canvas_rgb, px, py - bar_h + 1, max(2, u + 1), bar_h, p.color, alpha * 0.85)
            elif p.kind == "slash":
                span = max(4, int(round(scale_unit * 2.2 * p.size)))
                dx = int(round(math.cos(p.angle) * span))
                dy = int(round(math.sin(p.angle) * span * 0.65))
                _draw_line_alpha(canvas_rgb, px - dx, py - dy, px + dx, py + dy, p.color, alpha, max(2, u + 1))
                _draw_line_alpha(
                    canvas_rgb, px - dx // 2, py - dy // 2, px + dx // 2, py + dy // 2, (255, 255, 255), alpha, u
                )
            elif p.kind == "spark":
                _stamp(canvas_rgb, px, py, _shape("sparkle", 2 * u), p.color, alpha * 0.85)
                _stamp(canvas_rgb, px, py, _shape("diamond", u // 2), (255, 255, 255), alpha)
            elif p.kind == "note":
                _stamp(canvas_rgb, px, py, _shape("disc", (u + 1) // 2), p.color, alpha)
                _rect(canvas_rgb, px + (u + 1) // 2, py - 3 * u, thin, 3 * u, p.color, alpha)
                _rect(canvas_rgb, px + (u + 1) // 2 + thin, py - 3 * u, u, thin, p.color, alpha * 0.9)
            elif p.kind == "zzz":
                _stamp(canvas_rgb, px, py, _letter_z(3 * u + 1, thin), p.color, alpha)
            elif p.kind == "petal":
                _rect(canvas_rgb, px, py, max(2, u + 1), u, p.color, alpha)
            elif p.kind == "spotlight":
                beam_h = max(6, int(round(scale_unit * 4.5 * p.size)))
                half_top = max(1, int(round(scale_unit * 0.4 * p.size)))
                half_bot = max(3, int(round(scale_unit * 1.3 * p.size)))
                rows = np.arange(beam_h)[:, None]
                cols = np.abs(np.arange(-half_bot, half_bot + 1))[None, :]
                beam = cols <= np.rint(half_top + (half_bot - half_top) * rows / max(1, beam_h - 1))
                _stamp(canvas_rgb, px, py - beam_h + beam_h // 2, beam, p.color, alpha * 0.22)
            elif p.kind == "heart":
                _stamp(canvas_rgb, px, py, _shape("heart", max(1, int(round(1.6 * u)))), p.color, alpha)
            elif p.kind == "wisp":
                _stamp(canvas_rgb, px, py, _shape("diamond", u), p.color, alpha * 0.85)
                _rect(canvas_rgb, px, py - u - thin, thin, thin, (255, 255, 255), alpha * 0.9)
            elif p.kind == "feather":
                for i in range(-u, u + 2):
                    _rect(canvas_rgb, px + i, py + int(round(i * p.angle)), 1, thin, p.color, alpha)
                _rect(canvas_rgb, px, py, thin, thin, (220, 232, 248), alpha * 0.7)
            elif p.kind == "smoke":
                rad = max(1, int(round((1.0 + prog * 0.9) * u * p.size)))
                _stamp(canvas_rgb, px, py, _shape("disc", rad), p.color, alpha * 0.55)
            elif p.kind == "bubble":
                rad = max(1, int(round(u * p.size)))
                _stamp(canvas_rgb, px, py, _shape("circle", rad), p.color, alpha * 0.9)
                _rect(canvas_rgb, px - rad // 2, py - rad // 2, thin, thin, (255, 255, 255), alpha)
            else:
                _rect(canvas_rgb, px, py, u, u, p.color, alpha)
                if p.size >= 1.4:
                    _rect(canvas_rgb, px + u, py, thin, u, p.color, alpha * 0.65)
