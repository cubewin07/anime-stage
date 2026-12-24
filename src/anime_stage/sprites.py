"""Hi-bit pixel-art sprite rendering (built-in roster) plus compositing helpers."""

from __future__ import annotations

import math
import zlib
from functools import lru_cache
from typing import Optional, Tuple

import numpy as np
from PIL import Image

from anime_stage import roster
from anime_stage.engine.character import SPRITE, RenderState
from anime_stage.engine.motion import BASE_MOTIONS
from anime_stage.engine.palette import NEUTRAL_LIGHT, Light

RGBA = Tuple[int, int, int, int]
RGB = Tuple[int, int, int]

BASE_H = SPRITE

ACTIONS: Tuple[str, ...] = tuple(BASE_MOTIONS)


def blink_seed(char_id: str) -> float:
    """Every character blinks to its own rhythm."""
    return (zlib.crc32(char_id.encode("utf-8")) % 1000) / 97.0


HOP_PERIOD = 1.35


def hop(t: float) -> Tuple[float, float]:
    """(progress of the jump motion, height 0..1) of someone who keeps jumping on the spot."""
    p = (t / HOP_PERIOD) % 1.0
    k = max(0.0, min(1.0, (p - 0.14) / 0.56))
    return p, 4.0 * k * (1.0 - k)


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
    expression: Optional[str] = None,
    light: Light = NEUTRAL_LIGHT,
    air: Optional[float] = None,
    landed: bool = False,
    talk: bool = False,
) -> np.ndarray:
    """Finished RGBA sprite for a built-in character, drawn natively `target_h` pixels tall.

    Nothing is scaled: the figure is re-rasterised at the requested height, so sprites stay
    crisp at every size and every character on screen shares one pixel grid.
    """
    resolved = action
    if special > 0.0 and resolved == "idle":
        resolved = "special"
    elif walking and resolved == "idle":
        resolved = "walk"
    defn = roster.get(char_id) or roster.get("slime")
    assert defn is not None
    character = defn.character()
    if resolved not in character.motions:
        resolved = "idle"
    progress = action_progress
    if resolved == "jump" and air is None and not landed and progress <= 0.0:
        progress = hop(t)[0]  # stateless callers (previews, tiles) jump on a fixed beat
    # The figure is always drawn facing right and mirrored, so mirror the light with it.
    sprite_light = (
        light
        if facing >= 0
        else Light(key=light.key, direction=-light.direction, ambient=light.ambient,
                   rim_strength=light.rim_strength)
    )
    state = RenderState(
        action=resolved,
        t=t,
        progress=progress,
        expression=expression,
        blink_seed=blink_seed(defn.id),
        air=air,
        landed=landed,
        squash=(squash_x, squash_y),
        talk=talk,
    )
    sprite = character.render(state, light=sprite_light, size=max(8, int(target_h)))
    return np.ascontiguousarray(sprite[:, ::-1] if facing < 0 else sprite)


def render_native_sprite(
    char_id: str,
    t: float,
    action: str = "idle",
    action_progress: float = 0.0,
    expression: Optional[str] = None,
    light: Light = NEUTRAL_LIGHT,
    size: int = SPRITE,
) -> np.ndarray:
    """Right-facing sprite at the reference height (or any `size`)."""
    return render_builtin_sprite(
        char_id, size, t, action=action, action_progress=action_progress, expression=expression,
        light=light,
    )


@lru_cache(maxsize=64)
def resting_bounds(char_id: str) -> Tuple[float, float, float]:
    """(left, right, top) of the idle figure as fractions of the sprite, facing right.

    Whatever is attached to a character (bubble, name) uses this, so it does not hop
    around while the character moves.
    """
    defn = roster.get(char_id) or roster.get("slime")
    assert defn is not None
    character = defn.character()
    alpha = character.draw(character.still(), "neutral", None, False, (1.0, 1.0), NEUTRAL_LIGHT, SPRITE).filled()
    h, w = alpha.shape
    xs, ys = np.flatnonzero(alpha.any(axis=0)), np.flatnonzero(alpha.any(axis=1))
    return xs[0] / w, (xs[-1] + 1) / w, ys[0] / h


def resting_width(char_id: str) -> float:
    """How wide a panel the idle figure needs to stand in its middle, relative to its sprite height."""
    left, right, _ = resting_bounds(char_id)
    defn = roster.get(char_id) or roster.get("slime")
    assert defn is not None
    h, w = defn.character().canvas_size(SPRITE)
    return 2.0 * max(0.5 - left, right - 0.5) * w / h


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
    img = Image.fromarray(arr)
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

    resampling = Image.Resampling.NEAREST if src_h <= 96 else Image.Resampling.BILINEAR
    img = Image.fromarray(frame).resize((scaled_w, scaled_h), resampling)
    x0 = (scaled_w - target_w) // 2
    y0 = (scaled_h - target_h) // 2
    cropped = img.crop((x0, y0, x0 + target_w, y0 + target_h))
    arr = np.asarray(cropped, dtype=np.uint8)
    if arr.shape[2] == 4:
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


_BUBBLE_ICON = [
    ".KKKKKKK.",
    "KFFFFFFFK",
    "KFDFFDFDK",
    "KFFFFFFFK",
    ".KKKKKKK.",
    "...KK....",
    "...K.....",
]


def draw_speech_bubble_icon(
    canvas_rgb: np.ndarray,
    cx: int,
    cy: int,
    scale: int = 1,
    accent: RGB = (240, 236, 255),
) -> None:
    """Render a compact pixel speech-bubble icon ('...') for half-block chatter fallback."""
    outline: RGBA = (28, 22, 46, 255)
    fill: RGBA = (
        int(accent[0] * 0.25 + 252 * 0.75),
        int(accent[1] * 0.25 + 252 * 0.75),
        int(accent[2] * 0.25 + 252 * 0.75),
        255,
    )
    dot: RGBA = (52, 42, 82, 255)
    scale = max(1, scale)
    gh = len(_BUBBLE_ICON)
    gw = len(_BUBBLE_ICON[0])
    base = np.zeros((gh, gw, 4), dtype=np.uint8)
    for ry, row in enumerate(_BUBBLE_ICON):
        for rx, ch in enumerate(row):
            if ch == "K":
                base[ry, rx] = outline
            elif ch == "F":
                base[ry, rx] = fill
            elif ch == "D":
                base[ry, rx] = dot
    sprite = np.repeat(np.repeat(base, scale, axis=0), scale, axis=1) if scale > 1 else base
    alpha_blit(canvas_rgb, sprite, cx - (gw * scale) // 2, cy - (gh * scale) // 2)
