"""Full-bleed 24-bit animated anime backdrops painted across any resolution."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Dict, List

import numpy as np


@dataclass(frozen=True)
class SceneMeta:
    """Metadata and renderer callback for a full-bleed animated backdrop."""

    id: str
    name: str
    description: str
    ground_ratio: float
    render_fn: Callable[[int, int, float], np.ndarray]


def _vertical_gradient(h: int, w: int, stops: List[tuple[float, tuple[int, int, int]]]) -> np.ndarray:
    """Create a smooth (H, W, 3) float32 vertical gradient from normalized color stops."""
    y = np.linspace(0.0, 1.0, max(1, h), dtype=np.float32)
    r = np.zeros(h, dtype=np.float32)
    g = np.zeros(h, dtype=np.float32)
    b = np.zeros(h, dtype=np.float32)

    for i in range(len(stops) - 1):
        p0, c0 = stops[i]
        p1, c1 = stops[i + 1]
        mask = (y >= p0) & (y <= p1 if i == len(stops) - 2 else y < p1)
        span = max(1e-5, p1 - p0)
        alpha = np.clip((y[mask] - p0) / span, 0.0, 1.0)
        r[mask] = c0[0] + (c1[0] - c0[0]) * alpha
        g[mask] = c0[1] + (c1[1] - c0[1]) * alpha
        b[mask] = c0[2] + (c1[2] - c0[2]) * alpha

    col_rgb = np.stack([r, g, b], axis=1)
    canvas = np.broadcast_to(col_rgb[:, None, :], (h, w, 3)).copy()
    return np.clip(canvas, 0, 255).astype(np.float32)


def _draw_disc(
    canvas: np.ndarray,
    cx: float,
    cy: float,
    radius: float,
    color: tuple[int, int, int],
    soft_glow: float = 0.0,
) -> None:
    """Paint an antialiased circle with optional soft radial glow onto float32 canvas."""
    h, w, _ = canvas.shape
    r_max = int(np.ceil(radius + soft_glow + 2))
    y0 = max(0, int(cy - r_max))
    y1 = min(h, int(cy + r_max + 1))
    x0 = max(0, int(cx - r_max))
    x1 = min(w, int(cx + r_max + 1))
    if y1 <= y0 or x1 <= x0:
        return

    yy, xx = np.ogrid[y0:y1, x0:x1]
    dist = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2)
    core = np.clip(1.0 - (dist - radius), 0.0, 1.0)
    if soft_glow > 0.0:
        glow = np.clip(1.0 - (dist - radius) / soft_glow, 0.0, 1.0) ** 2 * 0.45
        alpha = np.maximum(core, glow)
    else:
        alpha = core

    col = np.array(color, dtype=np.float32)
    patch = canvas[y0:y1, x0:x1]
    canvas[y0:y1, x0:x1] = patch * (1.0 - alpha[:, :, None]) + col * alpha[:, :, None]


def _stamp_rect(
    canvas: np.ndarray, x: int, y: int, rw: int, rh: int, col: tuple[float, float, float]
) -> None:
    h, w, _ = canvas.shape
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(w, x + rw), min(h, y + rh)
    if x1 > x0 and y1 > y0:
        canvas[y0:y1, x0:x1] = col


def _draw_stars(canvas: np.ndarray, w: int, sky_h: int, t: float, seed: int, count: int) -> None:
    """Render deterministic twinkling anime stars scaled cleanly to resolution."""
    if sky_h <= 2 or w <= 2:
        return
    u = max(1, min(w, canvas.shape[0]) // 130)
    rng = np.random.default_rng(seed)
    xs = rng.integers(0, w, size=count)
    ys = rng.integers(0, max(1, sky_h), size=count)
    phases = rng.uniform(0.0, 2.0 * np.pi, size=count)
    speeds = rng.uniform(1.4, 4.2, size=count)
    twinkle = 0.45 + 0.55 * np.sin(t * speeds + phases)
    bright = np.where(twinkle > 0.72, 255.0, 155.0 + 75.0 * twinkle)

    for i in range(count):
        b = float(bright[i])
        x, y = int(xs[i]), int(ys[i])
        col = np.array([b * 0.92, b * 0.96, b], dtype=np.float32)
        y1 = min(sky_h, y + u)
        x1 = min(w, x + u)
        canvas[y:y1, x:x1] = np.clip(canvas[y:y1, x:x1] * 0.35 + col, 0, 255)


def render_sakura_twilight(h: int, w: int, t: float) -> np.ndarray:
    """Twilight sky, crescent moon, Mt. Fuji silhouette, lanterns, and drifting petals."""
    u = max(1, min(h, w) // 75)
    canvas = _vertical_gradient(
        h,
        w,
        [
            (0.0, (20, 18, 54)),
            (0.45, (64, 38, 96)),
            (0.72, (168, 78, 114)),
            (0.78, (38, 24, 52)),
            (1.0, (22, 14, 36)),
        ],
    )
    horizon = int(h * 0.76)
    _draw_stars(canvas, w, max(2, int(h * 0.46)), t, seed=101, count=max(18, min(95, (w * h) // (350 * u))))

    # Crescent moon in upper right.
    moon_r = max(3.0, min(h, w) * 0.085)
    mx, my = w * 0.80, h * 0.22
    _draw_disc(canvas, mx, my, moon_r, (255, 240, 208), soft_glow=moon_r * 1.4)
    _draw_disc(canvas, mx - moon_r * 0.38, my - moon_r * 0.22, moon_r * 0.85, (34, 24, 66))

    # Distant Mt. Fuji silhouette with snow cap.
    xs = np.arange(w, dtype=np.float32)
    peak_x = w * 0.36
    fuji_w = max(12.0, w * 0.34)
    slope = np.clip(1.0 - np.abs(xs - peak_x) / fuji_w, 0.0, 1.0)
    fuji_top = (horizon - (slope ** 1.35) * (h * 0.28)).astype(np.int32)
    snow_limit = horizon - h * 0.20

    ys = np.arange(h, dtype=np.int32)[:, None]
    fuji_mask = (ys >= fuji_top[None, :]) & (ys < horizon)
    snow_mask = fuji_mask & (ys < snow_limit)
    canvas[fuji_mask] = np.array([48, 36, 74], dtype=np.float32)
    canvas[snow_mask] = np.array([228, 204, 226], dtype=np.float32)

    # Silhouette rolling ridge and ground strip.
    ridge_top = (horizon - h * 0.05 - np.sin(xs * 0.06) * (h * 0.025)).astype(np.int32)
    ridge_mask = (ys >= ridge_top[None, :]) & (ys < horizon)
    canvas[ridge_mask] = np.array([30, 20, 48], dtype=np.float32)
    canvas[horizon:, :, :] = canvas[horizon:, :, :] * 0.72 + np.array([36, 22, 44], dtype=np.float32) * 0.28

    # Warm shrine lanterns along the path.
    for frac in (0.12, 0.88):
        lx = int(w * frac)
        ly = max(horizon - 2, min(h - 3, horizon))
        pulse = 0.85 + 0.15 * np.sin(t * 3.5 + frac * 10.0)
        _draw_disc(
            canvas,
            lx,
            ly - u,
            max(1.8, h * 0.024),
            (int(255 * pulse), int(188 * pulse), 92),
            soft_glow=max(3.5, h * 0.075),
        )

    # Parallax drifting sakura petals scaled with u.
    petal_count = max(18, min(75, (w * h) // (180 * u * u)))
    rng = np.random.default_rng(202)
    px0 = rng.uniform(0, w, size=petal_count)
    py0 = rng.uniform(0, h, size=petal_count)
    vx = rng.uniform(4.0 * u, 11.0 * u, size=petal_count)
    vy = rng.uniform(3.0 * u, 7.5 * u, size=petal_count)
    sway = rng.uniform(0.0, 6.28, size=petal_count)
    pw = max(1, u)
    ph = max(1, (u + 1) // 2)
    for i in range(petal_count):
        px = int((px0[i] + t * vx[i] + np.sin(t * 2.2 + sway[i]) * 2.4 * u) % w)
        py = int((py0[i] + t * vy[i]) % h)
        col = (255.0, 178.0, 212.0) if i % 2 == 0 else (255.0, 146.0, 190.0)
        _stamp_rect(canvas, px, py, pw + 1, ph, col)

    return np.clip(canvas, 0, 255).astype(np.uint8)


def render_cyber_rain(h: int, w: int, t: float) -> np.ndarray:
    """Neon Tokyo skyline with animated window lights, rain streaks, and wet reflections."""
    u = max(1, min(h, w) // 75)
    canvas = _vertical_gradient(
        h,
        w,
        [
            (0.0, (8, 10, 30)),
            (0.48, (18, 15, 50)),
            (0.74, (36, 18, 70)),
            (0.78, (15, 18, 40)),
            (1.0, (8, 12, 24)),
        ],
    )
    horizon = int(h * 0.76)

    rng = np.random.default_rng(303)
    x = 0
    win_step = max(3, 2 * u)
    win_size = max(1, u)
    while x < w:
        bw = int(rng.integers(max(4, w // 18), max(7, w // 9)))
        bh = int(rng.integers(max(4, int(h * 0.16)), max(8, int(h * 0.46))))
        x_end = min(w, x + bw)
        top = max(2, horizon - bh)
        shade = int(rng.integers(12, 24))
        canvas[top:horizon, x:x_end] = np.array([shade, shade + 2, shade + 16], dtype=np.float32)

        neon_col = (0, 240, 255) if rng.random() < 0.5 else (255, 48, 178)
        canvas[top : min(horizon, top + max(1, u // 2)), x:x_end] = np.array(neon_col, dtype=np.float32) * 0.85

        for wy in range(top + win_step, horizon - win_step, win_step + 1):
            for wx in range(x + max(1, u // 2), x_end - win_size, win_step):
                if rng.random() < 0.45:
                    blink = np.sin(t * 2.5 + wx * 0.7 + wy * 0.5)
                    if blink > -0.3:
                        wcol = (0, 225, 255) if (wx + wy) % 3 else (255, 90, 200)
                        c_val = np.array(wcol, dtype=np.float32) * (0.65 + 0.30 * blink)
                        canvas[wy : min(horizon, wy + win_size), wx : min(x_end, wx + win_size)] = c_val
        x = x_end + int(rng.integers(0, max(2, u)))

    # Wet neon street reflections below horizon.
    street_h = max(1, h - horizon)
    ys_street = np.arange(street_h, dtype=np.float32)[:, None]
    xs_street = np.arange(w, dtype=np.float32)[None, :]
    shimmer = 0.5 + 0.5 * np.sin(xs_street * (0.25 / u) + t * 5.0 + ys_street * (0.6 / u))
    canvas[horizon:, :, 0] += shimmer * 20.0
    canvas[horizon:, :, 1] += (1.0 - shimmer) * 16.0
    canvas[horizon:, :, 2] += 26.0

    # Diagonal cyan/lavender rain streaks scaled to resolution.
    rain_count = max(28, min(95, (w * h) // (120 * u * u)))
    rng_r = np.random.default_rng(404)
    rx0 = rng_r.uniform(0, w, size=rain_count)
    ry0 = rng_r.uniform(0, h, size=rain_count)
    rspeed = rng_r.uniform(28.0 * u, 48.0 * u, size=rain_count)
    streak_len = max(3, 3 * u)
    for i in range(rain_count):
        rx = int((rx0[i] - t * rspeed[i] * 0.35) % w)
        ry = int((ry0[i] + t * rspeed[i]) % h)
        col = np.array([120, 235, 255], dtype=np.float32) if i % 3 else np.array([255, 120, 225], dtype=np.float32)
        for step in range(streak_len):
            yy = (ry + step) % h
            xx = (rx - step // 2) % w
            canvas[yy, xx] = canvas[yy, xx] * 0.4 + col * 0.6

    return np.clip(canvas, 0, 255).astype(np.uint8)


def render_starry_rooftop(h: int, w: int, t: float) -> np.ndarray:
    """Deep starry night sky, shooting star, moonlit halo, and school rooftop railing."""
    u = max(1, min(h, w) // 75)
    canvas = _vertical_gradient(
        h,
        w,
        [
            (0.0, (8, 12, 36)),
            (0.50, (16, 28, 66)),
            (0.75, (36, 52, 96)),
            (0.78, (26, 28, 48)),
            (1.0, (18, 20, 34)),
        ],
    )
    horizon = int(h * 0.76)
    _draw_stars(canvas, w, max(2, horizon - 3), t, seed=505, count=max(26, min(110, (w * h) // (220 * u))))

    moon_r = max(3.0, min(h, w) * 0.08)
    _draw_disc(canvas, w * 0.22, h * 0.20, moon_r, (245, 248, 255), soft_glow=moon_r * 1.8)

    cycle = t % 4.5
    if cycle < 1.1:
        prog = cycle / 1.1
        sx = int(w * (0.35 + prog * 0.45))
        sy = int(h * (0.10 + prog * 0.28))
        trail = 6 * u
        for k in range(trail):
            tx, ty = sx - k * 2, sy - k
            if 0 <= tx < w and 0 <= ty < horizon:
                fade = 1.0 - k / trail
                _stamp_rect(canvas, tx, ty, u, max(1, u // 2), (240.0 * fade, 248.0 * fade, 255.0 * fade))

    rail_top = max(2, horizon - max(3, int(h * 0.08)))
    if rail_top < horizon:
        bar_t = max(1, u // 2)
        canvas[rail_top : rail_top + bar_t, :, :] = np.array([72, 82, 118], dtype=np.float32)
        mid_rail = (rail_top + horizon) // 2
        canvas[mid_rail : mid_rail + bar_t, :, :] = np.array([54, 62, 92], dtype=np.float32)
        for px in range(0, w, max(6, w // 14)):
            canvas[rail_top:horizon, px : min(w, px + bar_t)] = np.array([64, 74, 108], dtype=np.float32)

    canvas[horizon : min(h, horizon + max(1, u // 2)), :, :] = np.array([86, 94, 126], dtype=np.float32)
    return np.clip(canvas, 0, 255).astype(np.uint8)


def render_sunset_beach(h: int, w: int, t: float) -> np.ndarray:
    """Golden anime sunset, shimmering ocean waves, and warm sandy shore."""
    u = max(1, min(h, w) // 75)
    canvas = _vertical_gradient(
        h,
        w,
        [
            (0.0, (48, 30, 84)),
            (0.32, (150, 62, 100)),
            (0.56, (232, 128, 78)),
            (0.58, (36, 88, 128)),
            (0.77, (54, 134, 154)),
            (0.80, (202, 162, 118)),
            (1.0, (160, 120, 86)),
        ],
    )
    sea_top = int(h * 0.56)
    shore = int(h * 0.79)

    sun_r = max(3.5, min(h, w) * 0.11)
    sun_x = w * 0.52
    sun_y = sea_top - sun_r * 0.25
    _draw_disc(canvas, sun_x, sun_y, sun_r, (255, 224, 142), soft_glow=sun_r * 1.5)

    sea_sky_strip = _vertical_gradient(
        max(1, h - sea_top), w, [(0.0, (42, 94, 134)), (0.85, (54, 138, 158)), (1.0, (66, 150, 168))]
    )
    canvas[sea_top:shore] = sea_sky_strip[: max(0, shore - sea_top)]

    for row in range(sea_top, shore, max(1, u)):
        rel = (row - sea_top) / max(1, shore - sea_top)
        half_span = max(2.0, sun_r * (1.1 - rel * 0.55) + np.sin(t * 4.0 + row * 0.25) * 2.5 * u)
        x0 = max(0, int(sun_x - half_span))
        x1 = min(w, int(sun_x + half_span))
        if ((row // max(1, u)) + int(t * 5)) % 2 == 0 and x1 > x0:
            r1 = min(shore, row + max(1, u // 2))
            canvas[row:r1, x0:x1] = np.array([255, 212, 134], dtype=np.float32) * 0.72 + canvas[row:r1, x0:x1] * 0.28

    xs = np.arange(w, dtype=np.float32)
    foam_y = (shore + np.sin(xs * (0.12 / u) + t * 2.8) * max(1.0, h * 0.018)).astype(np.int32)
    foam_t = max(1, u)
    for x in range(w):
        fy = max(sea_top, min(h - foam_t - 1, int(foam_y[x])))
        canvas[fy : fy + foam_t, x] = np.array([245, 250, 255], dtype=np.float32)
        if fy + foam_t < h:
            canvas[fy + foam_t, x] = np.array([214, 232, 238], dtype=np.float32)

    return np.clip(canvas, 0, 255).astype(np.uint8)


def render_shrine_dawn(h: int, w: int, t: float) -> np.ndarray:
    """Misty emerald-gold dawn, vermilion torii gate, swaying bamboo, and spirit fireflies."""
    u = max(1, min(h, w) // 75)
    canvas = _vertical_gradient(
        h,
        w,
        [
            (0.0, (20, 48, 62)),
            (0.42, (52, 104, 100)),
            (0.74, (224, 174, 108)),
            (0.78, (30, 46, 40)),
            (1.0, (20, 30, 26)),
        ],
    )
    horizon = int(h * 0.76)

    _draw_disc(
        canvas,
        w * 0.5,
        horizon - h * 0.16,
        max(4.0, min(h, w) * 0.11),
        (255, 228, 158),
        soft_glow=max(6.0, min(h, w) * 0.22),
    )

    gate_w = max(16, int(w * 0.34))
    gx0 = (w - gate_w) // 2
    gx1 = gx0 + gate_w
    pillar_h = max(8, int(h * 0.36))
    top_y = max(2, horizon - pillar_h)
    pillar_w = max(2, gate_w // 11)
    vermilion = np.array([204, 48, 42], dtype=np.float32)
    dark_cap = np.array([42, 24, 28], dtype=np.float32)

    left_p = gx0 + gate_w // 5
    right_p = gx1 - gate_w // 5 - pillar_w
    canvas[top_y:horizon, left_p : left_p + pillar_w] = vermilion
    canvas[top_y:horizon, right_p : right_p + pillar_w] = vermilion
    lintel_h = max(1, pillar_h // 9)
    canvas[top_y : top_y + lintel_h, gx0:gx1] = dark_cap
    canvas[top_y + lintel_h : top_y + lintel_h * 2, gx0 + 1 : gx1 - 1] = vermilion
    nuki_y = top_y + max(3, pillar_h // 4)
    canvas[nuki_y : nuki_y + max(1, lintel_h - 1), gx0 + 2 : gx1 - 2] = vermilion

    stalk_w = max(1, u)
    for side_x in (int(w * 0.06), int(w * 0.11), int(w * 0.89), int(w * 0.94)):
        for y in range(max(0, horizon - int(h * 0.55)), horizon):
            sway = int(round(np.sin(t * 1.4 + y * (0.05 / u) + side_x) * (1.0 - y / max(1, horizon)) * 2.0 * u))
            bx = max(0, min(w - stalk_w, side_x + sway))
            canvas[y, bx : bx + stalk_w] = np.array([44, 86, 62], dtype=np.float32)

    ff_count = max(14, min(65, (w * h) // (210 * u * u)))
    rng = np.random.default_rng(606)
    fx0 = rng.uniform(0, w, size=ff_count)
    fy0 = rng.uniform(0, h, size=ff_count)
    fsp = rng.uniform(2.5 * u, 6.0 * u, size=ff_count)
    fph = rng.uniform(0, 6.28, size=ff_count)
    for i in range(ff_count):
        fx = int((fx0[i] + np.sin(t * 1.8 + fph[i]) * 3.0 * u) % w)
        fy = int((fy0[i] - t * fsp[i]) % h)
        glow = 0.55 + 0.45 * np.sin(t * 4.5 + fph[i])
        _stamp_rect(canvas, fx, fy, u, u, (255.0, float(235 * glow + 20), float(110 * glow)))

    return np.clip(canvas, 0, 255).astype(np.uint8)


SCENES: Dict[str, SceneMeta] = {
    "sakura": SceneMeta(
        id="sakura",
        name="Sakura Twilight",
        description="Crescent moon, Mt. Fuji silhouette, lanterns, and drifting sakura petals",
        ground_ratio=0.76,
        render_fn=render_sakura_twilight,
    ),
    "cyber": SceneMeta(
        id="cyber",
        name="Cyber Rain",
        description="Neon Tokyo skyline, rain streaks, and wet street reflections",
        ground_ratio=0.76,
        render_fn=render_cyber_rain,
    ),
    "rooftop": SceneMeta(
        id="rooftop",
        name="Starry Rooftop",
        description="Twinkling stars, shooting star, moonlit sky, and school rooftop railing",
        ground_ratio=0.76,
        render_fn=render_starry_rooftop,
    ),
    "beach": SceneMeta(
        id="beach",
        name="Sunset Beach",
        description="Golden anime sunset, shimmering ocean waves, and sandy shoreline",
        ground_ratio=0.79,
        render_fn=render_sunset_beach,
    ),
    "shrine": SceneMeta(
        id="shrine",
        name="Shrine Dawn",
        description="Misty vermilion torii gate, swaying bamboo, and spirit fireflies",
        ground_ratio=0.76,
        render_fn=render_shrine_dawn,
    ),
}

SCENE_ORDER: List[str] = ["sakura", "cyber", "rooftop", "beach", "shrine"]


def render_scene(scene_id: str, height: int, width: int, t: float) -> np.ndarray:
    """Render the named full-bleed animated backdrop to an (H, W, 3) uint8 canvas."""
    meta = SCENES.get(scene_id, SCENES["sakura"])
    return meta.render_fn(height, width, t)
