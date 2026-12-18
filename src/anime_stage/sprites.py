"""16-bit retro pixel-art anime sprite scaler and compositing helpers."""

from __future__ import annotations

import math
from typing import Optional, Tuple

import numpy as np
from PIL import Image

from anime_stage.pixel_sprites import (
    ACTIONS,
    SPRITE_H,
    SPRITE_W,
    render_buddy_frame,
    render_egg_frame,
    render_pixel_character,
)

RGBA = Tuple[int, int, int, int]
RGB = Tuple[int, int, int]

BASE_W = SPRITE_W
BASE_H = SPRITE_H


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
    buddy_pose: Optional[Tuple[int, bool]] = None,
    egg_stage: Optional[int] = None,
) -> np.ndarray:
    """Render a crisp NEAREST-scaled RGBA retro pixel-art anime sprite.

    `buddy_pose` = (frame, blink) selects one of the calm companion poses instead
    of the time-driven action animation.
    """
    _ = action_progress
    if egg_stage is not None:
        native = render_egg_frame(char_id, egg_stage)
    elif buddy_pose is not None:
        native = render_buddy_frame(char_id, frame=buddy_pose[0], blink=buddy_pose[1])
    else:
        native = render_pixel_character(
            char_id=char_id,
            t=t,
            walking=walking,
            special=special,
            action=action,
        )
    if facing < 0:
        native = native[:, ::-1]

    req_h = max(8, int(target_h))
    if abs(squash_x - 1.0) < 0.04 and abs(squash_y - 1.0) < 0.04:
        scaled_h = req_h
        scaled_w = max(8, int(round(req_h * (BASE_W / BASE_H))))
    else:
        scaled_h = max(8, int(round(req_h * max(0.65, min(1.35, squash_y)))))
        scaled_w = max(8, int(round(req_h * (BASE_W / BASE_H) * max(0.65, min(1.35, squash_x)))))

    if scaled_h == BASE_H and scaled_w == BASE_W:
        return native.copy()

    # Exact integer pixel repeat when scaling cleanly by an integer factor.
    if scaled_w % BASE_W == 0 and scaled_h % BASE_H == 0 and (scaled_w // BASE_W) == (scaled_h // BASE_H):
        k = scaled_w // BASE_W
        return np.repeat(np.repeat(native, k, axis=0), k, axis=1)

    img = Image.fromarray(native, mode="RGBA").resize(
        (scaled_w, scaled_h), Image.Resampling.NEAREST
    )
    return np.asarray(img, dtype=np.uint8)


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
    resampling = Image.Resampling.NEAREST if src_h <= 96 else Image.Resampling.BILINEAR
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
    resampling = Image.Resampling.NEAREST if src_h <= 96 else Image.Resampling.BILINEAR
    img = Image.fromarray(frame, mode=mode).resize((scaled_w, scaled_h), resampling)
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
    a_u8 = patch[:, :, 3]
    opaque = a_u8 == 255
    if np.all(opaque):
        canvas_rgb[y0:y1, x0:x1] = patch[:, :, :3]
        return

    alpha = a_u8[:, :, None].astype(np.float32) / 255.0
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
            "..KK.KK..",
            ".KXXKXXK.",
            "KXXXXXXXK",
            "KXXXXXXXK",
            ".KXXXXXK.",
            "..KXXXK..",
            "...KXK...",
            "....K....",
        ],
    ),
    "note": (
        (110, 236, 255, 255),
        [
            "...KKKKKK",
            "..KXXXXXK",
            "..KXKKKXK",
            "..KX..KXK",
            ".KKX.KKXK",
            "KXXXKXXXK",
            "KXXXKXXXK",
            ".KKK..KK.",
        ],
    ),
    "sparkle": (
        (255, 232, 110, 255),
        [
            "...KKK...",
            "...KXK...",
            ".KKXXXKK.",
            "KXXXXXXXK",
            ".KKXXXKK.",
            "...KXK...",
            "...KKK...",
        ],
    ),
}


def draw_emote(canvas_rgb: np.ndarray, kind: str, cx: int, cy: int, scale: int = 1) -> None:
    """Render an outlined retro pixel emote badge above an interacting character."""
    col, pattern = _EMOTE_GLYPHS.get(kind, _EMOTE_GLYPHS["sparkle"])
    outline: RGBA = (22, 16, 38, 255)
    scale = max(1, scale)
    gh = len(pattern)
    gw = len(pattern[0])
    base = np.zeros((gh, gw, 4), dtype=np.uint8)
    for ry, row in enumerate(pattern):
        for rx, ch in enumerate(row):
            if ch == "X":
                base[ry, rx] = col
            elif ch == "K":
                base[ry, rx] = outline
    sprite = np.repeat(np.repeat(base, scale, axis=0), scale, axis=1) if scale > 1 else base
    alpha_blit(canvas_rgb, sprite, cx - (gw * scale) // 2, cy - (gh * scale) // 2)
