"""Procedural 24-bit cel-shaded chibi anime character sprites (64x72) & compositing."""

from __future__ import annotations

import math
from typing import Dict, Optional, Tuple

import numpy as np
from PIL import Image

RGBA = Tuple[int, int, int, int]
RGB = Tuple[int, int, int]

BASE_W = 64
BASE_H = 72

ACTIONS: Tuple[str, ...] = (
    "idle",
    "walk",
    "jump",
    "dash",
    "dance",
    "sleep",
    "wave",
    "signature",
    "special",
)

OUTLINE: RGBA = (32, 22, 48, 255)
SKIN: RGBA = (255, 226, 206, 255)
SKIN_SHADE: RGBA = (236, 190, 170, 255)
BLUSH: RGBA = (255, 142, 168, 225)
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
        outline: Optional[RGBA] = None,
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


def _expression_for_action(action: str) -> str:
    if action in ("dance", "wave", "jump"):
        return "happy"
    if action == "special":
        return "excited"
    if action in ("dash", "signature"):
        return "focused"
    if action == "sleep":
        return "sleepy"
    return "normal"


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
    expression: str = "normal",
    dash_lean: float = 0.0,
) -> None:
    """Draw rounded 64x72 cel-shaded chibi anime head, hair locks, and expressive eyes."""
    hair = (*hair_rgb, 255)
    hair_dark = _darken(hair_rgb, 0.72)
    hair_hi = _lighten(hair_rgb, 1.20)
    sway = math.sin(t * 3.8 + blink_offset) * 1.9 - facing * dash_lean * 3.5

    # Back hair / twin-tails streaming with motion.
    if twintails:
        for side in (-1, 1):
            tx = cx + side * 14.5 + sway * 0.9
            c.ellipse(tx, hy + 5.0, 4.2, 10.0, hair_dark, OUTLINE)
            c.ellipse(tx + side * 0.6, hy + 4.0, 2.6, 7.8, hair)
    else:
        c.ellipse(cx + sway * 0.55, hy + 3.0, 13.5, 12.2, hair_dark, OUTLINE)

    # Rounded anime chibi face.
    c.ellipse(cx, hy + 1.8, 11.2, 10.2, SKIN, OUTLINE)
    c.rect(int(cx - 7), int(hy + 8), 14, 2, SKIN_SHADE)

    # Rosy anime blush (stronger when happy/excited).
    blush_w = 3 if expression in ("happy", "excited") else 2
    c.rect(int(cx - 8), int(hy + 5), blush_w, 1, BLUSH)
    c.rect(int(cx + 6), int(hy + 5), blush_w, 1, BLUSH)

    # Expressive anime eyes.
    blink_phase = (t * 0.85 + blink_offset) % 3.6
    is_blinking = blink_phase > 3.44
    eye_shift = 1 if facing > 0 else -1

    for side in (-1, 1):
        ex = int(round(cx + side * 4.6 + eye_shift * 0.7))
        ey = int(round(hy + 1.2))
        if expression == "sleepy":
            # Soft closed sleepy curve.
            c.rect(ex - 2, ey + 1, 5, 1, OUTLINE)
            c.set_px(ex - 2, ey, OUTLINE)
            c.set_px(ex + 2, ey, OUTLINE)
        elif expression == "happy" or (is_blinking and expression == "normal"):
            if expression == "happy":
                # Cheerful ^ ^ anime arc eyes.
                c.rect(ex - 2, ey + 1, 1, 1, OUTLINE)
                c.rect(ex - 1, ey, 3, 1, OUTLINE)
                c.rect(ex + 2, ey + 1, 1, 1, OUTLINE)
            else:
                c.rect(ex - 2, ey + 1, 5, 1, OUTLINE)
        else:
            # Large 2-tone anime eyes with upper lash, iris, sparkle, and brow.
            if expression == "focused":
                brow_y = ey - 3 if side != eye_shift else ey - 2
                c.rect(ex - 2, brow_y, 4, 1, OUTLINE)
            c.rect(ex - 2, ey - 2, 5, 1, OUTLINE)
            c.rect(ex - 2, ey - 1, 5, 5, WHITE)
            c.rect(ex - 1, ey - 1, 3, 5, (*eye_rgb, 255))
            c.rect(ex - 1, ey + 2, 3, 2, _darken(eye_rgb, 0.56))
            c.set_px(ex - 1, ey - 1, WHITE)
            c.set_px(ex + 1, ey + 2, _lighten(eye_rgb, 1.32))
            if expression == "excited":
                c.set_px(ex + 1, ey, WHITE)
                c.set_px(ex, ey + 1, WHITE)

    # Expressive anime mouth.
    mx = int(cx + eye_shift)
    my = int(hy + 7)
    if expression in ("happy", "excited"):
        c.rect(mx - 2, my, 4, 1, OUTLINE)
        c.rect(mx - 1, my + 1, 2, 1, (242, 112, 134, 255))
    elif expression == "sleepy":
        c.rect(mx, my, 2, 2, (214, 126, 138, 255))
    elif expression == "focused":
        c.rect(mx - 1, my, 3, 1, OUTLINE)
    else:
        c.rect(mx - 1, my, 2, 1, (196, 104, 116, 255))

    # Bangs, framing side-locks, & glossy anime highlight ribbon.
    c.ellipse(cx, hy - 6.0, 12.0, 6.2, hair, OUTLINE)
    # Framing side hair locks.
    c.rect(int(cx - 11), int(hy - 2), 3, 9, hair_dark)
    c.rect(int(cx + 8), int(hy - 2), 3, 9, hair_dark)

    if spiky:
        for sx in (-9, -4, 1, 6):
            c.line(int(cx + sx), int(hy - 9), int(cx + sx + facing * 2), int(hy - 15), hair, thickness=2)
            c.set_px(int(cx + sx + facing * 2), int(hy - 15), hair_hi)
    else:
        for bx in (-8, -4, 0, 4):
            c.rect(int(cx + bx), int(hy - 5), 3, 4, hair)
            c.set_px(int(cx + bx + 1), int(hy - 1), hair_dark)

    # Glossy hair specular highlight ribbon.
    c.rect(int(cx - 6), int(hy - 8), 5, 1, hair_hi)
    c.rect(int(cx + 2), int(hy - 8), 3, 1, hair_hi)


def _draw_chibi_body(
    c: PixelCanvas,
    cx: float,
    by: float,
    top_rgb: RGB,
    trim_rgb: RGB,
    lower_rgb: RGB,
    t: float,
    action: str,
    facing: int = 1,
) -> None:
    """Draw articulated anime chibi torso, arms, and action-specific leg poses."""
    top = (*top_rgb, 255)
    top_dark = _darken(top_rgb, 0.72)
    trim = (*trim_rgb, 255)
    lower = (*lower_rgb, 255)

    if action == "sleep":
        # Curled cozy seated pose near ground.
        c.ellipse(cx, by + 10.0, 9.5, 5.2, lower, OUTLINE)
        c.ellipse(cx, by + 5.0, 7.2, 5.4, top, OUTLINE)
        c.rect(int(cx - 2), int(by + 2), 4, 6, trim)
        c.ellipse(cx - 5.5, by + 7.0, 2.5, 3.0, top, OUTLINE)
        c.ellipse(cx + 5.5, by + 7.0, 2.5, 3.0, top, OUTLINE)
        return

    stride = math.sin(t * 10.0) * 3.0 if action == "walk" else 0.0
    if action == "jump":
        # Tucked/split airborne legs.
        c.rect(int(cx - 5), int(by + 13), 3, 5, SKIN)
        c.rect(int(cx - 5), int(by + 16), 3, 3, OUTLINE)
        c.rect(int(cx + 2), int(by + 11), 3, 5, SKIN)
        c.rect(int(cx + 2), int(by + 14), 3, 3, OUTLINE)
    elif action == "dash":
        # Trailing/leading sprint stride.
        c.rect(int(cx - facing * 6 - 1), int(by + 13), 3, 5, SKIN)
        c.rect(int(cx - facing * 6 - 1), int(by + 16), 3, 3, OUTLINE)
        c.rect(int(cx + facing * 3 - 1), int(by + 12), 3, 5, SKIN)
        c.rect(int(cx + facing * 3 - 1), int(by + 15), 3, 3, OUTLINE)
    elif action == "dance":
        step = math.sin(t * 7.5) * 2.2
        c.rect(int(cx - 4 - step * 0.4), int(by + 13 + max(0.0, step)), 3, 5, SKIN)
        c.rect(int(cx - 4 - step * 0.4), int(by + 16 + max(0.0, step)), 3, 3, OUTLINE)
        c.rect(int(cx + 1 + step * 0.4), int(by + 13 + max(0.0, -step)), 3, 5, SKIN)
        c.rect(int(cx + 1 + step * 0.4), int(by + 16 + max(0.0, -step)), 3, 3, OUTLINE)
    else:
        lx = int(round(cx - 4.0 - stride * 0.6))
        rx = int(round(cx + 1.5 + stride * 0.6))
        ly = int(round(by + 13 + max(0.0, -stride * 0.5)))
        ry = int(round(by + 13 + max(0.0, stride * 0.5)))
        c.rect(lx, ly, 3, 6, SKIN)
        c.rect(lx, ly + 4, 3, 3, OUTLINE)
        c.rect(rx, ry, 3, 6, SKIN)
        c.rect(rx, ry + 4, 3, 3, OUTLINE)

    # Lower outfit / skirt / coat flare.
    c.ellipse(cx, by + 11.2, 9.2, 5.2, lower, OUTLINE)

    # Torso.
    c.ellipse(cx, by + 5.0, 7.4, 6.4, top, OUTLINE)
    c.rect(int(cx - 2), int(by + 1), 4, 8, top_dark)
    c.rect(int(cx - 1), int(by + 1), 2, 8, trim)

    # Articulated arms per action!
    if action in ("jump", "special"):
        c.line(int(cx - 6), int(by + 3), int(cx - 12), int(by - 5), top, thickness=3)
        c.line(int(cx + 6), int(by + 3), int(cx + 12), int(by - 5), top, thickness=3)
    elif action == "wave":
        wave_y = int(round(by - 6 + math.sin(t * 10.0) * 3.0))
        c.ellipse(cx - 8.2, by + 5.5, 2.4, 4.2, top, OUTLINE)
        c.line(int(cx + 6), int(by + 3), int(cx + 12), wave_y, top, thickness=3)
        c.ellipse(cx + 12, wave_y, 2.0, 2.0, SKIN, OUTLINE)
    elif action == "dance":
        l_arm = math.sin(t * 7.5) * 5.0
        c.line(int(cx - 6), int(by + 3), int(cx - 12), int(by - 1 + l_arm), top, thickness=3)
        c.line(int(cx + 6), int(by + 3), int(cx + 12), int(by - 1 - l_arm), top, thickness=3)
    elif action == "dash":
        # Naruto-style arms swept back!
        c.line(int(cx - facing * 4), int(by + 4), int(cx - facing * 13), int(by + 8), top, thickness=3)
        c.line(int(cx + facing * 3), int(by + 5), int(cx - facing * 9), int(by + 10), top, thickness=3)
    else:
        swing = math.sin(t * 10.0) * 2.0 if action == "walk" else math.sin(t * 2.8) * 0.6
        c.ellipse(cx - 8.2, by + 5.2 + swing * 0.6, 2.5, 4.4, top, OUTLINE)
        c.ellipse(cx + 8.2, by + 5.2 - swing * 0.6, 2.5, 4.4, top, OUTLINE)


def _pose_offsets(t: float, action: str, facing: int) -> Tuple[float, float, float]:
    """Return (cx_shift, body_y_shift, dash_lean) for the requested action."""
    if action == "sleep":
        return 0.0, 9.0, 0.0
    if action == "dash":
        return facing * 3.5, 1.5, 1.0
    if action == "dance":
        return math.sin(t * 7.5) * 2.4, abs(math.sin(t * 7.5)) * -2.6, 0.0
    if action == "jump":
        return 0.0, -2.5, 0.0
    if action == "walk":
        return 0.0, math.sin(t * 10.0) * 1.4, 0.0
    if action == "signature":
        return math.sin(t * 5.0) * 1.5, math.sin(t * 4.0) * 1.8, 0.2
    if action == "special":
        return 0.0, math.sin(t * 6.0) * 2.0 - 2.0, 0.3
    return 0.0, math.sin(t * 3.2) * 1.0, 0.0


def _draw_kitsune(
    t: float, action: str, special: float, facing: int, action_progress: float
) -> np.ndarray:
    c = PixelCanvas()
    dx, dy, lean = _pose_offsets(t, action, facing)
    cx = BASE_W / 2.0 + dx
    hy = 23.0 + dy
    by = 36.0 + dy
    expr = _expression_for_action(action)

    # Multi-segment fluffy fox tail wagging dynamically.
    wag_spd = 7.5 if action in ("dance", "signature", "special") else 4.5
    wag = math.sin(t * wag_spd) * (6.0 if action != "sleep" else 1.5)
    tail_x = cx - facing * (10.5 + lean * 4.0)
    for seg in range(5):
        sx = tail_x - facing * seg * 3.0 + wag * (seg / 4.0)
        sy = by + 9.0 - seg * (1.2 if action == "dash" else 2.5)
        col: RGBA = (255, 245, 238, 255) if seg >= 3 else (246, 132, 76, 255)
        c.ellipse(sx, sy, 4.0 - seg * 0.3, 3.6 - seg * 0.2, col, OUTLINE)

    _draw_chibi_body(c, cx, by, (250, 246, 248), (222, 48, 68), (218, 42, 62), t, action, facing)
    _draw_chibi_head_and_eyes(
        c, cx, hy, (255, 232, 236), (228, 64, 108), t, 0.2, facing, expression=expr, dash_lean=lean
    )

    # Twitching fox ears.
    twitch = 1.2 if math.sin(t * 5.2) > 0.86 else 0.0
    for side in (-1, 1):
        ex = int(cx + side * 7.5)
        ey = int(hy - 10.5 + (twitch if side == 1 else 0))
        c.ellipse(ex, ey, 3.4, 5.0, (248, 146, 86, 255), OUTLINE)
        c.ellipse(ex, ey + 0.8, 1.6, 2.6, (255, 206, 214, 255))

    # Signature / Special: dual glowing shrine fans + spiraling foxfire ring.
    if action in ("signature", "special"):
        for side in (-1, 1):
            fx = int(round(cx + side * (14 + math.sin(t * 6.0) * 2.0)))
            fy = int(round(by + 1 + math.cos(t * 6.0 + side) * 3.0))
            c.ellipse(fx, fy, 4.2, 3.2, (255, 198, 224, 255), OUTLINE)
            c.rect(fx - 2, fy, 4, 1, (226, 48, 72, 255))

    orb_count = 7 if (action in ("signature", "special") or special > 0.0) else (3 if action != "sleep" else 0)
    for i in range(orb_count):
        ang = t * 3.4 + i * (2.0 * math.pi / max(1, orb_count))
        rad = 21.0 + (special * 6.0)
        ox = int(round(cx + math.cos(ang) * rad))
        oy = int(round(by + math.sin(ang) * 9.0 - 4.0))
        col = (255, 165, 210, 245) if i % 2 == 0 else (140, 238, 255, 245)
        c.ellipse(ox, oy, 2.0, 2.0, col)
        c.set_px(ox, oy, WHITE)

    return c.buf


def _draw_neko(
    t: float, action: str, special: float, facing: int, action_progress: float
) -> np.ndarray:
    c = PixelCanvas()
    dx, dy, lean = _pose_offsets(t, action, facing)
    vibe = abs(math.sin(t * 5.8)) * -1.8 if action in ("idle", "dance", "signature") else 0.0
    cx = BASE_W / 2.0 + dx
    hy = 23.0 + dy + vibe
    by = 36.0 + dy + vibe
    expr = _expression_for_action(action)

    # Curving neon-tipped cat tail.
    for i in range(7):
        ang = t * 4.8 + i * 0.45
        tx = int(round(cx - facing * (8 + i * 2.3)))
        ty = int(round(by + 10 - i * 1.4 + math.sin(ang) * 2.4))
        col: RGBA = (0, 245, 255, 255) if i == 6 else (38, 34, 62, 255)
        c.rect(tx - 1, ty - 1, 2, 2, col)

    _draw_chibi_body(c, cx, by, (46, 48, 86), (0, 238, 255), (255, 68, 168), t, action, facing)
    _draw_chibi_head_and_eyes(
        c, cx, hy, (255, 112, 198), (0, 235, 255), t, 1.1, facing, twintails=True, expression=expr, dash_lean=lean
    )

    # Glowing cyber cat-ear headphones.
    for side in (-1, 1):
        hx = int(cx + side * 11.2)
        c.ellipse(hx, hy + 1.5, 2.6, 4.2, (36, 42, 68, 255), OUTLINE)
        c.rect(hx - 1, int(hy), 2, 3, (0, 245, 255, 255))
        ex = int(cx + side * 7.2)
        ey = int(hy - 11.0)
        c.ellipse(ex, ey, 3.0, 4.2, (44, 48, 76, 255), OUTLINE)
        c.set_px(ex, ey, (255, 72, 188, 255))

    # Holographic DJ keyboards / screens in signature & special (single screen in idle).
    if action != "sleep":
        screens = (-1, 1) if action in ("signature", "special", "dance") else (facing,)
        for s in screens:
            holo_x = int(cx + s * 17)
            holo_y = int(by - 1 + math.sin(t * 5.0 + s) * 2.0)
            c.rect(holo_x - 5, holo_y - 3, 10, 6, (0, 225, 255, 160))
            c.rect(holo_x - 4, holo_y - 1, 7, 1, WHITE)
            c.rect(holo_x - 4, holo_y + 1, 5, 1, (255, 108, 212, 230))

    if special > 0.0 or action == "signature":
        r = 16.0 + math.sin(t * 8.0) * 4.0
        for a_i in range(10):
            ang = a_i * (2.0 * math.pi / 10.0) + t * 5.0
            c.ellipse(cx + math.cos(ang) * r, by + math.sin(ang) * r * 0.7, 1.5, 1.5, (0, 245, 255, 240))

    return c.buf


def _draw_ronin(
    t: float, action: str, special: float, facing: int, action_progress: float
) -> np.ndarray:
    c = PixelCanvas()
    dx, dy, lean = _pose_offsets(t, action, facing)
    # Iaijutsu crouch during signature!
    crouch = 4.0 if action == "signature" else 0.0
    cx = BASE_W / 2.0 + dx
    hy = 23.0 + dy + crouch
    by = 36.0 + dy + crouch
    expr = _expression_for_action(action)

    # Flowing multi-segment crimson scarf (extra wild in dash/signature/special).
    scarf_len = 12 if action in ("dash", "signature", "special") else 9
    for seg in range(scarf_len):
        sx = int(round(cx - facing * (4 + seg * 2.3)))
        sy = int(round(by + math.sin(t * 8.5 - seg * 0.55) * (1.2 + seg * (0.45 if action != "sleep" else 0.1))))
        col: RGBA = (232, 42, 64, 255) if seg % 2 == 0 else (188, 28, 48, 255)
        c.ellipse(sx, sy, 2.4, 2.0, col, OUTLINE if seg < 2 else None)

    _draw_chibi_body(c, cx, by, (40, 48, 86), (242, 188, 72), (30, 34, 58), t, action, facing)
    _draw_chibi_head_and_eyes(
        c, cx, hy, (38, 44, 88), (255, 198, 64), t, 2.0, facing, spiky=True, expression=expr, dash_lean=lean
    )

    # Crimson scarf collar.
    c.rect(int(cx - 7), int(by - 1), 14, 3, (226, 40, 62, 255))

    # Glowing lightning katana with wide slash arc on signature/special!
    if action != "sleep":
        if action in ("signature", "special"):
            slash_ang = -1.3 + math.sin(t * 14.0) * 1.4
        else:
            slash_ang = -0.7 + math.sin(t * 3.0) * 0.08
        kx0 = int(round(cx + facing * 7))
        ky0 = int(round(by + 5))
        kx1 = int(round(kx0 + facing * math.cos(slash_ang) * 20))
        ky1 = int(round(ky0 + math.sin(slash_ang) * 20))
        c.line(kx0, ky0, kx1, ky1, (140, 238, 255, 255), thickness=3)
        c.line(kx0, ky0, kx1, ky1, WHITE, thickness=1)

        if action in ("signature", "special"):
            # Eye-glint anime flare!
            gx = int(cx + facing * 5)
            gy = int(hy + 1)
            c.line(gx - 4, gy, gx + 4, gy, (255, 245, 160, 255), thickness=1)
            c.line(gx, gy - 3, gx, gy + 3, WHITE, thickness=1)

    return c.buf


def _draw_witch(
    t: float, action: str, special: float, facing: int, action_progress: float
) -> np.ndarray:
    c = PixelCanvas()
    dx, dy, lean = _pose_offsets(t, action, facing)
    hover = math.sin(t * 3.0) * 2.6 if action != "sleep" else 0.0
    cx = BASE_W / 2.0 + dx
    hy = 24.0 + dy + hover
    by = 37.0 + dy + hover
    expr = _expression_for_action(action)

    # Fluttering starry cape.
    cape_sway = math.sin(t * 4.0) * 2.5
    c.ellipse(cx - facing * 3.5 + cape_sway, by + 7.0, 11.2, 9.5, (74, 42, 126, 255), OUTLINE)

    _draw_chibi_body(c, cx, by, (88, 52, 148), (255, 214, 92), (56, 36, 98), t, action, facing)
    _draw_chibi_head_and_eyes(
        c, cx, hy, (196, 154, 255), (255, 198, 98), t, 0.7, facing, expression=expr, dash_lean=lean
    )

    # Oversized tilted anime witch hat with gold band.
    c.ellipse(cx, hy - 8.5, 16.0, 3.4, (54, 34, 96, 255), OUTLINE)
    c.ellipse(cx - 1.0, hy - 12.5, 8.6, 5.2, (64, 40, 114, 255), OUTLINE)
    c.line(int(cx - 2), int(hy - 15), int(cx - 7), int(hy - 21), (64, 40, 114, 255), thickness=3)
    c.rect(int(cx - 8), int(hy - 10), 16, 2, (255, 212, 86, 255))

    # Star wand raised high during signature/special!
    if action != "sleep":
        wand_lift = -9 if action in ("signature", "special") else 0
        wx = int(cx + facing * 15)
        wy = int(by + 2 + wand_lift + math.sin(t * 4.8) * 1.5)
        c.line(wx - facing * 4, wy + 8, wx, wy, (162, 108, 68, 255), thickness=1)
        c.ellipse(wx, wy - 1, 3.0, 3.0, (255, 232, 102, 255), OUTLINE)

    star_count = 10 if action in ("signature", "special") else (4 if action != "sleep" else 0)
    for i in range(star_count):
        ang = t * 2.8 + i * (2.0 * math.pi / max(1, star_count))
        rad = 18.0 + special * 7.0
        sx = int(round(cx + math.cos(ang) * rad))
        sy = int(round(by + math.sin(ang) * 11.0 - 4.0))
        col = (255, 236, 130, 255) if i % 2 == 0 else (188, 152, 255, 255)
        c.set_px(sx, sy, col)
        c.set_px(sx - 1, sy, col)
        c.set_px(sx + 1, sy, col)
        c.set_px(sx, sy - 1, WHITE)
        c.set_px(sx, sy + 1, col)

    return c.buf


def _draw_mecha(
    t: float, action: str, special: float, facing: int, action_progress: float
) -> np.ndarray:
    c = PixelCanvas()
    dx, dy, _ = _pose_offsets(t, action, facing)
    hover = math.sin(t * 4.5) * 1.6 if action != "sleep" else 0.0
    cx = BASE_W / 2.0 + dx
    hy = 23.0 + dy + hover
    by = 36.0 + dy + hover

    # Twin plasma thrusters (power-down during sleep, full blast on dash/signature/special).
    if action != "sleep":
        boost = 4.5 if action in ("dash", "signature", "special") else 0.0
        flicker = 2.5 + abs(math.sin(t * 24.0)) * 4.0 + boost + special * 3.0
        for side in (-1, 1):
            tx = int(cx + side * 9 - facing * 2)
            c.rect(tx - 1, int(by + 1), 3, 6, (72, 82, 114, 255))
            c.ellipse(tx, by + 8 + flicker * 0.45, 2.4, flicker * 0.75, (0, 224, 255, 235))
            c.ellipse(tx, by + 7 + flicker * 0.25, 1.2, flicker * 0.45, WHITE)

    # Legs & armored torso.
    stride = math.sin(t * 9.0) * 2.4 if action == "walk" else 0.0
    c.rect(int(cx - 6 - stride * 0.5), int(by + 14), 4, 7, (56, 86, 186, 255))
    c.rect(int(cx + 2 + stride * 0.5), int(by + 14), 4, 7, (56, 86, 186, 255))
    c.ellipse(cx, by + 7.0, 9.8, 7.6, (236, 242, 252, 255), OUTLINE)
    c.rect(int(cx - 6), int(by + 2), 12, 6, (48, 86, 204, 255))
    c.rect(int(cx - 2), int(by + 3), 4, 4, (232, 54, 72, 255))

    # Shoulder pauldrons.
    c.ellipse(cx - 10.5, by + 3.5, 4.0, 3.6, (232, 54, 72, 255), OUTLINE)
    c.ellipse(cx + 10.5, by + 3.5, 4.0, 3.6, (232, 54, 72, 255), OUTLINE)

    # Helmet + gold V-fin + emerald scanning visor (dimmed in sleep).
    c.ellipse(cx, hy, 11.0, 9.2, (242, 246, 255, 255), OUTLINE)
    c.rect(int(cx - 7), int(hy - 1), 14, 4, (22, 32, 52, 255))
    if action == "sleep":
        c.rect(int(cx - 4), int(hy + 1), 8, 1, (38, 118, 86, 255))
    else:
        scan_x = int(round(cx + math.sin(t * 5.0) * 4.5))
        c.rect(scan_x - 2, int(hy), 5, 2, (48, 255, 168, 255))
        c.set_px(scan_x, int(hy), WHITE)
        if action in ("signature", "special"):
            # Scanning laser beam forward!
            c.line(scan_x, int(hy + 1), scan_x + facing * 14, int(hy + 4), (72, 255, 198, 210), thickness=2)

    c.line(int(cx), int(hy - 8), int(cx - 8), int(hy - 14), (255, 208, 62, 255), thickness=2)
    c.line(int(cx), int(hy - 8), int(cx + 8), int(hy - 14), (255, 208, 62, 255), thickness=2)

    if special > 0.0 or action == "signature":
        r = 18.0 + math.sin(t * 6.0) * 2.5
        for i in range(12):
            ang = i * (2.0 * math.pi / 12.0) + t * 3.5
            c.set_px(int(cx + math.cos(ang) * r), int(by + math.sin(ang) * r * 0.85), (64, 255, 188, 245))

    return c.buf


def _draw_slime(
    t: float, action: str, special: float, facing: int, action_progress: float
) -> np.ndarray:
    c = PixelCanvas()
    cx = BASE_W / 2.0 - 2.0

    if action == "sleep":
        # Cozy flattened jelly puddle with Kodama perched calmly on top!
        sy = 57.0
        rx, ry = 16.0, 6.2
        c.ellipse(cx, sy, rx, ry, (66, 212, 255, 225), OUTLINE)
        c.ellipse(cx - 4.0, sy - 2.0, 5.0, 1.5, (196, 248, 255, 240))
        for side in (-1, 1):
            ex = int(round(cx + side * 4.5 + facing))
            c.rect(ex - 1, int(sy), 3, 1, OUTLINE)
        kx, ky = cx + 1.0, sy - 11.0
        c.ellipse(kx, ky + 5.5, 4.2, 4.5, (238, 248, 232, 245), OUTLINE)
        c.ellipse(kx, ky, 5.5, 5.0, (246, 252, 242, 250), OUTLINE)
        c.rect(int(kx - 3), int(ky), 2, 1, OUTLINE)
        c.rect(int(kx + 1), int(ky), 2, 1, OUTLINE)
        return c.buf

    bounce_spd = (
        9.0
        if action == "dash"
        else (7.0 if action in ("dance", "signature", "special") else (5.2 if action == "walk" else 3.4))
    )
    bounce_phase = abs(math.sin(t * bounce_spd))
    jump_y = bounce_phase * (11.0 if action in ("dance", "signature", "special") else 7.5)
    squash = 1.0 - bounce_phase * 0.16 if bounce_phase < 0.25 else 1.0 + bounce_phase * 0.12
    if action == "dash":
        cx += facing * 4.0
        squash = 0.78

    sy = 55.0 - jump_y
    rx = 14.2 / squash
    ry = 10.6 * squash

    slime_col: RGBA = (66, 212, 255, 225)
    slime_hi: RGBA = (196, 248, 255, 245)
    c.ellipse(cx, sy, rx, ry, slime_col, OUTLINE)
    c.ellipse(cx - 4.0, sy - ry * 0.35, rx * 0.35, ry * 0.24, slime_hi)
    if action == "dash":
        c.line(int(cx - facing * 18), int(sy - 2), int(cx - facing * 11), int(sy - 2), slime_hi, thickness=1)
        c.line(int(cx - facing * 16), int(sy + 2), int(cx - facing * 10), int(sy + 2), slime_col, thickness=1)

    eye_shift = facing * 1.4
    blink = ((t * 0.9) % 3.5) > 3.42
    for side in (-1, 1):
        ex = int(round(cx + side * 4.8 + eye_shift))
        ey = int(round(sy - 0.5))
        if action in ("dance", "wave", "jump"):
            c.rect(ex - 1, ey, 3, 1, OUTLINE)
            c.set_px(ex, ey - 1, OUTLINE)
        elif blink:
            c.rect(ex - 1, ey, 3, 1, OUTLINE)
        else:
            c.rect(ex - 1, ey - 1, 3, 4, OUTLINE)
            c.set_px(ex - 1, ey - 1, WHITE)
    c.rect(int(cx + eye_shift - 1), int(sy + 4), 2, 1, OUTLINE)

    # Companion Kodama spirit spinning/bobbing overhead in signature/special!
    orbit_r = 18.0 if action in ("signature", "special") else 2.6
    kx = cx + (math.cos(t * 4.5) * orbit_r if action in ("signature", "special") else 18.0 + math.sin(t * 2.6) * 2.6)
    ky = (24.0 + math.sin(t * 4.5) * 6.0) if action in ("signature", "special") else (26.0 + math.cos(t * 3.2) * 3.4)
    c.ellipse(kx, ky + 7.2, 4.5, 5.4, (238, 248, 232, 242), OUTLINE)
    c.ellipse(kx, ky, 6.0, 5.6, (246, 252, 242, 250), OUTLINE)
    c.rect(int(kx - 3), int(ky - 1), 2, 2, OUTLINE)
    c.rect(int(kx + 1), int(ky), 2, 2, OUTLINE)
    c.rect(int(kx - 1), int(ky + 2), 2, 2, OUTLINE)

    for i in range(8 if action in ("signature", "special") else 4):
        ang = t * 2.5 + i * 1.3
        fx = int(round(cx + 4 + math.cos(ang) * 21))
        fy = int(round(38 + math.sin(ang * 1.4) * 16))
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
    action: str = "idle",
    action_progress: float = 0.0,
    squash_x: float = 1.0,
    squash_y: float = 1.0,
) -> np.ndarray:
    """Render a built-in anime character RGBA sprite scaled cleanly with squash/stretch."""
    resolved_action = action
    if special > 0.0 and resolved_action == "idle":
        resolved_action = "special"
    elif walking and resolved_action == "idle":
        resolved_action = "walk"
    if resolved_action not in ACTIONS:
        resolved_action = "idle"

    drawer = BUILTIN_DRAWERS.get(char_id, _draw_kitsune)
    raw = drawer(t, resolved_action, special, facing, action_progress)
    scaled_h = max(12, int(round(target_h * squash_y)))
    scaled_w = max(10, int(round(target_h * (BASE_W / BASE_H) * squash_x)))
    if scaled_h == BASE_H and scaled_w == BASE_W:
        return raw
    img = Image.fromarray(raw, mode="RGBA")
    scaled = img.resize((scaled_w, scaled_h), Image.Resampling.NEAREST)
    return np.asarray(scaled, dtype=np.uint8)


def scale_rgba_to_height(
    frame_rgba: np.ndarray,
    target_h: int,
    flip_x: bool = False,
    squash_x: float = 1.0,
    squash_y: float = 1.0,
) -> np.ndarray:
    """Resize a custom RGBA frame preserving aspect ratio + optional squash/stretch."""
    src_h, src_w = frame_rgba.shape[:2]
    scaled_h = max(8, int(round(target_h * squash_y)))
    scaled_w = max(8, int(round(target_h * (src_w / max(1, src_h)) * squash_x)))
    arr = frame_rgba[:, ::-1] if flip_x else frame_rgba
    img = Image.fromarray(arr, mode="RGBA")
    resampling = Image.Resampling.BILINEAR if src_h > 64 else Image.Resampling.NEAREST
    return np.asarray(img.resize((scaled_w, scaled_h), resampling), dtype=np.uint8)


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


def alpha_blit_tinted(
    canvas_rgb: np.ndarray,
    sprite_rgba: np.ndarray,
    x: int,
    y: int,
    alpha_scale: float = 0.35,
    tint_rgb: Optional[RGB] = None,
) -> None:
    """Blend a translucent/tinted afterimage ghost onto an RGB canvas."""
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
    alpha = (patch[:, :, 3:4].astype(np.float32) / 255.0) * max(0.0, min(1.0, alpha_scale))
    dst = canvas_rgb[y0:y1, x0:x1].astype(np.float32)
    src = patch[:, :, :3].astype(np.float32)
    if tint_rgb is not None:
        tint = np.array(tint_rgb, dtype=np.float32)
        src = src * 0.45 + tint * 0.55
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
