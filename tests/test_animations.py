"""Tests for the procedural roster sprites, jump/dash physics, ParticleSystem, and social interactions."""

from __future__ import annotations

import random

import numpy as np

from anime_stage import roster
from anime_stage.characters import (
    BUILTIN_SPECS,
    CharacterAgent,
    emit_character_vfx,
    update_agent_interactions,
)
from anime_stage.engine.character import RenderState
from anime_stage.engine.face import EXPRESSIONS
from anime_stage.engine.palette import NEUTRAL_LIGHT
from anime_stage.layouts import scene_light
from anime_stage.particles import ParticleSystem
from anime_stage.sprites import ACTIONS, BASE_H, render_builtin_sprite, render_native_sprite


def _outline_is_darker(sprite: np.ndarray) -> bool:
    """Sel-out outline: the silhouette border is darker than the interior on average."""
    opaque = sprite[:, :, 3] == 255
    rgb = sprite[:, :, :3].astype(np.float32).mean(axis=2)
    interior = opaque.copy()
    interior[1:-1, 1:-1] &= opaque[:-2, 1:-1] & opaque[2:, 1:-1] & opaque[1:-1, :-2] & opaque[1:-1, 2:]
    border = opaque & ~interior
    return bool(border.any() and interior.any() and rgb[border].mean() < rgb[interior].mean())


def test_all_builtin_characters_render_outlined_sprites_at_any_size() -> None:
    assert BASE_H == 64
    for spec in BUILTIN_SPECS:
        for size in (32, 64, 96):
            native = render_native_sprite(spec.id, t=0.1, action="idle", size=size)
            assert native.shape[0] == size and native.shape[2] == 4 and native.dtype == np.uint8
            assert native.shape[1] % 2 == 0 and native.shape[1] >= size
            opaque = native[:, :, 3] == 255
            # Drawn natively at each size: coverage tracks the area, never a rescaled copy.
            assert int(opaque.sum()) > 0.06 * size * size, f"{spec.id} rendered (nearly) empty at {size}px"
            assert _outline_is_darker(native), f"{spec.id} missing darker outline at {size}px"
        # Alpha is hard-edged except for emissive glow halos.
        alpha = render_native_sprite(spec.id, t=0.1, action="idle", size=64)[:, :, 3]
        assert int((alpha == 255).sum()) > int(((alpha > 0) & (alpha < 255)).sum())


def test_characters_stand_on_the_ground_line() -> None:
    for spec in BUILTIN_SPECS:
        defn = roster.get(spec.id)
        assert defn is not None
        if defn.levitates:
            continue
        for action in ("idle", "sleep"):  # walks and dances may hop
            spr = render_native_sprite(spec.id, t=0.3, action=action, size=64)
            rows = np.where((spr[:, :, 3] == 255).any(axis=1))[0]
            assert rows.max() >= 61, f"{spec.id} {action} floats above the ground ({rows.max()})"


def test_facing_mirrors_the_figure() -> None:
    for spec in BUILTIN_SPECS[:4]:
        right = render_builtin_sprite(spec.id, target_h=64, t=0.1, action="idle", facing=1, light=NEUTRAL_LIGHT)
        left = render_builtin_sprite(spec.id, target_h=64, t=0.1, action="idle", facing=-1, light=NEUTRAL_LIGHT)
        assert right.shape == left.shape
        assert np.array_equal(right[:, :, 3] > 0, left[:, ::-1, 3] > 0), f"{spec.id} silhouette not mirrored"


def test_multiframe_animation_and_all_actions() -> None:
    for spec in BUILTIN_SPECS:
        idle = render_builtin_sprite(spec.id, target_h=64, t=0.1, action="idle")
        assert idle.shape[0] == 64 and idle.shape[2] == 4
        for action in ACTIONS:
            spr = render_builtin_sprite(spec.id, target_h=64, t=0.1, action=action)
            assert spr.shape == idle.shape and spr.dtype == np.uint8
            assert np.any(spr[:, :, 3] > 0), f"{spec.id} action={action} produced empty sprite"

        for distinct_action in ("signature", "dance", "sleep", "dash"):
            other = render_builtin_sprite(spec.id, target_h=64, t=0.1, action=distinct_action)
            assert not np.array_equal(idle, other), (
                f"{spec.id} action={distinct_action} looked identical to idle"
            )

        # True multi-frame animation across time t for active actions.
        for anim_act in ("walk", "dance", "signature"):
            f_a = render_native_sprite(spec.id, t=0.0, action=anim_act)
            f_b = render_native_sprite(spec.id, t=0.25, action=anim_act)
            assert not np.array_equal(f_a, f_b), (
                f"{spec.id} action={anim_act} did not animate between frames"
            )


def test_airborne_and_landing_poses_follow_physics() -> None:
    for spec in BUILTIN_SPECS[:3]:
        rising = render_builtin_sprite(spec.id, target_h=64, t=0.2, action="jump", air=1.0)
        falling = render_builtin_sprite(spec.id, target_h=64, t=0.2, action="jump", air=-1.0)
        landed = render_builtin_sprite(spec.id, target_h=64, t=0.2, action="jump", landed=True)
        assert not np.array_equal(rising, falling), f"{spec.id} rise and fall look the same"
        assert not np.array_equal(falling, landed), f"{spec.id} landing looks like falling"


def test_jump_physics_squash_and_landing_dust() -> None:
    rng = random.Random(11)
    particles = ParticleSystem()
    agent = CharacterAgent(spec=BUILTIN_SPECS[0], x=0.5, depth=0.5)
    agent.set_action("jump", duration=1.5, rng=rng, particles=particles)
    assert len(particles.particles) > 0, "Expected takeoff dust particles"

    max_y, landing = 0.0, None
    for _ in range(40):
        agent.step(0.03, rng, particles=particles)
        max_y = max(max_y, agent.y_offset)
        if agent.landed is not None and landing is None:
            landing = (agent.squash_x, agent.squash_y)
    assert max_y > 0.05, f"Expected airborne arc, max y_offset was {max_y}"
    assert agent.y_offset == 0.0, "Expected agent to return to ground after jump"
    assert landing is not None and landing[0] > 1.0 and landing[1] < 1.0, "Expected landing squash"


def test_dash_generates_afterimages_and_moves() -> None:
    rng = random.Random(22)
    particles = ParticleSystem()
    agent = CharacterAgent(spec=BUILTIN_SPECS[2], x=0.25, depth=0.5, facing=1)
    start_x = agent.x
    agent.set_action("dash", duration=1.2, rng=rng, particles=particles)
    for _ in range(12):
        agent.step(0.05, rng, particles=particles)
    assert abs(agent.x - start_x) > 0.08
    assert len(agent.afterimages) > 0, "Expected dash to leave afterimage ghosts"


def test_particle_system_render_and_expiry() -> None:
    particles = ParticleSystem()
    particles.emit_lightning_slash(0.5, 0.7, facing=1, burst=True)
    particles.emit_star_spell(0.5, 0.7, burst=True)
    assert len(particles.particles) > 5

    base = np.zeros((48, 80, 3), dtype=np.uint8)
    canvas = base.copy()
    particles.render(canvas, layer="bg")
    particles.render(canvas, layer="fg")
    assert not np.array_equal(base, canvas), "Particles did not paint onto canvas"

    for _ in range(40):
        particles.step(0.1)
    assert len(particles.particles) == 0, "Expected all particles to expire after 4s"


def test_social_interaction_triggers_paired_actions_and_emotes() -> None:
    rng = random.Random(33)
    particles = ParticleSystem()
    a = CharacterAgent(spec=BUILTIN_SPECS[0], x=0.48, depth=0.5, facing=1)
    b = CharacterAgent(spec=BUILTIN_SPECS[1], x=0.52, depth=0.5, facing=-1)
    update_agent_interactions([a, b], 0.05, rng, particles=particles)

    assert a.emote is not None and b.emote == a.emote
    assert a.action in ("wave", "jump", "dance", "dash")
    assert b.action in ("wave", "jump", "dance")
    assert len(particles.particles) > 0


def test_all_12_characters_actions_and_expressions() -> None:
    assert len(BUILTIN_SPECS) == 12
    for spec in BUILTIN_SPECS:
        defn = roster.get(spec.id)
        assert defn is not None
        char = defn.character()
        shape = (64, char.canvas_size(64)[1], 4)
        for act in ACTIONS:
            spr = char.render(RenderState(action=act, t=0.25, progress=0.45, blink_seed=0.5))
            assert spr.shape == shape and np.any(spr[:, :, 3] > 0), f"{spec.id} {act}"
        neutral = char.render(RenderState(action="idle", t=0.6, expression="neutral", blink_seed=0.9))
        changed = 0
        for expr in EXPRESSIONS:
            spr = char.render(RenderState(action="idle", t=0.6, expression=expr, blink_seed=0.9))
            assert spr.shape == shape and np.any(spr[:, :, 3] > 0), f"{spec.id} {expr}"
            changed += int(not np.array_equal(spr, neutral))
        assert changed >= 3, f"{spec.id} face barely reacts to expressions"


def test_frames_are_cached_per_animation_step() -> None:
    char = roster.get("kitsune").character()
    a = char.render(RenderState(action="idle", t=0.50, blink_seed=0.5))
    hits, misses = char.cache.hits, char.cache.misses
    # Animation runs on a fixed number of steps per loop, so a nearby time is the same frame.
    b = char.render(RenderState(action="idle", t=0.51, blink_seed=0.5))
    assert (char.cache.hits, char.cache.misses) == (hits + 1, misses)
    assert np.array_equal(a, b)
    # Callers own what they get back: scribbling on a frame must not poison the cache.
    b[:] = 0
    assert np.array_equal(a, char.render(RenderState(action="idle", t=0.50, blink_seed=0.5)))


def test_lighting_changes_sprite_rgb() -> None:
    neutral = render_native_sprite("kitsune", t=0.1, action="idle", light=NEUTRAL_LIGHT)
    cyber = render_native_sprite("kitsune", t=0.1, action="idle", light=scene_light("cyber"))
    beach = render_native_sprite("kitsune", t=0.1, action="idle", light=scene_light("beach"))
    assert not np.array_equal(neutral, cyber)
    assert not np.array_equal(cyber, beach)


def test_all_character_particle_emitters_render_and_expire() -> None:
    for spec in BUILTIN_SPECS:
        ps = ParticleSystem()
        emit_character_vfx(spec.id, 0.5, 0.8, facing=1, particles=ps, burst=True)
        assert len(ps.particles) > 0, f"{spec.id} emitted no particles"
        canvas = np.zeros((96, 160, 3), dtype=np.uint8)
        before = canvas.copy()
        ps.render(canvas, layer="bg")
        ps.render(canvas, layer="fg")
        assert not np.array_equal(before, canvas), f"{spec.id} particles did not draw"
        for _ in range(40):
            ps.step(0.1)
        assert len(ps.particles) == 0


def test_companion_motions_reach_the_screen() -> None:
    """The stage must draw what the companion asks for, not fall back to idle."""
    for spec in BUILTIN_SPECS:
        def draw(action: str) -> np.ndarray:
            return spec.render_sprite(
                target_h=64, t=0.4, walking=False, special=0.0, facing=1, action=action,
                action_progress=0.5, expression="calm",
            )

        idle = draw("idle")
        for action in ("slump", "stretch", "high_five"):
            assert not np.array_equal(draw(action), idle), (spec.id, action)
