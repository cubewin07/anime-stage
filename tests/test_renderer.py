"""Tests for HalfBlockRenderer, KittyGraphicsRenderer, detection, and animated scenes."""

from __future__ import annotations

import base64
import time

import numpy as np
import pytest

from anime_stage.scenes import SCENE_ORDER, SCENES, render_scene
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


def test_kitty_renderer_encodes_png_chunks_overlays_and_scanlines() -> None:
    import io
    from PIL import Image

    renderer = KittyGraphicsRenderer(retro_max_dim=192, pixel_scale=3, crt_scanlines=False)
    px_w, px_h = renderer.preferred_canvas_size(100, 35)
    assert max(px_w, px_h) == 192
    assert px_w % 2 == 0 and px_h % 2 == 0

    frame = render_scene("sakura", px_h, px_w, 0.2)
    overlays = [(1, 2, "Anime Stage", (255, 255, 255), (20, 20, 40))]
    ansi = renderer.render_to_ansi(frame, overlays=overlays, cols=100, rows=35)
    assert ansi.startswith("\x1b[?2026h")
    assert ansi.endswith("\x1b[?2026l")
    assert "\x1b_Ga=T,f=100,i=1,p=1,q=2,C=1,z=-1,c=100,r=35" in ansi
    assert "Anime Stage" in ansi

    # Removing overlays should clear the previously touched row cleanly.
    ansi_cleared = renderer.render_to_ansi(frame, overlays=None, cols=100, rows=35)
    assert "\x1b[2;1H\x1b[0m\x1b[2K" in ansi_cleared

    # Decode reassembled base64 PNG chunks and verify exact 3x NEAREST dimensions.
    chunks = []
    for part in ansi_cleared.split("\x1b_G")[1:]:
        payload = part.split("\x1b\\", 1)[0]
        if ";" in payload:
            chunks.append(payload.split(";", 1)[1])
    raw = base64.b64decode("".join(chunks))
    assert raw.startswith(b"\x89PNG\r\n\x1a\n")
    with Image.open(io.BytesIO(raw)) as decoded:
        assert decoded.size == (px_w * 3, px_h * 3)

    # Enabling CRT scanlines should darken every 3rd upscaled row cleanly.
    renderer.crt_scanlines = True
    ansi_crt = renderer.render_to_ansi(frame, cols=100, rows=35)
    assert ansi_crt != ansi_cleared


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


def test_all_scenes_animate_and_fill_canvas() -> None:
    assert len(SCENE_ORDER) == 5
    for scene_id in SCENE_ORDER:
        assert scene_id in SCENES
        f0 = render_scene(scene_id, 48, 80, 0.0)
        f1 = render_scene(scene_id, 48, 80, 1.25)
        assert f0.shape == (48, 80, 3)
        assert f0.dtype == np.uint8
        assert not np.array_equal(f0, f1), f"Scene {scene_id} did not animate between t=0 and t=1.25"
