"""Asset processor converting chroma-keyed anime sprite images into clean RGBA PNGs."""

from __future__ import annotations

import argparse
from collections import deque
from pathlib import Path
from typing import Iterable, List, Optional, Tuple

import numpy as np
from PIL import Image

DEFAULT_SPRITE_HEIGHT = 260
DEFAULT_PADDING = 4


def _is_green_screen(rgb: np.ndarray, tol: float = 115.0) -> np.ndarray:
    """Detect chroma-key green background pixels."""
    r = rgb[:, :, 0].astype(np.float32)
    g = rgb[:, :, 1].astype(np.float32)
    b = rgb[:, :, 2].astype(np.float32)
    dist_pure = np.sqrt(r * r + (255.0 - g) ** 2 + b * b)
    dominance = g - np.maximum(r, b)
    return (dist_pure <= tol) | ((dominance > 34.0) & (g > 105.0))


def _is_pure_green_seed(rgb: np.ndarray) -> np.ndarray:
    """Detect unmistakable interior chroma-key green hole seeds."""
    r = rgb[:, :, 0].astype(np.float32)
    g = rgb[:, :, 1].astype(np.float32)
    b = rgb[:, :, 2].astype(np.float32)
    dominance = g - np.maximum(r, b)
    return (g > 190.0) & (r < 100.0) & (b < 100.0) & (dominance > 105.0)


def _dilate_mask(mask: np.ndarray, radius: int = 1) -> np.ndarray:
    out = mask.copy()
    for _ in range(radius):
        step = out.copy()
        step[1:, :] |= out[:-1, :]
        step[:-1, :] |= out[1:, :]
        step[:, 1:] |= out[:, :-1]
        step[:, :-1] |= out[:, 1:]
        out = step
    return out


def chroma_key_flood_fill(
    img: Image.Image, target_height: int = DEFAULT_SPRITE_HEIGHT, padding: int = DEFAULT_PADDING
) -> Image.Image:
    """Remove border + interior green holes via flood-fill, feather 2px fringe, and despill."""
    rgba = np.asarray(img.convert("RGBA"), dtype=np.uint8).copy()
    h, w, _ = rgba.shape
    rgb = rgba[:, :, :3]
    green_mask = _is_green_screen(rgb)
    seed_mask = _is_pure_green_seed(rgb)

    # Pass 1 & 2: Flood-fill from all 4 borders AND interior pure-green hole seeds.
    bg = np.zeros((h, w), dtype=bool)
    q: deque[Tuple[int, int]] = deque()

    for x in range(w):
        if green_mask[0, x] and not bg[0, x]:
            bg[0, x] = True
            q.append((0, x))
        if green_mask[h - 1, x] and not bg[h - 1, x]:
            bg[h - 1, x] = True
            q.append((h - 1, x))
    for y in range(h):
        if green_mask[y, 0] and not bg[y, 0]:
            bg[y, 0] = True
            q.append((y, 0))
        if green_mask[y, w - 1] and not bg[y, w - 1]:
            bg[y, w - 1] = True
            q.append((y, w - 1))

    sy, sx = np.where(seed_mask)
    for y, x in zip(sy.tolist(), sx.tolist()):
        if not bg[y, x]:
            bg[y, x] = True
            q.append((y, x))

    while q:
        cy, cx = q.popleft()
        for ny, nx in ((cy - 1, cx), (cy + 1, cx), (cy, cx - 1), (cy, cx + 1)):
            if 0 <= ny < h and 0 <= nx < w and not bg[ny, nx] and green_mask[ny, nx]:
                bg[ny, nx] = True
                q.append((ny, nx))

    # Pass 3: 2-pixel fringe alpha feathering + strong green-channel despill.
    alpha = np.where(bg, 0.0, 255.0).astype(np.float32)
    fringe1 = _dilate_mask(bg, radius=1) & (~bg)
    fringe2 = _dilate_mask(bg, radius=2) & (~bg)

    r = rgba[:, :, 0].astype(np.float32)
    g = rgba[:, :, 1].astype(np.float32)
    b = rgba[:, :, 2].astype(np.float32)
    spill = np.maximum(0.0, g - np.maximum(r, b))

    alpha[fringe2] = np.clip(255.0 - spill[fringe2] * 1.9, 55.0, 255.0)
    alpha[fringe1] = np.clip(255.0 - spill[fringe1] * 2.8, 12.0, 255.0)

    despill_mask = fringe2 & (g > np.maximum(r, b))
    g_clean = np.minimum(g, (r + b) * 0.5 + 8.0)
    rgba[:, :, 1][despill_mask] = np.clip(g_clean[despill_mask], 0, 255).astype(np.uint8)
    rgba[:, :, 3] = np.clip(alpha, 0, 255).astype(np.uint8)

    ys, xs = np.where(rgba[:, :, 3] > 14)
    if len(ys) == 0 or len(xs) == 0:
        return Image.fromarray(rgba, mode="RGBA")

    y0 = max(0, int(ys.min()) - padding)
    y1 = min(h, int(ys.max()) + 1 + padding)
    x0 = max(0, int(xs.min()) - padding)
    x1 = min(w, int(xs.max()) + 1 + padding)
    cropped = Image.fromarray(rgba[y0:y1, x0:x1], mode="RGBA")

    cw, ch = cropped.size
    if target_height > 0 and ch != target_height:
        new_w = max(16, int(round(cw * (target_height / ch))))
        cropped = cropped.resize((new_w, target_height), Image.Resampling.LANCZOS)
    return cropped


def process_single_file(src: Path, dst: Path, target_height: int = DEFAULT_SPRITE_HEIGHT) -> Path:
    """Convert a single green-screen PNG/JPG file into a clean RGBA PNG asset."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(src) as im:
        clean = chroma_key_flood_fill(im, target_height=target_height)
        clean.save(dst, format="PNG", optimize=True)
    return dst


def process_sprite_directory(
    raw_dir: Path, out_dir: Path, names: Optional[Iterable[str]] = None
) -> List[Path]:
    """Process all PNG/JPG sprites in `raw_dir` and save clean RGBA assets into `out_dir`."""
    out_dir.mkdir(parents=True, exist_ok=True)
    files = sorted(
        p for p in raw_dir.iterdir() if p.is_file() and p.suffix.lower() in (".png", ".jpg", ".jpeg")
    )
    if names is not None:
        wanted = set(names)
        files = [f for f in files if f.stem in wanted]
    outputs: List[Path] = []
    for src in files:
        outputs.append(process_single_file(src, out_dir / f"{src.stem}.png"))
    return outputs


def main() -> int:
    parser = argparse.ArgumentParser(description="Process green-screen anime sprites into clean RGBA PNGs.")
    parser.add_argument("--raw-dir", required=True, type=Path)
    parser.add_argument("--out-dir", required=True, type=Path)
    args = parser.parse_args()
    saved = process_sprite_directory(args.raw_dir, args.out_dir)
    print(f"Processed {len(saved)} sprites into {args.out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
