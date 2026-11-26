"""Import custom animated GIF, WebP, or video clips into anime-stage."""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import List, Optional, Tuple

import numpy as np
from PIL import Image, ImageSequence

from anime_stage.characters import get_custom_dir
from anime_stage.scenes import SCENE_ORDER

VIDEO_EXTENSIONS = {".mp4", ".mov", ".webm", ".mkv", ".avi", ".m4v"}
IMAGE_EXTENSIONS = {".gif", ".webp", ".apng", ".png"}


def slugify(text: str) -> str:
    """Create a filesystem-safe lowercase identifier slug."""
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug or "custom-char"


def parse_chroma_key(spec: str) -> Tuple[int, int, int]:
    """Parse an R,G,B chroma-key color string."""
    parts = [p.strip() for p in spec.split(",")]
    if len(parts) != 3:
        raise ValueError(f"Expected R,G,B for --chroma-key, got {spec!r}")
    vals = tuple(int(p) for p in parts)
    if any(v < 0 or v > 255 for v in vals):
        raise ValueError(f"RGB components must be in 0..255, got {vals}")
    return vals  # type: ignore[return-value]


def apply_chroma_key(frames: np.ndarray, key_rgb: Tuple[int, int, int], tolerance: int) -> np.ndarray:
    """Make pixels within `tolerance` Euclidean distance of `key_rgb` transparent."""
    rgb = frames[:, :, :, :3].astype(np.int16)
    target = np.array(key_rgb, dtype=np.int16)
    dist = np.sqrt(np.sum((rgb - target) ** 2, axis=-1))
    out = frames.copy()
    out[dist <= tolerance, 3] = 0
    return out


def _resize_rgba(img: Image.Image, max_size: int) -> Image.Image:
    w, h = img.size
    if max(w, h) <= max_size:
        return img
    scale = max_size / max(w, h)
    new_w = max(8, int(round(w * scale)))
    new_h = max(8, int(round(h * scale)))
    return img.resize((new_w, new_h), Image.Resampling.BILINEAR)


def _extract_pillow_frames(
    path: Path, max_frames: int, max_size: int
) -> Tuple[np.ndarray, np.ndarray]:
    """Extract animated RGBA frames and durations (seconds) from GIF/WebP."""
    frames_list: List[np.ndarray] = []
    durations: List[float] = []

    with Image.open(path) as im:
        first = _resize_rgba(im.convert("RGBA"), max_size)
        target_size = first.size
        for idx, frame in enumerate(ImageSequence.Iterator(im)):
            if idx >= max_frames:
                break
            rgba = frame.convert("RGBA")
            if rgba.size != target_size:
                rgba = rgba.resize(target_size, Image.Resampling.BILINEAR)
            frames_list.append(np.asarray(rgba, dtype=np.uint8))
            dur_ms = float(frame.info.get("duration", im.info.get("duration", 80)) or 80)
            durations.append(max(0.02, dur_ms / 1000.0))

    if not frames_list:
        raise ValueError(f"No frames found in {path}")
    return np.stack(frames_list, axis=0), np.array(durations, dtype=np.float32)


def _extract_video_frames(
    path: Path, fps: int, max_frames: int, max_size: int, max_seconds: float
) -> Tuple[np.ndarray, np.ndarray]:
    """Extract frames from video files via ffmpeg into RGBA arrays."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg is required to import video files (.mp4/.mov/.webm)")

    with tempfile.TemporaryDirectory(prefix="anime_import_") as tmp:
        tmp_dir = Path(tmp)
        pattern = str(tmp_dir / "frame_%04d.png")
        vf = f"fps={fps},scale='min({max_size},iw)':'min({max_size},ih)':force_original_aspect_ratio=decrease"
        cmd = [
            ffmpeg,
            "-y",
            "-v",
            "error",
            "-t",
            f"{max_seconds:.2f}",
            "-i",
            str(path),
            "-vf",
            vf,
            "-frames:v",
            str(max_frames),
            pattern,
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if res.returncode != 0:
            raise RuntimeError(f"ffmpeg failed: {res.stderr.strip() or 'unknown error'}")

        pngs = sorted(tmp_dir.glob("frame_*.png"))
        if not pngs:
            raise RuntimeError(f"ffmpeg produced no frames from {path}")

        frames_list: List[np.ndarray] = []
        base_size: Optional[Tuple[int, int]] = None
        for p in pngs:
            with Image.open(p) as im:
                rgba = im.convert("RGBA")
                if base_size is None:
                    base_size = rgba.size
                elif rgba.size != base_size:
                    rgba = rgba.resize(base_size, Image.Resampling.BILINEAR)
                frames_list.append(np.asarray(rgba, dtype=np.uint8))

    dur = 1.0 / max(1, fps)
    durations = np.full(len(frames_list), dur, dtype=np.float32)
    return np.stack(frames_list, axis=0), durations


def import_character(
    source: Path,
    name: Optional[str] = None,
    char_id: Optional[str] = None,
    fps: int = 15,
    max_frames: int = 60,
    max_size: int = 140,
    max_seconds: float = 6.0,
    chroma_key: Optional[Tuple[int, int, int]] = None,
    tolerance: int = 35,
    default_scene: str = "sakura",
) -> Path:
    """Import an animated GIF/WebP/video into the custom character library."""
    src = Path(source).expanduser().resolve()
    if not src.exists():
        raise FileNotFoundError(f"Source file not found: {src}")

    ext = src.suffix.lower()
    if ext in IMAGE_EXTENSIONS:
        frames, durations = _extract_pillow_frames(src, max_frames=max_frames, max_size=max_size)
    elif ext in VIDEO_EXTENSIONS:
        frames, durations = _extract_video_frames(
            src, fps=fps, max_frames=max_frames, max_size=max_size, max_seconds=max_seconds
        )
    else:
        raise ValueError(f"Unsupported file format {ext!r}. Use GIF, WebP, MP4, MOV, or WebM.")

    if chroma_key is not None:
        frames = apply_chroma_key(frames, chroma_key, tolerance)

    display_name = name or src.stem.replace("_", " ").replace("-", " ").title()
    slug = slugify(char_id or display_name)
    out_dir = get_custom_dir() / slug
    out_dir.mkdir(parents=True, exist_ok=True)

    has_alpha = bool(np.any(frames[:, :, :, 3] < 250))
    avg_dur = float(np.mean(durations)) if len(durations) else 1.0 / 12.0
    effective_fps = round(1.0 / max(0.01, avg_dur), 2)

    np.savez_compressed(out_dir / "frames.npz", frames=frames, durations=durations)
    manifest = {
        "id": slug,
        "name": display_name,
        "tagline": f"Custom clip ({len(frames)} frames @ {effective_fps:.0f}fps)",
        "default_scene": default_scene if default_scene in SCENE_ORDER else "sakura",
        "frame_count": int(len(frames)),
        "fps": effective_fps,
        "has_alpha": has_alpha,
        "source": str(src),
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return out_dir


def list_custom_characters() -> List[dict]:
    """Return parsed manifest dicts for all custom imported characters."""
    root = get_custom_dir()
    if not root.is_dir():
        return []
    out: List[dict] = []
    for m in sorted(root.glob("*/manifest.json")):
        try:
            out.append(json.loads(m.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError):
            continue
    return out


def remove_custom_character(slug: str) -> bool:
    """Delete a custom character directory by slug; return True if removed."""
    target = get_custom_dir() / slugify(slug)
    if target.is_dir():
        shutil.rmtree(target)
        return True
    return False


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="anime-import",
        description="Import custom animated GIF/WebP/video clips into anime-stage.",
    )
    parser.add_argument("file", nargs="?", help="Path to .gif, .webp, .mp4, .mov, or .webm file")
    parser.add_argument("--name", help="Display name in picker")
    parser.add_argument("--id", dest="char_id", help="Character ID slug")
    parser.add_argument("--fps", type=int, default=15, help="Sample FPS for video files (default: 15)")
    parser.add_argument("--max-frames", type=int, default=60, help="Maximum stored frames (default: 60)")
    parser.add_argument("--max-size", type=int, default=140, help="Max sprite pixel dimension (default: 140)")
    parser.add_argument("--max-seconds", type=float, default=6.0, help="Max video clip seconds (default: 6.0)")
    parser.add_argument("--chroma-key", help="Optional R,G,B color to make transparent (e.g. 0,255,0)")
    parser.add_argument("--tolerance", type=int, default=35, help="Chroma-key color tolerance (default: 35)")
    parser.add_argument("--scene", default="sakura", choices=SCENE_ORDER, help="Default backdrop scene")
    parser.add_argument("--list", action="store_true", help="List custom imported characters")
    parser.add_argument("--remove", metavar="SLUG", help="Remove a custom imported character")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.list:
        items = list_custom_characters()
        if not items:
            print("No custom characters imported yet.")
            return 0
        for item in items:
            print(f"{item['id']:<20} {item['name']} ({item.get('frame_count', '?')} frames)")
        return 0

    if args.remove:
        if remove_custom_character(args.remove):
            print(f"Removed custom character: {args.remove}")
            return 0
        print(f"Custom character not found: {args.remove}", file=sys.stderr)
        return 1

    if not args.file:
        parser.print_help()
        return 1

    key = parse_chroma_key(args.chroma_key) if args.chroma_key else None
    out_dir = import_character(
        Path(args.file),
        name=args.name,
        char_id=args.char_id,
        fps=args.fps,
        max_frames=args.max_frames,
        max_size=args.max_size,
        max_seconds=args.max_seconds,
        chroma_key=key,
        tolerance=args.tolerance,
        default_scene=args.scene,
    )
    print(f"Imported '{out_dir.name}' into {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
