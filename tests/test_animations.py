"""Tests for 32x32 retro pixel-art sprites, jump/dash physics, ParticleSystem, and social interactions."""

from __future__ import annotations

import random

import numpy as np

from anime_stage.characters import (
    BUILTIN_SPECS,
    CharacterAgent,
    update_agent_interactions,
)
from anime_stage.particles import ParticleSystem
from anime_stage.pixel_sprites import ACTIONS, SPRITE_H, SPRITE_W, render_pixel_character
from anime_stage.sprites import BASE_H, BASE_W, render_builtin_sprite


def test_all_builtin_characters_render_crisp_32x32_pixel_sprites() -> None:
    assert (BASE_W, BASE_H) == (SPRITE_W, SPRITE_H) == (32, 32)
    for spec in BUILTIN_SPECS:
        native = render_pixel_character(spec.id, t=0.1, action="idle")
        assert native.shape == (32, 32, 4) and native.dtype == np.uint8
        assert np.any(native[:, :, 3] > 0), f"{spec.id} rendered empty sprite"
        # Crisp dark retro pixel outline present on every built-in sprite.
        dark_outline = (
            (native[:, :, 0] <= 26)
            & (native[:, :, 1] <= 26)
            & (native[:, :, 2] <= 58)
            & (native[:, :, 3] == 255)
        )
        assert int(np.sum(dark_outline)) >= 20, f"{spec.id} missing crisp pixel outline"


def test_multiframe_animation_and_all_nine_actions() -> None:
    for spec in BUILTIN_SPECS:
        idle = render_builtin_sprite(spec.id, target_h=64, t=0.1, action="idle")
        assert idle.shape == (64, 64, 4)
        for action in ACTIONS:
            spr = render_builtin_sprite(spec.id, target_h=64, t=0.1, action=action)
            assert spr.ndim == 3 and spr.shape[2] == 4 and spr.dtype == np.uint8
            assert np.any(spr[:, :, 3] > 0), f"{spec.id} action={action} produced empty sprite"

        for distinct_action in ("signature", "dance", "sleep", "dash"):
            other = render_builtin_sprite(spec.id, target_h=64, t=0.1, action=distinct_action)
            assert not np.array_equal(idle, other), (
                f"{spec.id} action={distinct_action} looked identical to idle"
            )

        # True multi-frame animation across time t for active actions.
        for anim_act in ("walk", "dance", "signature"):
            f_a = render_pixel_character(spec.id, t=0.0, action=anim_act)
            f_b = render_pixel_character(spec.id, t=0.16, action=anim_act)
            assert not np.array_equal(f_a, f_b), (
                f"{spec.id} action={anim_act} did not animate between frames"
            )


def test_jump_physics_squash_and_landing_dust() -> None:
    rng = random.Random(11)
    particles = ParticleSystem()
    agent = CharacterAgent(spec=BUILTIN_SPECS[0], x=0.5, depth=0.5)
    agent.set_action("jump", duration=1.5, rng=rng, particles=particles)
    assert len(particles.particles) > 0, "Expected takeoff dust particles"

    max_y = 0.0
    for _ in range(40):
        agent.step(0.03, rng, particles=particles)
        max_y = max(max_y, agent.y_offset)
    assert max_y > 0.05, f"Expected airborne arc, max y_offset was {max_y}"
    assert agent.y_offset == 0.0, "Expected agent to return to ground after jump"
    assert agent.squash_x > 1.0 and agent.squash_y < 1.0, "Expected landing squash"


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
