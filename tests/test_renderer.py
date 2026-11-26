"""Tests for the 24-bit half-block renderer and animated anime scenes."""

from __future__ import annotations

import time

import numpy as np

from anime_stage.scenes import SCENE_ORDER, SCENES, render_scene
from anime_stage.terminal import HalfBlockRenderer


def test_half_block_renderer_sizes_and_diffing() -> None:
    renderer = HalfBlockRenderer()
    for cols, rows in [(80, 24), (160, 50), (40, 20)]:
        frame1 = render_scene("sakura", rows * 2, cols, 0.0)
        ansi1 = renderer.render_to_ansi(frame1)
        assert ansi1.startswith("\x1b[?2026h")
        assert ansi1.endswith("\x1b[?2026l")
        assert ansi1.count("▀") == cols * rows

        # Identical second frame should emit no row draw commands (only sync + reset).
        ansi_same = renderer.render_to_ansi(frame1)
        assert "▀" not in ansi_same

        # Animated frame at t=0.5 should emit updated pixels.
        frame2 = render_scene("sakura", rows * 2, cols, 0.5)
        ansi2 = renderer.render_to_ansi(frame2)
        assert "▀" in ansi2


def test_half_block_renderer_overlays_and_performance() -> None:
    renderer = HalfBlockRenderer()
    cols, rows = 160, 50
    frame = render_scene("cyber", rows * 2, cols, 1.2)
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
