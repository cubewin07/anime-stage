"""Tests for HalfBlockRenderer, KittyGraphicsRenderer and detection (scenes: test_scenes.py)."""

from __future__ import annotations

import base64
import time

import numpy as np
import pytest

from anime_stage.scenes import render_scene
from anime_stage.terminal import (
    HalfBlockRenderer,
    KittyGraphicsRenderer,
    detect_renderer_mode,
)


def test_half_block_renderer_sizes_and_diffing() -> None:
    renderer = HalfBlockRenderer()
    for cols, rows in [(80, 24), (160, 50), (40, 20)]:
        frame1 = render_scene("sakura", rows * 2, cols, 0.0)
        ansi1 = renderer.render_to_ansi(frame1)
        assert ansi1.startswith("\x1b[?2026h")
        assert ansi1.endswith("\x1b[?2026l")
        assert ansi1.count("▀") == cols * rows

        ansi_same = renderer.render_to_ansi(frame1)
        assert "▀" not in ansi_same

        frame2 = render_scene("sakura", rows * 2, cols, 0.5)
        ansi2 = renderer.render_to_ansi(frame2)
        assert "▀" in ansi2


def _kitty_payload(ansi: str) -> tuple[str, bytes]:
    """Return (first control header, reassembled base64-decoded payload) from Kitty output."""
    header = ""
    chunks = []
    for part in ansi.split("\x1b_G")[1:]:
        payload = part.split("\x1b\\", 1)[0]
        if ";" in payload:
            ctrl, data = payload.split(";", 1)
            if not header:
                header = ctrl
            chunks.append(data)
    return header, base64.b64decode("".join(chunks))


def test_kitty_renderer_zlib_chunks_overlays_and_roundtrip(monkeypatch: pytest.MonkeyPatch) -> None:
    import zlib

    import anime_stage.terminal as term

    monkeypatch.setattr(term, "get_pixel_size", lambda: (0, 0))
    renderer = KittyGraphicsRenderer(crt_scanlines=False)
    assert renderer.retro_max_dim == 640
    px_w, px_h = renderer.preferred_canvas_size(100, 35)
    assert max(px_w, px_h) == 640
    assert px_w % 2 == 0 and px_h % 2 == 0

    frame = render_scene("sakura", px_h, px_w, 0.2)
    overlays = [(1, 2, "Anime Stage", (255, 255, 255), (20, 20, 40))]
    ansi = renderer.render_to_ansi(frame, overlays=overlays, cols=100, rows=35)
    assert ansi.startswith("\x1b[?2026h")
    assert ansi.endswith("\x1b[?2026l")
    scale = KittyGraphicsRenderer.DEFAULT_SCALE
    w, h = px_w * scale, px_h * scale
    assert f"\x1b_Ga=T,f=24,s={w},v={h},o=z,i=1,p=1,q=2,C=1,z=-1073741825,c=100,r=35" in ansi
    assert "Anime Stage" in ansi

    # Every chunk is at most 4096 base64 chars; all but the last carry m=1.
    parts = [p.split("\x1b\\", 1)[0] for p in ansi.split("\x1b_G")[1:]]
    data_parts = [p for p in parts if ";" in p]
    assert len(data_parts) > 1
    assert all(len(p.split(";", 1)[1]) <= 4096 for p in data_parts)
    assert all("m=1" in p.split(";", 1)[0] for p in data_parts[:-1])
    assert "m=0" in data_parts[-1].split(";", 1)[0]

    _, raw = _kitty_payload(ansi)
    decoded = np.frombuffer(zlib.decompress(raw), dtype=np.uint8).reshape(h, w, 3)
    expected = np.repeat(np.repeat(frame, scale, axis=0), scale, axis=1)
    assert np.array_equal(decoded, expected)

    # Changing the frame and removing overlays clears the previously touched row.
    frame2 = render_scene("sakura", px_h, px_w, 0.6)
    ansi_cleared = renderer.render_to_ansi(frame2, overlays=None, cols=100, rows=35)
    assert "\x1b[2;1H\x1b[0m\x1b[2K" in ansi_cleared
    assert "\x1b_Ga=T" in ansi_cleared


def test_kitty_renderer_png_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    import io

    from PIL import Image

    import anime_stage.terminal as term

    monkeypatch.setattr(term, "get_pixel_size", lambda: (0, 0))
    renderer = KittyGraphicsRenderer(retro_max_dim=192, pixel_scale=3, image_format="png")
    px_w, px_h = renderer.preferred_canvas_size(100, 35)
    assert max(px_w, px_h) == 192
    frame = render_scene("sakura", px_h, px_w, 0.2)
    ansi = renderer.render_to_ansi(frame, cols=100, rows=35)
    assert "\x1b_Ga=T,f=100,i=1,p=1,q=2,C=1,z=-1073741825,c=100,r=35" in ansi
    header, raw = _kitty_payload(ansi)
    assert "o=z" not in header
    assert raw.startswith(b"\x89PNG\r\n\x1a\n")
    with Image.open(io.BytesIO(raw)) as decoded:
        assert decoded.size == (px_w * 3, px_h * 3)
        assert np.array_equal(np.asarray(decoded.convert("RGB")), renderer.upscale(frame, 3))

    with pytest.raises(ValueError):
        KittyGraphicsRenderer(image_format="jpeg")


def test_kitty_renderer_skips_unchanged_frames() -> None:
    renderer = KittyGraphicsRenderer(retro_max_dim=128, pixel_scale=2)
    frame = render_scene("sakura", 72, 128, 0.2)
    first = renderer.render_to_ansi(frame, cols=80, rows=24)
    assert "\x1b_Ga=T" in first

    # Identical frame and grid: no image re-transmission, sync markers kept.
    same = renderer.render_to_ansi(frame.copy(), cols=80, rows=24)
    assert "\x1b_G" not in same
    assert same.startswith("\x1b[?2026h") and same.endswith("\x1b[?2026l")

    # Overlay changes still redraw text without resending the image.
    ov = [(0, 1, "hello", (255, 255, 255), None)]
    with_ov = renderer.render_to_ansi(frame, overlays=ov, cols=80, rows=24)
    assert "\x1b_G" not in with_ov and "hello" in with_ov
    cleared = renderer.render_to_ansi(frame, overlays=None, cols=80, rows=24)
    assert "\x1b_G" not in cleared and "\x1b[1;1H\x1b[0m\x1b[2K" in cleared

    # Grid change, scanline toggle, invalidate() and force_full all force a resend.
    assert "\x1b_Ga=T" in renderer.render_to_ansi(frame, cols=81, rows=24)
    assert "\x1b_G" not in renderer.render_to_ansi(frame, cols=81, rows=24)
    renderer.crt_scanlines = True
    assert "\x1b_Ga=T" in renderer.render_to_ansi(frame, cols=81, rows=24)
    renderer.invalidate()
    assert "\x1b_Ga=T" in renderer.render_to_ansi(frame, cols=81, rows=24)
    assert "\x1b_Ga=T" in renderer.render_to_ansi(frame, cols=81, rows=24, force_full=True)

    # Changed pixels force a resend.
    frame2 = frame.copy()
    frame2[0, 0] ^= 0xFF
    assert "\x1b_Ga=T" in renderer.render_to_ansi(frame2, cols=81, rows=24)


@pytest.mark.parametrize(
    "pane_px, expected",
    [
        ((0, 0), KittyGraphicsRenderer.DEFAULT_SCALE),  # unknown pixel size
        ((320, 180), 1),
        ((200, 100), 1),  # smaller than canvas clamps to 1
        ((640, 360), 2),
        ((1000, 560), 3),  # 3.1x
        ((1300, 740), 4),  # 4.06x
        ((3840, 2160), 4),  # huge pane clamps to 4
    ],
)
def test_kitty_scale_factor_selection(
    monkeypatch: pytest.MonkeyPatch, pane_px: tuple[int, int], expected: int
) -> None:
    import anime_stage.terminal as term

    monkeypatch.setattr(term, "get_pixel_size", lambda: pane_px)
    renderer = KittyGraphicsRenderer()
    assert renderer.scale_for(320, 180) == expected

    frame = np.zeros((180, 320, 3), dtype=np.uint8)
    header, _ = _kitty_payload(renderer.render_to_ansi(frame, cols=80, rows=24))
    assert f"s={320 * expected},v={180 * expected}" in header

    # Explicit override always wins (and is clamped to 1..4).
    assert KittyGraphicsRenderer(pixel_scale=3).scale_for(320, 180) == 3
    assert KittyGraphicsRenderer(pixel_scale=9).scale_for(320, 180) == 4
    assert KittyGraphicsRenderer(pixel_scale=0).scale_for(320, 180) == 1


@pytest.mark.parametrize(
    "pane_px, canvas, scale",
    [
        ((500, 300), (500, 300), 1),  # a small pane is drawn one to one
        ((1280, 720), (640, 360), 2),
        ((1001, 701), (501, 351), 2),  # does not divide evenly: the overhang is cut off
        ((700, 1500), (234, 500), 3),  # tall sidebar
        ((3840, 2160), (640, 360), 4),  # past the largest factor the terminal stretches the rest
    ],
)
def test_kitty_canvas_divides_the_pane(
    monkeypatch: pytest.MonkeyPatch, pane_px: tuple[int, int], canvas: tuple[int, int], scale: int
) -> None:
    import anime_stage.terminal as term

    monkeypatch.setattr(term, "get_pixel_size", lambda: pane_px)
    renderer = KittyGraphicsRenderer()
    w, h = renderer.preferred_canvas_size(100, 35)
    assert (w, h) == canvas and renderer.scale_for(w, h) == scale
    header, raw = _kitty_payload(renderer.render_to_ansi(np.zeros((h, w, 3), dtype=np.uint8), cols=100, rows=35))
    if scale < KittyGraphicsRenderer.MAX_SCALE:  # exactly the pane's pixels, so nothing is resampled
        assert f"s={pane_px[0]},v={pane_px[1]}" in header


@pytest.mark.parametrize("scale", [1, 2, 3, 4])
def test_kitty_crt_scanlines_any_scale(scale: int) -> None:
    renderer = KittyGraphicsRenderer(pixel_scale=scale, crt_scanlines=True)
    frame = np.full((8, 10, 3), 200, dtype=np.uint8)
    out = renderer.upscale(frame, scale)
    assert out.shape == (8 * scale, 10 * scale, 3)
    dark = 200 * KittyGraphicsRenderer.SCANLINE_LEVEL // 255
    row_vals = out[:, 0, 0]
    assert dark in row_vals and 200 in row_vals
    if scale > 1:
        assert all(row_vals[i] == (dark if i % scale == scale - 1 else 200) for i in range(len(row_vals)))
    # Source frame is never mutated.
    assert np.all(frame == 200)


def test_detect_renderer_mode_for_herdr(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TERM_PROGRAM", "herdr")
    monkeypatch.delenv("TMUX", raising=False)
    assert detect_renderer_mode("auto") == "kitty"
    assert detect_renderer_mode("halfblock") == "halfblock"

    monkeypatch.setenv("TERM_PROGRAM", "Apple_Terminal")
    monkeypatch.delenv("KITTY_WINDOW_ID", raising=False)
    monkeypatch.delenv("GHOSTTY_RESOURCES_DIR", raising=False)
    assert detect_renderer_mode("auto") == "halfblock"
    assert detect_renderer_mode("kitty") == "kitty"


def test_half_block_renderer_overlays_and_performance() -> None:
    renderer = HalfBlockRenderer()
    cols, rows = 160, 50
    overlays = [(0, 2, "Anime Stage", (255, 255, 255), (20, 20, 40))]

    t0 = time.perf_counter()
    for i in range(10):
        f = render_scene("cyber", rows * 2, cols, 1.2 + i * 0.04)
        out = renderer.render_to_ansi(f, overlays=overlays if i % 2 == 0 else None)
        if i % 2 == 0:
            assert "Anime Stage" in out
    elapsed_ms = (time.perf_counter() - t0) * 1000.0 / 10.0
    assert elapsed_ms < 25.0, f"Average render+scene time too slow: {elapsed_ms:.2f}ms"
