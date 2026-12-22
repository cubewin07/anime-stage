"""Tests for built-in anime sprites, character registry, StageLayout, GridLayout, and the picker."""

from __future__ import annotations

import random

import numpy as np

from anime_stage import layouts as layouts_mod
from anime_stage.characters import (
    BUILTIN_SPECS,
    CharacterAgent,
    CharacterRegistry,
    update_agent_interactions,
)
from anime_stage.layouts import compute_grid_dimensions, render_grid_frame, render_stage_frame
from anime_stage.picker import _render_picker_canvas
from anime_stage.sprites import render_builtin_sprite


def test_all_builtin_characters_animate_and_trigger_special() -> None:
    assert len(BUILTIN_SPECS) == 12
    for spec in BUILTIN_SPECS:
        s0 = render_builtin_sprite(spec.id, target_h=48, t=0.0, walking=False, special=0.0)
        s1 = render_builtin_sprite(spec.id, target_h=48, t=0.65, walking=True, special=0.0)
        s_sp = render_builtin_sprite(spec.id, target_h=48, t=0.65, walking=True, special=1.0)

        assert s0.ndim == 3 and s0.shape[2] == 4 and s0.dtype == np.uint8
        assert s0.shape[0] == 48
        assert np.any(s0[:, :, 3] > 0), f"{spec.id} produced empty sprite"
        assert not np.array_equal(s0, s1), f"{spec.id} did not animate"
        assert not np.array_equal(s1, s_sp), f"{spec.id} special animation had no visual effect"


def test_stage_layout_multi_character_across_sizes() -> None:
    reg = CharacterRegistry()
    specs = reg.all()
    rng = random.Random(123)
    for cols, rows in [(180, 40), (80, 24), (40, 50)]:
        h, w = rows * 2, cols
        for count in (1, 3, 6):
            agents = CharacterAgent.create_group(specs[:count], rng=rng)
            f0 = render_stage_frame(agents, "sakura", w, h, 0.0)
            update_agent_interactions(agents, 0.5, rng)
            f1 = render_stage_frame(agents, "sakura", w, h, 0.5)
            assert f0.shape == (h, w, 3)
            assert f0.dtype == np.uint8
            assert not np.array_equal(f0, f1)


def test_grid_layout_fills_entire_canvas_for_all_counts() -> None:
    reg = CharacterRegistry()
    specs = reg.all()
    for cols, rows in [(180, 40), (80, 24), (40, 50)]:
        h, w = rows * 2, cols
        for count in range(1, 7):
            gr, gc = compute_grid_dimensions(count, w, h)
            assert gr * gc >= count
            f0 = render_grid_frame(specs[:count], "cyber", w, h, 0.0)
            f1 = render_grid_frame(specs[:count], "cyber", w, h, 0.6, special_timer=1.0)
            assert f0.shape == (h, w, 3)
            assert f0.dtype == np.uint8
            # Every corner pixel should belong to a rendered scene (non-zero RGB).
            assert np.any(f0[0, 0] > 0)
            assert np.any(f0[-1, -1] > 0)
            assert not np.array_equal(f0, f1)


def test_stage_layout_all_12_chars_render_at_native_size(monkeypatch) -> None:
    reg = CharacterRegistry()
    specs = reg.all()
    assert len(specs) == 12
    agents = CharacterAgent.create_group(specs, rng=random.Random(7))

    requested: list[tuple[int, int]] = []
    orig_render = specs[0].__class__.render_sprite

    def spy_render(self, target_h, *args, **kwargs):
        sprite = orig_render(self, target_h, *args, **kwargs)
        requested.append((target_h, sprite.shape[0]))
        return sprite

    monkeypatch.setattr(specs[0].__class__, "render_sprite", spy_render)
    for w, h in [(320, 180), (80, 48)]:
        requested.clear()
        frame = render_stage_frame(agents, "festival", w, h, 0.4)
        assert frame.shape == (h, w, 3)
        assert len(requested) >= 12
        # Every sprite is rasterised at exactly the height the layout asked for: one canvas
        # pixel per sprite pixel, so characters at different depths never mix pixel sizes.
        assert all(got == want and want % 2 == 0 for want, got in requested), requested
        # Depth only nudges the size; the cast still reads as one troupe.
        heights = [want for want, _ in requested]
        assert max(heights) <= 1.45 * min(heights), heights


def test_snap_pixel_sprite_height_clamps_to_even_sizes() -> None:
    snap = layouts_mod.snap_pixel_sprite_height
    assert snap(47, 200) == 46
    assert snap(300, 90) == 90
    assert snap(3, 90) == 12


def test_picker_12_entries_scrolling_and_trait_blurb() -> None:
    reg = CharacterRegistry()
    specs = reg.all()
    assert len(specs) == 12
    # Full view shows trait blurb & quirk & live preview action badge.
    canvas, ovs = _render_picker_canvas(100, 30, 320, 192, specs, 11, {"kitsune", "dragon"}, "stage", "alley", 0.5)
    assert canvas.shape == (192, 320, 3)
    texts = "\n".join(t for _, _, t, _, _ in ovs)
    assert "Pocket Dragon" in texts
    assert "Quirk:" in texts
    assert "LIVE PREVIEW:" in texts

    # Compact terminal scrolls cleanly to the 12th entry.
    _, ovs_small = _render_picker_canvas(80, 14, 240, 112, specs, 11, {"dragon"}, "stage", "alley", 0.5)
    small_texts = "\n".join(t for _, _, t, _, _ in ovs_small)
    assert "(12/12)" in small_texts
    assert "Pocket Dragon" in small_texts
