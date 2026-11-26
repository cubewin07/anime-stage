"""HD anime character sprite loader, Live2D-style rig, and compositing helpers."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Dict, Optional, Tuple

import numpy as np
from PIL import Image, ImageFilter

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

_ACTION_POSE_SET = {"signature", "special", "dash", "jump"}
_ASSETS_DIR = Path(__file__).resolve().parent / "assets" / "sprites"
_ASSET_CACHE: Dict[Tuple[str, str], Optional[Image.Image]] = {}
_AURA_ASSET_CACHE: Dict[Tuple[str, str], Optional[Image.Image]] = {}

_AURA_COLORS: Dict[str, RGB] = {
    "kitsune": (255, 148, 206),
    "neko": (0, 238, 255),
    "ronin": (110, 232, 255),
    "witch": (255, 218, 108),
    "mecha": (64, 255, 194),
    "slime": (92, 232, 255),
}

OUTLINE: RGBA = (32, 22, 48, 255)
SKIN: RGBA = (255, 226, 206, 255)
SKIN_SHADE: RGBA = (236, 190, 170, 255)
BLUSH: RGBA = (255, 142, 168, 225)
WHITE: RGBA = (255, 255, 255, 255)


def _load_asset_sprite(char_id: str, pose: str) -> Optional[Image.Image]:
    """Load and cache bundled HD RGBA sprite PNG, falling back between idle/action."""
    key = (char_id, pose)
    if key in _ASSET_CACHE:
        return _ASSET_CACHE[key]

    candidates = [
        _ASSETS_DIR / f"{char_id}_{pose}.png",
        _ASSETS_DIR / f"{char_id}_{'idle' if pose == 'action' else 'action'}.png",
    ]
    loaded: Optional[Image.Image] = None
    for path in candidates:
        if path.is_file():
            with Image.open(path) as im:
                loaded = im.convert("RGBA")
            break
    _ASSET_CACHE[key] = loaded
    return loaded


def has_hd_asset(char_id: str) -> bool:
    """Return True if at least one bundled HD PNG sprite exists for `char_id`."""
    return _load_asset_sprite(char_id, "idle") is not None


def _live2d_rig_params(
    t: float, action: str, facing: int, special: float
) -> Tuple[float, float, float, bool]:
    """Compute (tilt_deg, rig_scale_x, rig_scale_y, show_aura) for Live2D motion."""
    if action == "walk":
        return math.sin(t * 9.0) * 5.0, 1.0, 1.0 + abs(math.sin(t * 9.0)) * 0.045, False
    if action == "dance":
        s = math.sin(t * 7.5)
        return s * 11.0, 1.0 - abs(s) * 0.04, 1.0 + abs(s) * 0.07, False
    if action == "dash":
        return -14.0 * facing, 1.07, 0.94, False
    if action == "jump":
        return 6.0 * facing, 0.95, 1.06, False
    if action == "wave":
        s = math.sin(t * 6.5)
        return s * 6.5, 1.0, 1.0 + s * 0.03, False
    if action == "sleep":
        return 14.0 * facing, 1.06, 0.88 + math.sin(t * 1.6) * 0.02, False
    if action in ("signature", "special") or special > 0.0:
        pulse = 1.05 + math.sin(t * 8.0) * 0.03
        return math.sin(t * 6.0) * 6.0, pulse, pulse, True
    # idle breathing
    return math.sin(t * 1.8) * 1.6, 1.0, 1.0 + math.sin(t * 3.2) * 0.026, False


def _apply_rim_aura(img: Image.Image, aura_rgb: RGB) -> Image.Image:
    """Paint a soft glowing colored rim aura behind an RGBA sprite."""
    alpha = img.getchannel("A")
    glow_alpha = alpha.filter(ImageFilter.MaxFilter(7)).filter(ImageFilter.GaussianBlur(2.2))
    glow_layer = Image.new("RGBA", img.size, (*aura_rgb, 0))
    glow_arr = np.asarray(glow_layer, dtype=np.uint8).copy()
    glow_arr[:, :, 3] = np.clip(np.asarray(glow_alpha, dtype=np.float32) * 0.72, 0, 255).astype(np.uint8)
    out = Image.fromarray(glow_arr, mode="RGBA")
    out.alpha_composite(img)
    return out


def _load_aura_sprite(char_id: str, pose: str) -> Optional[Image.Image]:
    """Return cached pre-baked rim-glow variant of the HD sprite (0ms per-frame cost)."""
    key = (char_id, pose)
    if key in _AURA_ASSET_CACHE:
        return _AURA_ASSET_CACHE[key]
    base = _load_asset_sprite(char_id, pose)
    if base is None:
        _AURA_ASSET_CACHE[key] = None
        return None
    aura_rgb = _AURA_COLORS.get(char_id, (160, 225, 255))
    baked = _apply_rim_aura(base, aura_rgb)
    _AURA_ASSET_CACHE[key] = baked
    return baked


def _render_hd_asset(
    char_id: str,
    pose: str,
    base_img: Image.Image,
    target_h: int,
    t: float,
    action: str,
    special: float,
    facing: int,
    squash_x: float,
    squash_y: float,
) -> np.ndarray:
    """Transform a bundled HD RGBA sprite with Live2D breathing, tilt, squash, and aura."""
    tilt_deg, rig_sx, rig_sy, show_aura = _live2d_rig_params(t, action, facing, special)

    total_sx = max(0.55, min(1.5, rig_sx * squash_x))
    total_sy = max(0.55, min(1.5, rig_sy * squash_y))
    scaled_h = max(12, int(round(target_h * total_sy)))
    scaled_w = max(10, int(round(scaled_h * (base_img.width / max(1, base_img.height)) * (total_sx / total_sy))))

    work = (_load_aura_sprite(char_id, pose) or base_img) if (show_aura and scaled_h >= 28) else base_img
    if facing < 0:
        work = work.transpose(Image.Transpose.FLIP_LEFT_RIGHT)

    resized = work.resize((scaled_w, scaled_h), Image.Resampling.BILINEAR)

    if abs(tilt_deg) > 0.5:
        pad = max(4, int(round(max(scaled_w, scaled_h) * 0.16)))
        padded = Image.new("RGBA", (scaled_w + pad * 2, scaled_h + pad * 2), (0, 0, 0, 0))
        padded.paste(resized, (pad, pad))
        rotated = padded.rotate(tilt_deg, resample=Image.Resampling.BILINEAR, expand=False)
        bbox = rotated.getbbox()
        resized = rotated.crop(bbox) if bbox else rotated

    return np.asarray(resized, dtype=np.uint8)


# --- Fallback procedural drawer (only used if a custom ID lacks bundled PNG) ---
class PixelCanvas:
    """Lightweight RGBA drawing surface fallback."""

    def __init__(self, width: int = BASE_W, height: int = BASE_H) -> None:
        self.w = width
        self.h = height
        self.buf = np.zeros((height, width, 4), dtype=np.uint8)

    def ellipse(self, cx: float, cy: float, rx: float, ry: float, fill: RGBA, outline: Optional[RGBA] = None) -> None:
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
            self.buf[y0:y1, x0:x1][border] = outline
        self.buf[y0:y1, x0:x1][inside] = fill


def _fallback_procedural(t: float, action: str, facing: int) -> np.ndarray:
    c = PixelCanvas()
    bob = math.sin(t * 4.0) * 2.0
    cx = BASE_W / 2.0
    c.ellipse(cx, 38 + bob, 14, 14, (130, 195, 255, 240), OUTLINE)
    c.ellipse(cx + facing * 4 - 4, 36 + bob, 2.5, 3.0, OUTLINE)
    c.ellipse(cx + facing * 4 + 4, 36 + bob, 2.5, 3.0, OUTLINE)
    return c.buf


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
    """Render an anime character RGBA sprite using bundled HD PNGs + Live2D rig."""
    resolved_action = action
    if special > 0.0 and resolved_action == "idle":
        resolved_action = "special"
    elif walking and resolved_action == "idle":
        resolved_action = "walk"
    if resolved_action not in ACTIONS:
        resolved_action = "idle"

    pose = "action" if resolved_action in _ACTION_POSE_SET else "idle"
    asset = _load_asset_sprite(char_id, pose)
    if asset is not None:
        return _render_hd_asset(
            char_id=char_id,
            pose=pose,
            base_img=asset,
            target_h=max(12, int(target_h)),
            t=t,
            action=resolved_action,
            special=special,
            facing=facing,
            squash_x=squash_x,
            squash_y=squash_y,
        )

    raw = _fallback_procedural(t, resolved_action, facing)
    scaled_h = max(12, int(round(target_h * squash_y)))
    scaled_w = max(10, int(round(target_h * (BASE_W / BASE_H) * squash_x)))
    return np.asarray(Image.fromarray(raw, mode="RGBA").resize((scaled_w, scaled_h), Image.Resampling.NEAREST), dtype=np.uint8)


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
    """Render a crisp resolution-scaled anime emote badge above an interacting character."""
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
