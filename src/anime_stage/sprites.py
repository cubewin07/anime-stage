"""Procedural 24-bit cel-shaded chibi anime character sprites and compositing helpers."""

from __future__ import annotations

import math
from typing import Dict, Tuple

import numpy as np
from PIL import Image

RGBA = Tuple[int, int, int, int]
RGB = Tuple[int, int, int]

BASE_W = 52
BASE_H = 60

OUTLINE: RGBA = (36, 24, 52, 255)
SKIN: RGBA = (255, 226, 206, 255)
SKIN_SHADE: RGBA = (238, 194, 174, 255)
BLUSH: RGBA = (255, 148, 168, 220)
WHITE: RGBA = (255, 255, 255, 255)


class PixelCanvas:
    """Lightweight RGBA drawing surface for crisp cel-shaded pixel anime sprites."""

    def __init__(self, width: int = BASE_W, height: int = BASE_H) -> None:
        self.w = width
        self.h = height
        self.buf = np.zeros((height, width, 4), dtype=np.uint8)

    def set_px(self, x: int, y: int, col: RGBA) -> None:
        if 0 <= x < self.w and 0 <= y < self.h:
            a = col[3]
            if a == 255:
                self.buf[y, x] = col
            elif a > 0:
                af = a / 255.0
                dst = self.buf[y, x]
                da = dst[3] / 255.0
                out_a = af + da * (1.0 - af)
                if out_a > 1e-5:
                    for c in range(3):
                        self.buf[y, x, c] = int(
                            (col[c] * af + dst[c] * da * (1.0 - af)) / out_a
                        )
                    self.buf[y, x, 3] = int(out_a * 255)

    def rect(self, x0: int, y0: int, w: int, h: int, col: RGBA) -> None:
        x1 = min(self.w, x0 + w)
        y1 = min(self.h, y0 + h)
        x0c = max(0, x0)
        y0c = max(0, y0)
        if x1 > x0c and y1 > y0c:
            if col[3] == 255:
                self.buf[y0c:y1, x0c:x1] = col
            else:
                for y in range(y0c, y1):
                    for x in range(x0c, x1):
                        self.set_px(x, y, col)

    def ellipse(
        self,
        cx: float,
        cy: float,
        rx: float,
        ry: float,
        fill: RGBA,
        outline: RGBA | None = None,
    ) -> None:
        x0 = max(0, int(math.floor(cx - rx - 1)))
        x1 = min(self.w, int(math.ceil(cx + rx + 2)))
        y0 = max(0, int(math.floor(cy - ry - 1)))
        y1 = min(self.h, int(math.ceil(cy + ry + 2)))
        if x1 <= x0 or y1 <= y0:
            return
        yy, xx = np.ogrid[y0:y1, x0:x1]
        norm = ((xx - cx) / max(0.5, rx)) ** 2 + ((yy - cy) / max(0.5, ry)) ** 2
        inside = norm <= 1.0
        if outline is not None:
            border = (norm <= 1.18) & (~inside)
            if outline[3] == 255:
                self.buf[y0:y1, x0:x1][border] = outline
            else:
                ys, xs = np.where(border)
                for dy, dx in zip(ys, xs):
                    self.set_px(x0 + int(dx), y0 + int(dy), outline)
        if fill[3] == 255:
            self.buf[y0:y1, x0:x1][inside] = fill
        elif fill[3] > 0:
            ys, xs = np.where(inside)
            for dy, dx in zip(ys, xs):
                self.set_px(x0 + int(dx), y0 + int(dy), fill)

    def line(self, x0: int, y0: int, x1: int, y1: int, col: RGBA, thickness: int = 1) -> None:
        steps = max(1, int(max(abs(x1 - x0), abs(y1 - y0))))
        for i in range(steps + 1):
            t = i / steps
            x = int(round(x0 + (x1 - x0) * t))
            y = int(round(y0 + (y1 - y0) * t))
            if thickness <= 1:
                self.set_px(x, y, col)
            else:
                r = thickness // 2
                self.rect(x - r, y - r, thickness, thickness, col)


def _darken(col: RGB, factor: float = 0.72) -> RGBA:
    return (int(col[0] * factor), int(col[1] * factor), int(col[2] * factor), 255)


def _lighten(col: RGB, factor: float = 1.25) -> RGBA:
    return (
        min(255, int(col[0] * factor + 28)),
        min(255, int(col[1] * factor + 28)),
        min(255, int(col[2] * factor + 28)),
        255,
    )


def _draw_chibi_head_and_eyes(
    c: PixelCanvas,
    cx: float,
    hy: float,
    hair_rgb: RGB,
    eye_rgb: RGB,
    t: float,
    blink_offset: float = 0.0,
    facing: int = 1,
    spiky: bool = False,
    twintails: bool = False,
) -> None:
    """Draw rounded cel-shaded chibi anime head, hair, blush, and sparkling eyes."""
    hair = (*hair_rgb, 255)
    hair_dark = _darken(hair_rgb, 0.74)
    hair_hi = _lighten(hair_rgb, 1.18)
    sway = math.sin(t * 3.4 + blink_offset) * 1.6

    # Back hair / twin-tails behind head.
    if twintails:
        for side in (-1, 1):
            tx = cx + side * 12.5 + sway * 0.8
            c.ellipse(tx, hy + 4.0, 3.6, 8.5, hair_dark, OUTLINE)
            c.ellipse(tx + side * 0.5, hy + 3.0, 2.2, 6.5, hair)
    else:
        c.ellipse(cx + sway * 0.4, hy + 2.5, 11.5, 10.5, hair_dark, OUTLINE)

    # Rounded anime chibi face.
    c.ellipse(cx, hy + 1.5, 9.6, 8.8, SKIN, OUTLINE)
    # Soft chin/cheek shadow.
    c.rect(int(cx - 6), int(hy + 7), 12, 2, SKIN_SHADE)

    # Rosy anime blush.
    c.rect(int(cx - 7), int(hy + 4), 2, 1, BLUSH)
    c.rect(int(cx + 5), int(hy + 4), 2, 1, BLUSH)

    # Expressive 2-tone anime eyes with periodic blinking.
    blink_phase = (t * 0.85 + blink_offset) % 3.6
    is_blinking = blink_phase > 3.42
    eye_shift = 1 if facing > 0 else -1
    for side in (-1, 1):
        ex = int(round(cx + side * 4.0 + eye_shift * 0.6))
        ey = int(round(hy + 1.0))
        if is_blinking:
            c.rect(ex - 2, ey + 1, 4, 1, OUTLINE)
        else:
            # Upper lash + sclera + iris + sparkle highlight.
            c.rect(ex - 2, ey - 2, 4, 1, OUTLINE)
            c.rect(ex - 2, ey - 1, 4, 4, WHITE)
            c.rect(ex - 1, ey - 1, 3, 4, (*eye_rgb, 255))
            c.rect(ex - 1, ey + 1, 3, 2, _darken(eye_rgb, 0.58))
            c.set_px(ex - 1, ey - 1, WHITE)
            c.set_px(ex + 1, ey + 2, _lighten(eye_rgb, 1.3))

    # Cute small mouth.
    c.rect(int(cx + eye_shift - 1), int(hy + 6), 2, 1, (196, 104, 116, 255))

    # Bangs & glossy hair highlight arc.
    c.ellipse(cx, hy - 5.2, 10.2, 5.4, hair, OUTLINE)
    if spiky:
        for sx in (-8, -3, 2, 7):
            c.line(int(cx + sx), int(hy - 8), int(cx + sx + facing * 2), int(hy - 13), hair, thickness=2)
            c.set_px(int(cx + sx + facing * 2), int(hy - 13), hair_hi)
    else:
        for bx in (-7, -3, 1, 5):
            c.rect(int(cx + bx), int(hy - 4), 3, 3, hair)
            c.set_px(int(cx + bx + 1), int(hy - 1), hair_dark)

    # Anime hair specular sheen.
    c.rect(int(cx - 5), int(hy - 7), 4, 1, hair_hi)
    c.rect(int(cx + 2), int(hy - 7), 3, 1, hair_hi)


def _draw_chibi_body(
    c: PixelCanvas,
    cx: float,
    by: float,
    top_rgb: RGB,
    trim_rgb: RGB,
    skirt_or_pants_rgb: RGB,
    t: float,
    walking: bool,
) -> None:
    """Draw compact anime chibi torso, arms, and animated walking legs."""
    top = (*top_rgb, 255)
    top_dark = _darken(top_rgb, 0.72)
    trim = (*trim_rgb, 255)
    lower = (*skirt_or_pants_rgb, 255)

    stride = math.sin(t * 9.0) * 2.4 if walking else 0.0
    arm_swing = math.sin(t * 9.0) * 1.8 if walking else math.sin(t * 2.6) * 0.6

    # Legs / boots.
    lx = int(round(cx - 3.5 - stride * 0.6))
    rx = int(round(cx + 1.5 + stride * 0.6))
    ly = int(round(by + 12 + max(0.0, -stride * 0.5)))
    ry = int(round(by + 12 + max(0.0, stride * 0.5)))
    c.rect(lx, ly, 3, 5, SKIN)
    c.rect(lx, ly + 3, 3, 3, OUTLINE)
    c.rect(rx, ry, 3, 5, SKIN)
    c.rect(rx, ry + 3, 3, 3, OUTLINE)

    # Lower outfit / skirt / coat flare.
    c.ellipse(cx, by + 10.0, 8.0, 4.5, lower, OUTLINE)

    # Torso.
    c.ellipse(cx, by + 4.5, 6.4, 5.8, top, OUTLINE)
    c.rect(int(cx - 2), int(by + 1), 4, 7, top_dark)
    c.rect(int(cx - 1), int(by + 1), 2, 7, trim)

    # Arms.
    c.ellipse(cx - 7.0, by + 4.5 + arm_swing * 0.6, 2.2, 3.8, top, OUTLINE)
    c.ellipse(cx + 7.0, by + 4.5 - arm_swing * 0.6, 2.2, 3.8, top, OUTLINE)


def _draw_kitsune(t: float, walking: bool, special: float, facing: int) -> np.ndarray:
    c = PixelCanvas()
    bob = math.sin(t * (9.0 if walking else 3.2)) * (1.4 if walking else 0.9)
    cx = BASE_W / 2.0
    hy = 20.0 + bob
    by = 31.0 + bob

    # Multi-segment fluffy fox tail wagging behind.
    wag = math.sin(t * 4.5) * 4.5
    tail_x = cx - facing * 9.0
    for seg in range(4):
        sx = tail_x - facing * seg * 2.8 + wag * (seg / 3.0)
        sy = by + 7.0 - seg * 2.2
        col: RGBA = (255, 245, 238, 255) if seg >= 2 else (246, 132, 76, 255)
        c.ellipse(sx, sy, 3.6 - seg * 0.3, 3.2 - seg * 0.2, col, OUTLINE)

    _draw_chibi_body(c, cx, by, (250, 246, 248), (222, 48, 68), (218, 42, 62), t, walking)
    _draw_chibi_head_and_eyes(c, cx, hy, (255, 232, 236), (228, 64, 108), t, 0.2, facing)

    # Twitching fox ears on top.
    twitch = 1.0 if math.sin(t * 5.2) > 0.88 else 0.0
    for side in (-1, 1):
        ex = int(cx + side * 6.5)
        ey = int(hy - 9.0 + (twitch if side == 1 else 0))
        c.ellipse(ex, ey, 3.0, 4.4, (248, 146, 86, 255), OUTLINE)
        c.ellipse(ex, ey + 0.6, 1.4, 2.3, (255, 206, 214, 255))

    # Orbiting glowing spirit orbs (and sakura petal burst on special).
    orb_count = 6 if special > 0.0 else 3
    for i in range(orb_count):
        ang = t * 2.8 + i * (2.0 * math.pi / orb_count)
        rad = 17.0 + (special * 6.0)
        ox = int(round(cx + math.cos(ang) * rad))
        oy = int(round(by + math.sin(ang) * 7.5 - 3.0))
        col = (255, 165, 210, 245) if i % 2 == 0 else (140, 238, 255, 245)
        c.ellipse(ox, oy, 1.8, 1.8, col)
        c.set_px(ox, oy, WHITE)

    return c.buf


def _draw_neko(t: float, walking: bool, special: float, facing: int) -> np.ndarray:
    c = PixelCanvas()
    vibe = abs(math.sin(t * 5.4)) * -1.8
    cx = BASE_W / 2.0
    hy = 20.0 + vibe
    by = 31.0 + vibe

    # Curving black/neon cat tail.
    for i in range(6):
        ang = t * 4.2 + i * 0.45
        tx = int(round(cx - facing * (7 + i * 2.1)))
        ty = int(round(by + 8 - i * 1.4 + math.sin(ang) * 2.2))
        col: RGBA = (0, 245, 255, 255) if i == 5 else (38, 34, 62, 255)
        c.rect(tx - 1, ty - 1, 2, 2, col)

    _draw_chibi_body(c, cx, by, (46, 48, 86), (0, 238, 255), (255, 68, 168), t, walking)
    _draw_chibi_head_and_eyes(c, cx, hy, (255, 112, 198), (0, 235, 255), t, 1.1, facing, twintails=True)

    # Glowing cyber cat-ear headphones.
    for side in (-1, 1):
        hx = int(cx + side * 9.5)
        c.ellipse(hx, hy + 1.0, 2.2, 3.6, (36, 42, 68, 255), OUTLINE)
        c.rect(hx - 1, int(hy), 2, 2, (0, 245, 255, 255))
        # Cat ear tip on headband.
        ex = int(cx + side * 6.0)
        ey = int(hy - 9.5)
        c.ellipse(ex, ey, 2.6, 3.6, (44, 48, 76, 255), OUTLINE)
        c.set_px(ex, ey, (255, 72, 188, 255))

    # Floating holographic screen & glyphs.
    holo_x = int(cx + facing * 15)
    holo_y = int(by - 2 + math.sin(t * 4.0) * 1.5)
    c.rect(holo_x - 4, holo_y - 3, 9, 6, (0, 225, 255, 145))
    c.rect(holo_x - 3, holo_y - 1, 6, 1, (255, 255, 255, 220))
    c.rect(holo_x - 3, holo_y + 1, 4, 1, (255, 108, 212, 220))

    if special > 0.0:
        r = (1.0 - special) * 20.0 + 6.0
        for a_i in range(12):
            ang = a_i * (2.0 * math.pi / 12.0) + t * 5.0
            c.ellipse(cx + math.cos(ang) * r, by + math.sin(ang) * r * 0.7, 1.4, 1.4, (0, 245, 255, 240))

    return c.buf


def _draw_ronin(t: float, walking: bool, special: float, facing: int) -> np.ndarray:
    c = PixelCanvas()
    bob = math.sin(t * (8.5 if walking else 2.6)) * (1.3 if walking else 0.7)
    cx = BASE_W / 2.0
    hy = 20.0 + bob
    by = 31.0 + bob

    # Flowing multi-segment crimson anime scarf trailing behind.
    for seg in range(9):
        sx = int(round(cx - facing * (4 + seg * 2.2)))
        sy = int(round(by + math.sin(t * 6.5 - seg * 0.55) * (1.2 + seg * 0.35)))
        col: RGBA = (232, 42, 64, 255) if seg % 2 == 0 else (188, 28, 48, 255)
        c.ellipse(sx, sy, 2.2, 1.8, col, OUTLINE if seg < 2 else None)

    _draw_chibi_body(c, cx, by, (40, 48, 86), (242, 188, 72), (30, 34, 58), t, walking)
    _draw_chibi_head_and_eyes(c, cx, hy, (38, 44, 88), (255, 198, 64), t, 2.0, facing, spiky=True)

    # Scarf collar around neck.
    c.rect(int(cx - 6), int(by - 1), 12, 3, (226, 40, 62, 255))

    # Glowing lightning katana held out.
    slash_ang = -0.7 + (special * 2.4 if special > 0 else math.sin(t * 3.0) * 0.08)
    kx0 = int(round(cx + facing * 6))
    ky0 = int(round(by + 5))
    kx1 = int(round(kx0 + facing * math.cos(slash_ang) * 16))
    ky1 = int(round(ky0 + math.sin(slash_ang) * 16))
    c.line(kx0, ky0, kx1, ky1, (170, 238, 255, 255), thickness=2)
    c.line(kx0, ky0, kx1, ky1, WHITE, thickness=1)

    # Crackling lightning sparks around blade.
    spark_n = 7 if special > 0 else 2
    for i in range(spark_n):
        phase = t * 14.0 + i * 1.9
        sx = int(round((kx0 + kx1) * 0.5 + math.cos(phase) * (5 + special * 8)))
        sy = int(round((ky0 + ky1) * 0.5 + math.sin(phase * 1.3) * (5 + special * 8)))
        c.set_px(sx, sy, (110, 230, 255, 255))
        c.set_px(sx + 1, sy, (255, 245, 140, 255))

    return c.buf


def _draw_witch(t: float, walking: bool, special: float, facing: int) -> np.ndarray:
    c = PixelCanvas()
    # Gentle magical float hover.
    hover = math.sin(t * 2.8) * 2.4
    cx = BASE_W / 2.0
    hy = 21.0 + hover
    by = 32.0 + hover

    # Starry cape fluttering at the back.
    cape_sway = math.sin(t * 3.8) * 2.0
    c.ellipse(cx - facing * 3.0 + cape_sway, by + 6.0, 9.5, 8.0, (74, 42, 126, 255), OUTLINE)

    _draw_chibi_body(c, cx, by, (88, 52, 148), (255, 214, 92), (56, 36, 98), t, walking)
    _draw_chibi_head_and_eyes(c, cx, hy, (196, 154, 255), (255, 198, 98), t, 0.7, facing)

    # Oversized tilted anime witch hat with golden band.
    c.ellipse(cx, hy - 7.5, 14.0, 3.0, (54, 34, 96, 255), OUTLINE)
    c.ellipse(cx - 1.0, hy - 11.0, 7.5, 4.5, (64, 40, 114, 255), OUTLINE)
    c.line(int(cx - 2), int(hy - 13), int(cx - 6), int(hy - 18), (64, 40, 114, 255), thickness=3)
    c.rect(int(cx - 7), int(hy - 9), 14, 2, (255, 212, 86, 255))

    # Floating star-wand & twinkling pastel star particles.
    wx = int(cx + facing * 13)
    wy = int(by + 2 + math.sin(t * 4.5) * 1.5)
    c.line(wx - facing * 3, wy + 7, wx, wy, (162, 108, 68, 255), thickness=1)
    c.ellipse(wx, wy - 1, 2.6, 2.6, (255, 232, 102, 255), OUTLINE)

    star_count = 9 if special > 0 else 4
    for i in range(star_count):
        ang = t * 2.4 + i * (2.0 * math.pi / star_count)
        rad = 15.0 + special * 8.0
        sx = int(round(cx + math.cos(ang) * rad))
        sy = int(round(by + math.sin(ang) * 9.0 - 4.0))
        col = (255, 236, 130, 255) if i % 2 == 0 else (188, 152, 255, 255)
        c.set_px(sx, sy, col)
        c.set_px(sx - 1, sy, col)
        c.set_px(sx + 1, sy, col)
        c.set_px(sx, sy - 1, WHITE)
        c.set_px(sx, sy + 1, col)

    return c.buf


def _draw_mecha(t: float, walking: bool, special: float, facing: int) -> np.ndarray:
    c = PixelCanvas()
    hover = math.sin(t * 4.2) * 1.5
    cx = BASE_W / 2.0
    hy = 20.0 + hover
    by = 31.0 + hover

    # Twin glowing thruster flames on backpack.
    flicker = 2.0 + abs(math.sin(t * 22.0)) * 3.5 + special * 3.0
    for side in (-1, 1):
        tx = int(cx + side * 8 - facing * 2)
        c.rect(tx - 1, int(by + 1), 3, 5, (72, 82, 114, 255))
        c.ellipse(tx, by + 7 + flicker * 0.4, 2.0, flicker * 0.7, (0, 218, 255, 230))
        c.ellipse(tx, by + 6 + flicker * 0.25, 1.0, flicker * 0.4, WHITE)

    # Mecha legs & armor torso.
    stride = math.sin(t * 8.0) * 2.0 if walking else 0.0
    c.rect(int(cx - 5 - stride * 0.5), int(by + 12), 4, 6, (56, 86, 186, 255))
    c.rect(int(cx + 1 + stride * 0.5), int(by + 12), 4, 6, (56, 86, 186, 255))
    c.ellipse(cx, by + 6.0, 8.5, 6.8, (236, 242, 252, 255), OUTLINE)
    c.rect(int(cx - 5), int(by + 2), 10, 5, (48, 86, 204, 255))
    c.rect(int(cx - 2), int(by + 3), 4, 3, (232, 54, 72, 255))

    # Shoulder pauldrons.
    c.ellipse(cx - 9.0, by + 3.0, 3.6, 3.2, (232, 54, 72, 255), OUTLINE)
    c.ellipse(cx + 9.0, by + 3.0, 3.6, 3.2, (232, 54, 72, 255), OUTLINE)

    # Helmet + gold V-fin crest + scanning emerald visor.
    c.ellipse(cx, hy, 9.5, 8.0, (242, 246, 255, 255), OUTLINE)
    c.rect(int(cx - 6), int(hy - 1), 12, 4, (22, 32, 52, 255))
    scan_x = int(round(cx + math.sin(t * 4.5) * 4.0))
    c.rect(scan_x - 2, int(hy), 4, 2, (48, 255, 168, 255))
    c.set_px(scan_x, int(hy), WHITE)
    # Gold V-fin.
    c.line(int(cx), int(hy - 7), int(cx - 7), int(hy - 12), (255, 208, 62, 255), thickness=2)
    c.line(int(cx), int(hy - 7), int(cx + 7), int(hy - 12), (255, 208, 62, 255), thickness=2)

    if special > 0.0:
        # Energy shield ring.
        r = 14.0 + (1.0 - special) * 9.0
        for i in range(16):
            ang = i * (2.0 * math.pi / 16.0) + t * 4.0
            c.set_px(int(cx + math.cos(ang) * r), int(by + math.sin(ang) * r * 0.8), (64, 255, 188, 245))

    return c.buf


def _draw_slime(t: float, walking: bool, special: float, facing: int) -> np.ndarray:
    c = PixelCanvas()
    # Squash-and-stretch isekai slime bounce.
    bounce_phase = abs(math.sin(t * (4.8 if walking else 3.2)))
    jump_y = bounce_phase * (9.5 + special * 7.0)
    squash = 1.0 - bounce_phase * 0.16 if bounce_phase < 0.25 else 1.0 + bounce_phase * 0.12

    cx = BASE_W / 2.0 - 2.0
    sy = 46.0 - jump_y
    rx = 12.0 / squash
    ry = 9.2 * squash

    slime_col: RGBA = (66, 212, 255, 225)
    slime_hi: RGBA = (196, 248, 255, 245)
    c.ellipse(cx, sy, rx, ry, slime_col, OUTLINE)
    c.ellipse(cx - 3.5, sy - ry * 0.35, rx * 0.35, ry * 0.24, slime_hi)

    # Big cute sparkling slime eyes + happy cat-like smile.
    eye_shift = facing * 1.2
    blink = ((t * 0.9) % 3.5) > 3.4
    for side in (-1, 1):
        ex = int(round(cx + side * 4.2 + eye_shift))
        ey = int(round(sy - 0.5))
        if blink:
            c.rect(ex - 1, ey, 3, 1, OUTLINE)
        else:
            c.rect(ex - 1, ey - 1, 3, 3, OUTLINE)
            c.set_px(ex - 1, ey - 1, WHITE)
    c.rect(int(cx + eye_shift - 1), int(sy + 3), 2, 1, OUTLINE)

    # Companion floating forest Kodama spirit orbiting playfully!
    kx = cx + 15.5 + math.sin(t * 2.5) * 2.2
    ky = 22.0 + math.cos(t * 3.1) * 3.0
    c.ellipse(kx, ky + 6.5, 4.0, 4.8, (238, 248, 232, 240), OUTLINE)
    c.ellipse(kx, ky, 5.4, 5.0, (246, 252, 242, 248), OUTLINE)
    # Tilted Kodama eyes + round mouth.
    c.rect(int(kx - 3), int(ky - 1), 2, 2, OUTLINE)
    c.rect(int(kx + 1), int(ky), 2, 2, OUTLINE)
    c.rect(int(kx - 1), int(ky + 2), 2, 2, OUTLINE)

    # Warm forest fireflies.
    for i in range(4 if special == 0 else 8):
        ang = t * 2.2 + i * 1.4
        fx = int(round(cx + 4 + math.cos(ang) * 18))
        fy = int(round(32 + math.sin(ang * 1.4) * 14))
        c.set_px(fx, fy, (218, 255, 132, 245))

    return c.buf


BUILTIN_DRAWERS: Dict[str, object] = {
    "kitsune": _draw_kitsune,
    "neko": _draw_neko,
    "ronin": _draw_ronin,
    "witch": _draw_witch,
    "mecha": _draw_mecha,
    "slime": _draw_slime,
}


def render_builtin_sprite(
    char_id: str,
    target_h: int,
    t: float,
    walking: bool = False,
    special: float = 0.0,
    facing: int = 1,
) -> np.ndarray:
    """Render a built-in anime character RGBA sprite scaled cleanly to target_h."""
    drawer = BUILTIN_DRAWERS.get(char_id, _draw_kitsune)
    raw = drawer(t, walking, special, facing)
    target_h = max(12, int(target_h))
    target_w = max(10, int(round(target_h * (BASE_W / BASE_H))))
    if target_h == BASE_H and target_w == BASE_W:
        return raw
    img = Image.fromarray(raw, mode="RGBA")
    scaled = img.resize((target_w, target_h), Image.Resampling.NEAREST)
    return np.asarray(scaled, dtype=np.uint8)


def scale_rgba_to_height(frame_rgba: np.ndarray, target_h: int, flip_x: bool = False) -> np.ndarray:
    """Resize a custom RGBA frame preserving aspect ratio to target_h."""
    src_h, src_w = frame_rgba.shape[:2]
    target_h = max(8, int(target_h))
    target_w = max(8, int(round(target_h * (src_w / max(1, src_h)))))
    arr = frame_rgba[:, ::-1] if flip_x else frame_rgba
    img = Image.fromarray(arr, mode="RGBA")
    resampling = Image.Resampling.BILINEAR if src_h > 64 else Image.Resampling.NEAREST
    return np.asarray(img.resize((target_w, target_h), resampling), dtype=np.uint8)


def cover_crop_resize(frame: np.ndarray, target_w: int, target_h: int) -> np.ndarray:
    """Resize and center-crop an RGB/RGBA frame to fill 100% of (target_h, target_w)."""
    src_h, src_w = frame.shape[:2]
    target_w = max(1, int(target_w))
    target_h = max(1, int(target_h))

    scale = max(target_w / max(1, src_w), target_h / max(1, src_h))
    scaled_w = max(target_w, int(math.ceil(src_w * scale)))
    scaled_h = max(target_h, int(math.ceil(src_h * scale)))

    mode = "RGBA" if frame.shape[2] == 4 else "RGB"
    img = Image.fromarray(frame, mode=mode).resize((scaled_w, scaled_h), Image.Resampling.BILINEAR)
    x0 = (scaled_w - target_w) // 2
    y0 = (scaled_h - target_h) // 2
    cropped = img.crop((x0, y0, x0 + target_w, y0 + target_h))
    arr = np.asarray(cropped, dtype=np.uint8)
    if mode == "RGBA":
        # Composite transparent areas over a rich dark-indigo anime backdrop.
        alpha = arr[:, :, 3:4].astype(np.float32) / 255.0
        bg = np.array([22, 20, 44], dtype=np.float32)
        rgb = arr[:, :, :3].astype(np.float32) * alpha + bg * (1.0 - alpha)
        return np.clip(rgb, 0, 255).astype(np.uint8)
    return arr


def alpha_blit(canvas_rgb: np.ndarray, sprite_rgba: np.ndarray, x: int, y: int) -> None:
    """Alpha-blend an RGBA sprite onto an RGB canvas with safe boundary clipping."""
    ch, cw, _ = canvas_rgb.shape
    sh, sw, _ = sprite_rgba.shape

    x0 = max(0, x)
    y0 = max(0, y)
    x1 = min(cw, x + sw)
    y1 = min(ch, y + sh)
    if x1 <= x0 or y1 <= y0:
        return

    sx0 = x0 - x
    sy0 = y0 - y
    sx1 = sx0 + (x1 - x0)
    sy1 = sy0 + (y1 - y0)

    patch = sprite_rgba[sy0:sy1, sx0:sx1]
    alpha = patch[:, :, 3:4].astype(np.float32) / 255.0
    dst = canvas_rgb[y0:y1, x0:x1].astype(np.float32)
    src = patch[:, :, :3].astype(np.float32)
    blended = src * alpha + dst * (1.0 - alpha)
    canvas_rgb[y0:y1, x0:x1] = np.clip(blended, 0, 255).astype(np.uint8)


_EMOTE_GLYPHS = {
    "heart": (
        (255, 92, 148, 255),
        [
            ".XX.XX.",
            "XXXXXXX",
            "XXXXXXX",
            ".XXXXX.",
            "..XXX..",
            "...X...",
        ],
    ),
    "note": (
        (110, 236, 255, 255),
        [
            "...XXXX",
            "...X..X",
            "...X..X",
            ".XXX.XX",
            "XXXX.XX",
            ".XX....",
        ],
    ),
    "sparkle": (
        (255, 232, 110, 255),
        [
            "...X...",
            "...X...",
            ".XXXXX.",
            "...X...",
            "...X...",
        ],
    ),
}


def draw_emote(canvas_rgb: np.ndarray, kind: str, cx: int, cy: int, scale: int = 1) -> None:
    """Render a crisp pixel-art anime emote above an interacting character."""
    col, pattern = _EMOTE_GLYPHS.get(kind, _EMOTE_GLYPHS["sparkle"])
    scale = max(1, scale)
    gh = len(pattern)
    gw = len(pattern[0])
    sprite = np.zeros((gh * scale, gw * scale, 4), dtype=np.uint8)
    for ry, row in enumerate(pattern):
        for rx, ch in enumerate(row):
            if ch == "X":
                sprite[ry * scale : (ry + 1) * scale, rx * scale : (rx + 1) * scale] = col
    alpha_blit(canvas_rgb, sprite, cx - (gw * scale) // 2, cy - (gh * scale) // 2)
