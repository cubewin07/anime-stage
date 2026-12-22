"""Tests for the layered, cached, lit scene engine."""

from __future__ import annotations

import time

import numpy as np
import pytest

from anime_stage.scenes import (
    SCENE_ORDER,
    SCENES,
    cache_len,
    clear_cache,
    draw_foreground,
    render_backdrop,
    render_scene,
)
from anime_stage.scenes import base as scene_base
from anime_stage.scenes import weather

SIZES = [(48, 80), (180, 320)]


def test_registry_has_eight_scenes_with_stable_ids() -> None:
    assert SCENE_ORDER == ["sakura", "cyber", "rooftop", "beach", "shrine", "festival", "bamboo", "alley"]
    assert set(SCENES) == set(SCENE_ORDER)
    names = {sid: SCENES[sid].name for sid in SCENE_ORDER}
    assert names["sakura"] == "Sakura Twilight"
    assert names["cyber"] == "Cyber Rain"
    assert names["rooftop"] == "Starry Rooftop"
    assert names["beach"] == "Sunset Beach"
    assert names["shrine"] == "Shrine Dawn"
    assert len(set(names.values())) == len(names)


@pytest.mark.parametrize("scene_id", SCENE_ORDER)
def test_scene_lighting_metadata_is_valid(scene_id: str) -> None:
    meta = SCENES[scene_id]
    assert meta.id == scene_id
    assert meta.description
    assert 0.6 <= meta.ground_ratio <= 0.85
    assert meta.light_dir in (-1, 1)
    for rgb in (meta.key_light, meta.ambient):
        assert len(rgb) == 3
        assert all(isinstance(c, int) and 0 <= c <= 255 for c in rgb)
    # Ambient is a multiplicative tint: never so dark it crushes sprites.
    assert min(meta.ambient) >= 120
    assert max(meta.key_light) >= 160
    # render_fn stays wired to the cached renderer.
    out = meta.render_fn(48, 80, 0.3)
    assert np.array_equal(out, render_scene(scene_id, 48, 80, 0.3))


@pytest.mark.parametrize("scene_id", SCENE_ORDER)
@pytest.mark.parametrize("size", SIZES)
def test_all_scenes_animate_and_fill_canvas(scene_id: str, size: tuple) -> None:
    h, w = size
    f0 = render_scene(scene_id, h, w, 0.0)
    f1 = render_scene(scene_id, h, w, 1.25)
    assert f0.shape == (h, w, 3)
    assert f0.dtype == np.uint8
    assert not np.array_equal(f0, f1), f"Scene {scene_id} did not animate between t=0 and t=1.25"
    # Full-bleed: essentially no pure-black holes.
    assert (f0.astype(np.int32).sum(axis=-1) > 0).mean() > 0.99
    # Not a flat fill: the scene has real structure.
    assert len(np.unique(f0.reshape(-1, 3), axis=0)) > 24


@pytest.mark.parametrize("scene_id", SCENE_ORDER)
def test_render_is_deterministic_and_does_not_mutate_cache(scene_id: str) -> None:
    a = render_scene(scene_id, 90, 160, 2.0)
    render_scene(scene_id, 90, 160, 3.7)
    b = render_scene(scene_id, 90, 160, 2.0)
    assert np.array_equal(a, b)


@pytest.mark.parametrize("scene_id", SCENE_ORDER)
def test_backdrop_plus_foreground_matches_render_scene(scene_id: str) -> None:
    canvas = render_backdrop(scene_id, 72, 128, 0.8)
    draw_foreground(scene_id, canvas, 0.8)
    assert np.array_equal(canvas, render_scene(scene_id, 72, 128, 0.8))


@pytest.mark.parametrize("size", [(1, 1), (2, 3), (7, 5), (24, 40), (200, 120), (61, 333)])
def test_odd_and_tiny_canvas_sizes(size: tuple) -> None:
    h, w = size
    for scene_id in SCENE_ORDER:
        f = render_scene(scene_id, h, w, 0.9)
        assert f.shape == (h, w, 3)


def test_unknown_scene_falls_back_to_sakura() -> None:
    assert np.array_equal(render_scene("nope", 48, 80, 0.5), render_scene("sakura", 48, 80, 0.5))


def test_static_layers_are_cached_and_second_render_is_faster() -> None:
    for scene_id in SCENE_ORDER:
        clear_cache()
        t0 = time.perf_counter()
        render_scene(scene_id, 180, 320, 0.0)
        first = time.perf_counter() - t0
        assert cache_len() == 1
        t0 = time.perf_counter()
        for i in range(5):
            render_scene(scene_id, 180, 320, 0.1 * (i + 1))
        warm = (time.perf_counter() - t0) / 5
        assert cache_len() == 1
        assert warm < first, f"{scene_id}: cached render ({warm*1e3:.2f}ms) not faster than cold ({first*1e3:.2f}ms)"


def test_cache_is_bounded_lru() -> None:
    clear_cache()
    n = scene_base.CACHE_SIZE + 10
    for i in range(n):
        render_scene("rooftop", 20 + i, 40, 0.0)
    assert cache_len() == scene_base.CACHE_SIZE
    # Most recent entry is still cached; the oldest was evicted.
    assert ("rooftop", 20 + n - 1, 40) in scene_base._CACHE
    assert ("rooftop", 20, 40) not in scene_base._CACHE


@pytest.mark.parametrize("size,budget_ms", [((180, 320), 4.0), ((48, 80), 1.5)])
def test_render_perf_budget_after_warmup(size: tuple, budget_ms: float) -> None:
    h, w = size
    for scene_id in SCENE_ORDER:
        render_scene(scene_id, h, w, 0.0)
        n = 30
        t0 = time.perf_counter()
        for i in range(n):
            render_scene(scene_id, h, w, 0.5 + i * 0.033)
        avg = (time.perf_counter() - t0) * 1000.0 / n
        assert avg < budget_ms, f"{scene_id} at {w}x{h}: {avg:.2f}ms >= {budget_ms}ms"


def _changes(draw) -> bool:
    a = np.full((90, 160, 3), 40, np.uint8)
    b = a.copy()
    draw(b)
    return not np.array_equal(a, b)


def test_weather_systems_draw_and_animate() -> None:
    h, w, s = 90, 160, 0.5
    sky = np.ones((h, w), bool)
    systems = [
        lambda c, t: weather.Petals(h, w, s, 30, 1, [(255, 180, 210)]).draw(c, t),
        lambda c, t: weather.Snow(h, w, s, 30, 2).draw(c, t),
        lambda c, t: weather.Rain(h, w, s, 40, 3).draw(c, t),
        lambda c, t: weather.Ripples(s, 8, 4, (0, w, 60, h - 1)).draw(c, t),
        lambda c, t: weather.Fireflies(s, 12, 5, (0, w, 0, h)).draw(c, t),
        lambda c, t: weather.LanternGlow([(40, 40, 10, (255, 170, 100))], 6).draw(c, t),
        lambda c, t: weather.Clouds(h, w, 7, 30, 3, ((90, 90, 120), (140, 140, 170), (220, 220, 240)), speed=40).draw(c, t, sky),
        lambda c, t: weather.Mist(h, w, 8, 40, 70, (220, 220, 220), alpha=0.5, speed=40).draw(c, t),
        lambda c, t: weather.Steam([(80, 60)], s, 9).draw(c, t),
        lambda c, t: weather.Stars(h, w, s, 40, 10, 60, sky).draw(c, t),
        lambda c, t: weather.Fireworks(s, 11, (20, 140, 10, 40), 80, [(255, 120, 150)], period=1.0).draw(c, t, sky),
    ]
    for i, sys_draw in enumerate(systems):
        frames = []
        for t in (0.4, 1.25):
            c = np.full((h, w, 3), 40, np.uint8)
            sys_draw(c, t)
            frames.append(c)
        assert _changes(lambda c: sys_draw(c, 0.4)), f"weather system #{i} drew nothing"
        assert not np.array_equal(frames[0], frames[1]), f"weather system #{i} is static"


def test_sky_dither_is_confined_to_transition_bands() -> None:
    """Most sky rows are a single flat colour; dithering only in narrow bands."""
    p = scene_base.Painter(180, 320)
    p.gradient(0, 137, [(0.0, (10, 10, 40)), (1.0, (240, 150, 140))], band=10)
    rows = p.img[:137]
    flat = sum(1 for r in rows if len(np.unique(r.reshape(-1, 3), axis=0)) == 1)
    assert flat / 137 > 0.55
