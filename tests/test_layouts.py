"""Tests for built-in anime sprites, character registry, StageLayout, and GridLayout."""

from __future__ import annotations

import random

import numpy as np

from anime_stage.characters import (
    BUILTIN_SPECS,
    CharacterAgent,
    CharacterRegistry,
    update_agent_interactions,
)
from anime_stage.layouts import compute_grid_dimensions, render_grid_frame, render_stage_frame
from anime_stage.sprites import render_builtin_sprite


def test_all_builtin_characters_animate_and_trigger_special() -> None:
    assert len(BUILTIN_SPECS) == 6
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
