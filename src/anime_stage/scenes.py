"""16-bit retro Bayer-dithered pixel-art anime backdrops across any resolution."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Dict, List, Tuple

import numpy as np

RGB = Tuple[int, int, int]

# Classic 4x4 Bayer ordered dithering threshold matrix normalized to [0, 1).
_BAYER4 = (
    np.array(
        [
            [0, 8, 2, 10],
            [12, 4, 14, 6],
            [3, 11, 1, 9],
            [15, 7, 13, 5],
        ],
        dtype=np.float32,
    )
    / 16.0
)


@dataclass(frozen=True)
class SceneMeta:
    """Metadata and renderer callback for a full-bleed animated pixel backdrop."""

    id: str
    name: str
    description: str
    ground_ratio: float
    render_fn: Callable[[int, int, float], np.ndarray]


def _dithered_sky_gradient(
    h: int, w: int, stops: List[Tuple[float, RGB]]
) -> np.ndarray:
    """Quantize a multi-stop vertical gradient with 4x4 Bayer ordered dithering."""
    canvas = np.zeros((h, w, 3), dtype=np.uint8)
    y = np.linspace(0.0, 1.0, max(1, h), dtype=np.float32)
    bayer = np.tile(_BAYER4, ((h + 3) // 4, (w + 3) // 4))[:h, :w]

    for i in range(len(stops) - 1):
        p0, c0 = stops[i]
        p1, c1 = stops[i + 1]
        mask_y = (y >= p0) & (y <= p1 if i == len(stops) - 2 else y < p1)
        if not np.any(mask_y):
            continue
        span = max(1e-5, p1 - p0)
        frac = ((y[mask_y] - p0) / span)[:, None]
        choose_c1 = frac > bayer[mask_y]
        c0_arr = np.array(c0, dtype=np.uint8)
        c1_arr = np.array(c1, dtype=np.uint8)
        band = np.where(choose_c1[:, :, None], c1_arr, c0_arr)
        canvas[mask_y] = band
    return canvas


def _pixel_disc(
    canvas: np.ndarray,
    cx: float,
    cy: float,
    radius: float,
    color: RGB,
    dither_halo: float = 0.0,
) -> None:
    """Paint a crisp pixel circle with optional checkerboard-dithered outer halo."""
    h, w, _ = canvas.shape
    r_max = int(np.ceil(radius + dither_halo + 1))
    y0 = max(0, int(cy - r_max))
    y1 = min(h, int(cy + r_max + 1))
    x0 = max(0, int(cx - r_max))
    x1 = min(w, int(cx + r_max + 1))
    if y1 <= y0 or x1 <= x0:
        return

    yy, xx = np.ogrid[y0:y1, x0:x1]
    dist2 = (xx - cx) ** 2 + (yy - cy) ** 2
    core = dist2 <= (radius * radius)
    col = np.array(color, dtype=np.uint8)
    patch = canvas[y0:y1, x0:x1]
    patch[core] = col

    if dither_halo > 0.0:
        r_out = radius + dither_halo
        halo_ring = (dist2 > radius * radius) & (dist2 <= r_out * r_out)
        checker = ((yy + xx) & 1) == 0
        halo_mask = halo_ring & checker
        if np.any(halo_mask):
            mixed = ((patch.astype(np.uint16) * 2 + col.astype(np.uint16)) // 3).astype(np.uint8)
            patch[halo_mask] = mixed[halo_mask]


def _stamp_rect(canvas: np.ndarray, x: int, y: int, rw: int, rh: int, col: RGB) -> None:
    h, w, _ = canvas.shape
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(w, x + rw), min(h, y + rh)
    if x1 > x0 and y1 > y0:
        canvas[y0:y1, x0:x1] = col


def _draw_pixel_stars(
    canvas: np.ndarray, w: int, sky_h: int, t: float, seed: int, count: int
) -> None:
    """Draw deterministic 1px and 16-bit '+' twinkling pixel stars."""
    if sky_h <= 2 or w <= 2:
        return
    rng = np.random.default_rng(seed)
    xs = rng.integers(1, max(2, w - 1), size=count)
    ys = rng.integers(1, max(2, sky_h - 1), size=count)
    phases = rng.uniform(0.0, 2.0 * np.pi, size=count)
    speeds = rng.uniform(1.6, 4.4, size=count)
    twinkle = 0.5 + 0.5 * np.sin(t * speeds + phases)

    for i in range(count):
        x, y = int(xs[i]), int(ys[i])
        tw = float(twinkle[i])
        if tw > 0.86 and (i % 4 == 0):
            core: RGB = (255, 252, 232)
            arm: RGB = (180, 198, 255)
            _stamp_rect(canvas, x, y, 1, 1, core)
            for ox, oy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                if 0 <= x + ox < w and 0 <= y + oy < sky_h:
                    canvas[y + oy, x + ox] = arm
        elif tw > 0.42:
            b = int(170 + 85 * tw)
            canvas[y, x] = (min(255, int(b * 0.94)), min(255, int(b * 0.96)), b)


def _tile_stone_ground(
    canvas: np.ndarray, horizon: int, base: RGB, dark: RGB, highlight: RGB
) -> None:
    """Paint crisp 16-bit perspective brick/stone ground rows below horizon."""
    h, w, _ = canvas.shape
    if horizon >= h:
        return
    canvas[horizon, :] = highlight
    step_y = max(3, (h - horizon) // 6)
    tile_w = max(8, w // 12)
    for y in range(horizon + 1, h):
        canvas[y, :] = base
        row_band = (y - horizon) // step_y
        if (y - horizon) % step_y == 0:
            canvas[y, :] = dark
        else:
            offset = (row_band % 2) * (tile_w // 2)
            for x in range(offset, w, tile_w):
                canvas[y, x] = dark


def render_sakura_twilight(h: int, w: int, t: float) -> np.ndarray:
    """16-bit twilight sky, pixel Mt. Fuji, shrine lanterns, tiled ground & petals."""
    horizon = int(h * 0.76)
    canvas = _dithered_sky_gradient(
        h,
        w,
        [
            (0.0, (20, 18, 54)),
            (0.28, (44, 28, 78)),
            (0.54, (84, 42, 102)),
            (0.75, (168, 76, 114)),
            (1.0, (36, 22, 50)),
        ],
    )
    _draw_pixel_stars(
        canvas, w, max(4, int(h * 0.48)), t, seed=101, count=max(16, min(64, (w * h) // 360))
    )

    # Pixel crescent moon in upper right with subtle checkerboard halo.
    moon_r = max(3.0, min(h, w) * 0.085)
    mx, my = int(w * 0.80), int(h * 0.22)
    _pixel_disc(canvas, mx, my, moon_r, (255, 240, 206), dither_halo=max(2.0, moon_r * 0.38))
    _pixel_disc(canvas, mx - moon_r * 0.38, my - moon_r * 0.22, moon_r * 0.86, (30, 22, 64))

    # Stepped pixel Mt. Fuji silhouette with crisp jagged snow cap & shading.
    xs = np.arange(w, dtype=np.float32)
    peak_x = w * 0.36
    fuji_w = max(12.0, w * 0.34)
    slope = np.clip(1.0 - np.abs(xs - peak_x) / fuji_w, 0.0, 1.0)
    fuji_top = (horizon - (slope ** 1.32) * (h * 0.29)).astype(np.int32)
    snow_jagged = (horizon - h * 0.195 + (((np.arange(w) // 2) % 3) - 1)).astype(np.int32)

    ys = np.arange(h, dtype=np.int32)[:, None]
    fuji_mask = (ys >= fuji_top[None, :]) & (ys < horizon)
    snow_mask = fuji_mask & (ys < snow_jagged[None, :])
    canvas[fuji_mask] = (46, 36, 76)
    canvas[snow_mask & (np.arange(w)[None, :] < int(peak_x))] = (232, 212, 232)
    canvas[snow_mask & (np.arange(w)[None, :] >= int(peak_x))] = (188, 166, 208)

    # Silhouette pine ridge + subtle checkerboard depth band.
    ridge_top = (horizon - h * 0.055 - np.sin(xs * 0.11) * (h * 0.025) - ((np.arange(w) % 3) == 0)).astype(np.int32)
    ridge_mask = (ys >= ridge_top[None, :]) & (ys < horizon)
    canvas[ridge_mask] = (28, 18, 46)

    # Retro stone courtyard path below horizon.
    _tile_stone_ground(canvas, horizon, base=(38, 24, 52), dark=(24, 16, 36), highlight=(74, 46, 86))

    # Crisp pixel stone lanterns along the path.
    u = max(1, min(h, w) // 90)
    for frac in (0.11, 0.89):
        lx = int(w * frac)
        post_h = max(3, int(h * 0.06))
        _stamp_rect(canvas, lx - u, horizon - post_h, max(2, 2 * u), post_h, (66, 56, 84))
        _stamp_rect(canvas, lx - 2 * u, horizon - post_h - u, max(4, 4 * u), max(2, u), (44, 34, 64))
        glow_on = ((int(t * 4.0) + int(frac * 10)) % 2) == 0
        flame_col: RGB = (255, 224, 118) if glow_on else (255, 186, 82)
        _pixel_disc(canvas, lx, horizon - post_h - 2 * u, max(1.5, 1.8 * u), flame_col, dither_halo=2.5 * u)

    # Crisp 2x1 / 1x1 pixel sakura petals drifting diagonally.
    petal_count = max(16, min(48, (w * h) // 420))
    rng = np.random.default_rng(202)
    px0 = rng.uniform(0, w, size=petal_count)
    py0 = rng.uniform(0, h, size=petal_count)
    vx = rng.uniform(5.0, 12.0, size=petal_count)
    vy = rng.uniform(3.5, 8.0, size=petal_count)
    sway = rng.uniform(0.0, 6.28, size=petal_count)
    for i in range(petal_count):
        px = int((px0[i] + t * vx[i] + np.sin(t * 2.2 + sway[i]) * 2.5) % w)
        py = int((py0[i] + t * vy[i]) % h)
        col: RGB = (255, 182, 214) if i % 2 == 0 else (255, 146, 192)
        _stamp_rect(canvas, px, py, max(1, u + 1), max(1, u), col)

    return canvas


def render_cyber_rain(h: int, w: int, t: float) -> np.ndarray:
    """16-bit neon skyline, blinking pixel windows, wet street & crisp rain streaks."""
    horizon = int(h * 0.76)
    canvas = _dithered_sky_gradient(
        h,
        w,
        [
            (0.0, (8, 10, 30)),
            (0.45, (18, 14, 52)),
            (0.75, (42, 18, 76)),
            (1.0, (12, 14, 34)),
        ],
    )

    u = max(1, min(h, w) // 90)
    rng = np.random.default_rng(303)
    x = 0
    win_step = max(3, 3 * u)
    while x < w:
        bw = int(rng.integers(max(6, w // 16), max(9, w // 8)))
        bh = int(rng.integers(max(6, int(h * 0.18)), max(10, int(h * 0.48))))
        x_end = min(w, x + bw)
        top = max(2, horizon - bh)
        shade = int(rng.integers(14, 26))
        _stamp_rect(canvas, x, top, x_end - x, horizon - top, (shade, shade + 2, shade + 18))

        neon_col: RGB = (0, 240, 255) if rng.random() < 0.5 else (255, 52, 180)
        _stamp_rect(canvas, x, top, x_end - x, max(1, u), neon_col)

        for wy in range(top + win_step, horizon - win_step, win_step):
            for wx in range(x + max(1, u), x_end - u, win_step):
                if rng.random() < 0.45:
                    blink = np.sin(t * 2.5 + wx * 0.7 + wy * 0.5)
                    if blink > -0.25:
                        wcol: RGB = (46, 236, 255) if (wx + wy) % 3 else (255, 104, 212)
                        _stamp_rect(canvas, wx, wy, max(1, u), max(1, u), wcol)
        x = x_end + int(rng.integers(1, max(3, 2 * u)))

    # Wet asphalt + horizontal pixel neon reflection dashes below horizon.
    _tile_stone_ground(canvas, horizon, base=(12, 14, 34), dark=(8, 10, 24), highlight=(32, 34, 72))
    rng_ref = np.random.default_rng(313)
    dash_count = max(12, w // 7)
    for i in range(dash_count):
        rx = int((rng_ref.integers(0, w) + int(np.sin(t * 3.0 + i) * 2)) % w)
        ry = int(rng_ref.integers(horizon + 1, h))
        rlen = int(rng_ref.integers(2, max(4, 5 * u)))
        if ((int(t * 6) + i) % 3) != 0:
            rcol: RGB = (28, 186, 224) if i % 2 == 0 else (210, 56, 168)
            _stamp_rect(canvas, rx, ry, rlen, max(1, u), rcol)

    # Crisp 1px-wide diagonal pixel rain streaks.
    rain_count = max(22, min(65, (w * h) // 320))
    rng_r = np.random.default_rng(404)
    rx0 = rng_r.uniform(0, w, size=rain_count)
    ry0 = rng_r.uniform(0, h, size=rain_count)
    rspeed = rng_r.uniform(28.0, 48.0, size=rain_count)
    streak_len = max(3, 3 * u)
    for i in range(rain_count):
        rx = int((rx0[i] - t * rspeed[i] * 0.35) % w)
        ry = int((ry0[i] + t * rspeed[i]) % h)
        rcol = (120, 235, 255) if i % 3 else (255, 128, 226)
        for step in range(streak_len):
            yy = (ry + step) % h
            xx = (rx - step // 2) % w
            canvas[yy, xx] = rcol

    return canvas


def render_starry_rooftop(h: int, w: int, t: float) -> np.ndarray:
    """16-bit starry night sky, pixel moon, shooting star, and rooftop chain-link fence."""
    horizon = int(h * 0.76)
    canvas = _dithered_sky_gradient(
        h,
        w,
        [
            (0.0, (8, 12, 36)),
            (0.45, (16, 28, 68)),
            (0.75, (38, 56, 104)),
            (1.0, (24, 26, 46)),
        ],
    )
    _draw_pixel_stars(
        canvas, w, max(4, horizon - 4), t, seed=505, count=max(20, min(72, (w * h) // 280))
    )

    moon_r = max(3.0, min(h, w) * 0.085)
    _pixel_disc(canvas, int(w * 0.22), int(h * 0.20), moon_r, (245, 248, 255), dither_halo=moon_r * 0.8)

    cycle = t % 4.5
    if cycle < 1.1:
        prog = cycle / 1.1
        sx = int(w * (0.35 + prog * 0.45))
        sy = int(h * (0.10 + prog * 0.28))
        for k in range(7):
            tx, ty = sx - k * 2, sy - k
            if 0 <= tx < w and 0 <= ty < horizon:
                col: RGB = (255, 255, 255) if k < 2 else (142, 188, 255)
                canvas[ty, tx] = col

    # Concrete rooftop parapet & iron railing bars.
    rail_top = max(2, horizon - max(4, int(h * 0.09)))
    if rail_top < horizon:
        _stamp_rect(canvas, 0, rail_top, w, 1, (98, 112, 152))
        mid_rail = (rail_top + horizon) // 2
        _stamp_rect(canvas, 0, mid_rail, w, 1, (68, 78, 114))
        for px in range(0, w, max(6, w // 14)):
            _stamp_rect(canvas, px, rail_top, 1, horizon - rail_top, (84, 96, 136))

    _tile_stone_ground(canvas, horizon, base=(28, 30, 52), dark=(18, 20, 36), highlight=(104, 114, 148))
    return canvas


def render_sunset_beach(h: int, w: int, t: float) -> np.ndarray:
    """16-bit golden anime sunset, dithered sun reflection stripes & sandy pixel shore."""
    sea_top = int(h * 0.56)
    shore = int(h * 0.79)
    canvas = _dithered_sky_gradient(
        h,
        w,
        [
            (0.0, (48, 30, 84)),
            (0.28, (148, 60, 100)),
            (0.56, (236, 132, 76)),
            (0.79, (52, 128, 156)),
            (1.0, (194, 152, 108)),
        ],
    )

    sun_r = max(4.0, min(h, w) * 0.11)
    sun_x = int(w * 0.52)
    sun_y = int(sea_top - sun_r * 0.25)
    _pixel_disc(canvas, sun_x, sun_y, sun_r, (255, 224, 138), dither_halo=sun_r * 0.7)

    # Shimmering pixel ocean below sea_top.
    sea_grad = _dithered_sky_gradient(
        max(1, shore - sea_top),
        w,
        [(0.0, (38, 86, 128)), (0.55, (52, 124, 152)), (1.0, (66, 148, 168))],
    )
    if shore > sea_top:
        canvas[sea_top:shore] = sea_grad

    for row in range(sea_top, shore, 2):
        rel = (row - sea_top) / max(1, shore - sea_top)
        half_span = max(2.0, sun_r * (1.0 - rel * 0.55) + np.sin(t * 4.2 + row * 0.45) * 2.5)
        x0 = max(0, int(sun_x - half_span))
        x1 = min(w, int(sun_x + half_span))
        if ((row // 2) + int(t * 5)) % 2 == 0 and x1 > x0:
            canvas[row, x0:x1] = (255, 218, 132)

    # Pixel shoreline foam line + subtle textured sand below.
    xs = np.arange(w, dtype=np.float32)
    foam_y = (shore + np.sin(xs * 0.18 + t * 2.8) * max(1.0, h * 0.018)).astype(np.int32)
    if shore < h:
        canvas[shore:, :] = (196, 154, 110)
        rng_s = np.random.default_rng(707)
        sand_xs = rng_s.integers(0, w, size=max(20, (w * (h - shore)) // 18))
        sand_ys = rng_s.integers(shore, h, size=sand_xs.size)
        for sx, sy in zip(sand_xs, sand_ys):
            canvas[int(sy), int(sx)] = (172, 132, 92) if (sx + sy) % 2 else (214, 174, 128)

    for x in range(w):
        fy = max(sea_top, min(h - 2, int(foam_y[x])))
        canvas[fy, x] = (246, 250, 255)
        canvas[fy + 1, x] = (182, 220, 232)

    return canvas


def render_shrine_dawn(h: int, w: int, t: float) -> np.ndarray:
    """16-bit misty dawn sky, rising sun behind pixel Torii gate, bamboo & fireflies."""
    horizon = int(h * 0.76)
    canvas = _dithered_sky_gradient(
        h,
        w,
        [
            (0.0, (20, 48, 62)),
            (0.38, (50, 102, 98)),
            (0.75, (226, 176, 108)),
            (1.0, (26, 40, 34)),
        ],
    )

    sun_r = max(4.0, min(h, w) * 0.105)
    _pixel_disc(canvas, int(w * 0.5), int(horizon - h * 0.15), sun_r, (255, 228, 156), dither_halo=sun_r * 0.8)

    # Pixel vermilion Torii gate with shaded outline & dark kasagi cap.
    gate_w = max(20, int(w * 0.34))
    gx0 = (w - gate_w) // 2
    gx1 = gx0 + gate_w
    pillar_h = max(10, int(h * 0.36))
    top_y = max(2, horizon - pillar_h)
    pillar_w = max(2, gate_w // 10)
    vermilion: RGB = (206, 48, 42)
    vermilion_hi: RGB = (234, 84, 62)
    dark_cap: RGB = (42, 24, 28)

    left_p = gx0 + gate_w // 5
    right_p = gx1 - gate_w // 5 - pillar_w
    _stamp_rect(canvas, left_p, top_y, pillar_w, horizon - top_y, vermilion)
    _stamp_rect(canvas, right_p, top_y, pillar_w, horizon - top_y, vermilion)
    _stamp_rect(canvas, left_p, top_y, 1, horizon - top_y, vermilion_hi)
    _stamp_rect(canvas, right_p, top_y, 1, horizon - top_y, vermilion_hi)

    lintel_h = max(2, pillar_h // 10)
    _stamp_rect(canvas, gx0, top_y, gate_w, lintel_h, dark_cap)
    _stamp_rect(canvas, gx0 + 1, top_y + lintel_h, gate_w - 2, lintel_h, vermilion)
    nuki_y = top_y + max(4, pillar_h // 4)
    _stamp_rect(canvas, gx0 + 2, nuki_y, gate_w - 4, max(1, lintel_h - 1), vermilion)

    # Swaying 1px pixel bamboo stalks.
    for side_x in (int(w * 0.06), int(w * 0.11), int(w * 0.89), int(w * 0.94)):
        for y in range(max(0, horizon - int(h * 0.56)), horizon):
            sway = int(round(np.sin(t * 1.4 + y * 0.08 + side_x) * (1.0 - y / max(1, horizon)) * 2.0))
            bx = max(0, min(w - 2, side_x + sway))
            canvas[y, bx] = (72, 132, 86) if (y % 6) else (36, 72, 50)
            canvas[y, bx + 1] = (44, 88, 60)

    _tile_stone_ground(canvas, horizon, base=(32, 46, 38), dark=(20, 30, 26), highlight=(78, 102, 74))

    # Spirit fireflies (1px glowing gold/lime dots).
    ff_count = max(12, min(42, (w * h) // 480))
    rng = np.random.default_rng(606)
    fx0 = rng.uniform(0, w, size=ff_count)
    fy0 = rng.uniform(0, h, size=ff_count)
    fsp = rng.uniform(2.5, 6.0, size=ff_count)
    fph = rng.uniform(0, 6.28, size=ff_count)
    for i in range(ff_count):
        fx = int((fx0[i] + np.sin(t * 1.8 + fph[i]) * 3.0) % w)
        fy = int((fy0[i] - t * fsp[i]) % h)
        glow = 0.55 + 0.45 * np.sin(t * 4.5 + fph[i])
        canvas[fy, fx] = (255, int(235 * glow + 20), int(110 * glow))

    return canvas


SCENES: Dict[str, SceneMeta] = {
    "sakura": SceneMeta(
        id="sakura",
        name="Sakura Twilight",
        description="Bayer-dithered twilight sky, pixel Mt. Fuji, lanterns & falling petals",
        ground_ratio=0.76,
        render_fn=render_sakura_twilight,
    ),
    "cyber": SceneMeta(
        id="cyber",
        name="Cyber Rain",
        description="16-bit neon skyline, rain streaks, and wet asphalt reflections",
        ground_ratio=0.76,
        render_fn=render_cyber_rain,
    ),
    "rooftop": SceneMeta(
        id="rooftop",
        name="Starry Rooftop",
        description="Twinkling cross-stars, shooting star, moonlit sky & school rooftop",
        ground_ratio=0.76,
        render_fn=render_starry_rooftop,
    ),
    "beach": SceneMeta(
        id="beach",
        name="Sunset Beach",
        description="Retro golden sunset, shimmering ocean waves & sandy pixel shore",
        ground_ratio=0.79,
        render_fn=render_sunset_beach,
    ),
    "shrine": SceneMeta(
        id="shrine",
        name="Shrine Dawn",
        description="Misty pixel torii gate, swaying bamboo & spirit fireflies",
        ground_ratio=0.76,
        render_fn=render_shrine_dawn,
    ),
}

SCENE_ORDER: List[str] = ["sakura", "cyber", "rooftop", "beach", "shrine"]


def render_scene(scene_id: str, height: int, width: int, t: float) -> np.ndarray:
    """Render the named full-bleed animated pixel backdrop to an (H, W, 3) uint8 canvas."""
    meta = SCENES.get(scene_id, SCENES["sakura"])
    return meta.render_fn(height, width, t)
