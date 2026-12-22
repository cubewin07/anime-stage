"""World-space particle and anime VFX engine."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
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


def _blend_px(canvas: np.ndarray, x: int, y: int, col: RGB, alpha: float) -> None:
    h, w, _ = canvas.shape
    if 0 <= x < w and 0 <= y < h and alpha > 0.01:
        a = min(1.0, max(0.0, alpha))
        dst = canvas[y, x]
        canvas[y, x, 0] = int(col[0] * a + dst[0] * (1.0 - a))
        canvas[y, x, 1] = int(col[1] * a + dst[1] * (1.0 - a))
        canvas[y, x, 2] = int(col[2] * a + dst[2] * (1.0 - a))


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
    steps = max(1, int(max(abs(x1 - x0), abs(y1 - y0))))
    r = max(0, thickness // 2)
    for i in range(steps + 1):
        t = i / steps
        cx = int(round(x0 + (x1 - x0) * t))
        cy = int(round(y0 + (y1 - y0) * t))
        if r == 0:
            _blend_px(canvas, cx, cy, col, alpha)
        else:
            for dy in range(-r, r + 1):
                for dx in range(-r, r + 1):
                    _blend_px(canvas, cx + dx, cy + dy, col, alpha)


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
                    for dy in range(u):
                        for dx in range(u):
                            _blend_px(canvas_rgb, rx + dx, ry + dy, p.color, alpha * 0.9)
                    if p.kind == "magic_circle" and i % 3 == 0:
                        _blend_px(canvas_rgb, rx, ry - u, (255, 245, 180), alpha * 0.8)
            elif p.kind == "eq_bar":
                bar_h = max(2, int(round((1.0 - prog * 0.6) * scale_unit * 0.9 * p.size)))
                bar_w = max(2, u + 1)
                for dy in range(bar_h):
                    for dx in range(bar_w):
                        _blend_px(canvas_rgb, px + dx, py - dy, p.color, alpha * 0.85)
            elif p.kind == "slash":
                span = max(4, int(round(scale_unit * 2.2 * p.size)))
                dx = int(round(math.cos(p.angle) * span))
                dy = int(round(math.sin(p.angle) * span * 0.65))
                _draw_line_alpha(canvas_rgb, px - dx, py - dy, px + dx, py + dy, p.color, alpha, thickness=max(2, u + 1))
                _draw_line_alpha(canvas_rgb, px - dx // 2, py - dy // 2, px + dx // 2, py + dy // 2, (255, 255, 255), alpha, thickness=max(1, u))
            elif p.kind == "spark":
                for dy in range(u):
                    for dx in range(u):
                        _blend_px(canvas_rgb, px + dx, py + dy, (255, 255, 255), alpha)
                arm = max(1, u)
                for ox, oy in ((-arm, 0), (arm, 0), (0, -arm), (0, arm)):
                    _blend_px(canvas_rgb, px + ox, py + oy, p.color, alpha * 0.85)
            elif p.kind == "note":
                for dy in range(u):
                    for dx in range(u + 1):
                        _blend_px(canvas_rgb, px + dx, py + dy, p.color, alpha)
                for s in range(1, 3 * u + 1):
                    _blend_px(canvas_rgb, px + u, py - s, p.color, alpha)
                for fx in range(u, 2 * u + 1):
                    _blend_px(canvas_rgb, px + fx, py - 3 * u, p.color, alpha * 0.9)
            elif p.kind == "zzz":
                for ox in (0, u, 2 * u):
                    for dy in range(u):
                        for dx in range(u):
                            _blend_px(canvas_rgb, px + ox + dx, py - 2 * u + dy, p.color, alpha)
                            _blend_px(canvas_rgb, px + ox + dx, py + dy, p.color, alpha)
                _blend_px(canvas_rgb, px + u, py - u, p.color, alpha)
            elif p.kind == "petal":
                for dy in range(max(1, u)):
                    for dx in range(max(2, u + 1)):
                        _blend_px(canvas_rgb, px + dx, py + dy, p.color, alpha)
            elif p.kind == "spotlight":
                beam_h = max(6, int(round(scale_unit * 4.5 * p.size)))
                half_top = max(1, int(round(scale_unit * 0.4 * p.size)))
                half_bot = max(3, int(round(scale_unit * 1.3 * p.size)))
                for dy in range(beam_h):
                    frac = dy / max(1, beam_h - 1)
                    hw = int(round(half_top + (half_bot - half_top) * frac))
                    yy = py - beam_h + dy
                    if 0 <= yy < h:
                        for dx in range(-hw, hw + 1):
                            _blend_px(canvas_rgb, px + dx, yy, p.color, alpha * 0.22)
            elif p.kind == "heart":
                s = max(1, u)
                for ox, oy in ((-s, -s), (s, -s), (-s, 0), (0, 0), (s, 0), (0, s)):
                    _blend_px(canvas_rgb, px + ox, py + oy, p.color, alpha)
            elif p.kind == "wisp":
                rad = max(1, u)
                for dy in range(-rad, rad + 1):
                    for dx in range(-rad, rad + 1):
                        if abs(dx) + abs(dy) <= rad:
                            _blend_px(canvas_rgb, px + dx, py + dy, p.color, alpha * 0.85)
                _blend_px(canvas_rgb, px, py - rad - 1, (255, 255, 255), alpha * 0.9)
            elif p.kind == "feather":
                for i in range(-u, u + 2):
                    _blend_px(canvas_rgb, px + i, py + int(round(i * p.angle)), p.color, alpha)
                _blend_px(canvas_rgb, px, py, (220, 232, 248), alpha * 0.7)
            elif p.kind == "smoke":
                rad = max(1, int(round((1.0 + prog * 0.9) * u * p.size)))
                for dy in range(-rad, rad + 1):
                    for dx in range(-rad, rad + 1):
                        if dx * dx + dy * dy <= rad * rad:
                            _blend_px(canvas_rgb, px + dx, py + dy, p.color, alpha * 0.55)
            elif p.kind == "bubble":
                rad = max(1, int(round(u * p.size)))
                for dy in range(-rad, rad + 1):
                    for dx in range(-rad, rad + 1):
                        d2 = dx * dx + dy * dy
                        if rad * rad - rad <= d2 <= rad * rad + 1:
                            _blend_px(canvas_rgb, px + dx, py + dy, p.color, alpha * 0.9)
                _blend_px(canvas_rgb, px - rad // 2, py - rad // 2, (255, 255, 255), alpha)
            else:
                rad = max(1, u)
                for dy in range(rad):
                    for dx in range(rad):
                        _blend_px(canvas_rgb, px + dx, py + dy, p.color, alpha)
                        if p.size >= 1.4:
                            _blend_px(canvas_rgb, px + dx + 1, py + dy, p.color, alpha * 0.65)
