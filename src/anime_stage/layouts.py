"""Full-bleed Stage and Grid layout compositors with retro pixel shadows and VFX."""

from __future__ import annotations

import math
from typing import List, Optional, Tuple

import numpy as np

from anime_stage.characters import AFTERIMAGE_TINTS, CharacterAgent, CharacterSpec
from anime_stage.particles import ParticleSystem
from anime_stage.pixel_sprites import buddy_bounds
from anime_stage.scenes import SCENES, render_scene
from anime_stage.sprites import BASE_H, BASE_W, alpha_blit, alpha_blit_tinted, cover_crop_resize, draw_emote

_STATELESS_GRID_ACTIONS = ("dance", "signature", "jump", "walk", "wave")


def snap_pixel_sprite_height(desired_h: int, max_h: int) -> int:
    """Snap built-in pixel sprite height to clean integer multiples of 32 when close."""
    desired_h = max(12, desired_h)
    candidates = [BASE_H * k for k in range(1, 7) if BASE_H * k <= max_h]
    if candidates:
        best = min(candidates, key=lambda h: abs(h - desired_h))
        if desired_h * 0.65 <= best <= desired_h * 1.32:
            return best
    return max(12, min(max_h, desired_h))


def _draw_ground_shadow(
    canvas: np.ndarray, cx: int, cy: int, rx: int, ry: int, intensity: float = 0.28
) -> None:
    """Paint a compact pixel-art contact shadow with checkerboard-dithered edge."""
    h, w, _ = canvas.shape
    x0 = max(0, cx - rx)
    x1 = min(w, cx + rx + 1)
    y0 = max(0, cy - ry)
    y1 = min(h, cy + ry + 1)
    if x1 <= x0 or y1 <= y0:
        return
    yy, xx = np.ogrid[y0:y1, x0:x1]
    norm = ((xx - cx) / max(1.0, rx)) ** 2 + ((yy - cy) / max(1.0, ry)) ** 2
    inner = norm <= 0.56
    checker = ((xx + yy) & 1) == 0
    mask = inner | ((norm <= 1.0) & checker)
    patch = canvas[y0:y1, x0:x1]
    dark = (patch.astype(np.float32) * max(0.35, min(0.92, 1.0 - intensity))).astype(np.uint8)
    patch[mask] = dark[mask]


def _opaque_box(
    sprite: np.ndarray, left_x: int, top_y: int, width: int, height: int
) -> Optional[Tuple[int, int, int, int]]:
    """Tight (x0, y0, x1, y1) canvas bounds of a sprite's visible pixels, or None."""
    alpha = sprite[:, :, 3] > 0
    rows_any = np.flatnonzero(alpha.any(axis=1))
    cols_any = np.flatnonzero(alpha.any(axis=0))
    if rows_any.size == 0 or cols_any.size == 0:
        return None
    x0 = max(0, left_x + int(cols_any[0]))
    y0 = max(0, top_y + int(rows_any[0]))
    x1 = min(width, left_x + int(cols_any[-1]) + 1)
    y1 = min(height, top_y + int(rows_any[-1]) + 1)
    if x1 <= x0 or y1 <= y0:
        return None
    return x0, y0, x1, y1


def _anchor_box(
    agent: CharacterAgent, sprite: np.ndarray, left_x: int, top_y: int, width: int, height: int
) -> Optional[Tuple[int, int, int, int]]:
    """Where UI attached to this sprite should anchor, stable across companion poses."""
    sh, sw = sprite.shape[:2]
    if agent.buddy_pose is not None and agent.spec.kind == "builtin":
        bx0, by0, bx1, by1 = buddy_bounds(agent.spec.id)
        if agent.facing < 0:
            bx0, bx1 = BASE_W - bx1, BASE_W - bx0
        kx, ky = sw / BASE_W, sh / BASE_H
        x0 = max(0, left_x + int(math.floor(bx0 * kx)))
        y0 = max(0, top_y + int(math.floor(by0 * ky)))
        x1 = min(width, left_x + int(math.ceil(bx1 * kx)))
        y1 = min(height, top_y + int(math.ceil(by1 * ky)))
        return (x0, y0, x1, y1) if x1 > x0 and y1 > y0 else None
    if agent.buddy_pose is not None:
        # Custom clips change shape every frame; anchor to the whole clip instead.
        x0, y0 = max(0, left_x), max(0, top_y)
        x1, y1 = min(width, left_x + sw), min(height, top_y + sh)
        return (x0, y0, x1, y1) if x1 > x0 and y1 > y0 else None
    return _opaque_box(sprite, left_x, top_y, width, height)


def compute_grid_dimensions(count: int, width: int, height: int) -> Tuple[int, int]:
    """Choose (rows, cols) that best fills (height, width) pixels for `count` items."""
    if count <= 1:
        return 1, 1

    best_score = float("inf")
    best_rc = (1, count)
    target_aspect = 1.25

    for rows in range(1, count + 1):
        cols = math.ceil(count / rows)
        cell_w = width / cols
        cell_h = height / rows
        aspect = cell_w / max(1.0, cell_h)
        empty_slots = rows * cols - count
        score = abs(math.log(max(0.1, aspect / target_aspect))) + empty_slots * 0.28
        if score < best_score:
            best_score = score
            best_rc = (rows, cols)
    return best_rc


def _render_agent_into_canvas(
    canvas: np.ndarray,
    agent: CharacterAgent,
    base_sprite_h: int,
    horizon_y: int,
    floor_span: int,
    width: int,
    height: int,
    t: float,
) -> None:
    """Render an agent's pixel contact shadow, afterimages, animated sprite, and emote."""
    depth_scale = 0.90 + agent.depth * 0.16
    raw_h = max(12, min(height - 2, int(round(base_sprite_h * depth_scale))))
    sprite_h = (
        snap_pixel_sprite_height(raw_h, height - 2)
        if agent.spec.kind == "builtin"
        else raw_h
    )
    special_amt = min(1.0, agent.special_timer / 1.6) if agent.special_timer > 0 else 0.0

    sprite = agent.spec.render_sprite(
        target_h=sprite_h,
        t=t + agent.phase,
        walking=agent.walking,
        special=special_amt,
        facing=agent.facing,
        action=agent.action,
        action_progress=agent.action_progress,
        squash_x=agent.squash_x,
        squash_y=agent.squash_y,
        buddy_pose=agent.buddy_pose,
        egg_stage=agent.egg_stage,
    )
    sh, sw = sprite.shape[:2]
    cx = int(round(agent.x * width))
    foot_y = min(height - 2, horizon_y + int(round(agent.depth * floor_span)))
    agent.ground_y_norm = foot_y / max(1, height)

    # Compact pixel contact shadow directly beneath the feet.
    height_shrink = max(0.45, 1.0 - agent.y_offset * 2.2)
    shadow_rx = max(2, int(round(sw * 0.25 * height_shrink)))
    shadow_ry = max(1, int(round(sh * 0.045 * height_shrink)))
    _draw_ground_shadow(
        canvas, cx, min(height - 1, foot_y + 1), shadow_rx, shadow_ry, intensity=0.28 * height_shrink
    )

    if agent.afterimages:
        tint = AFTERIMAGE_TINTS.get(agent.spec.id, (160, 225, 255))
        for ax, ay, af, aa in agent.afterimages:
            ghost = sprite if af == agent.facing else sprite[:, ::-1]
            gx = int(round(ax * width)) - sw // 2
            gy = foot_y - int(round(ay * height)) - sh + 1
            alpha_blit_tinted(canvas, ghost, gx, gy, alpha_scale=aa * 0.65, tint_rgb=tint)

    lift_px = int(round(agent.y_offset * height))
    top_y = foot_y - lift_px - sh + 1
    left_x = cx - sw // 2
    alpha_blit(canvas, sprite, left_x, top_y)
    agent.sprite_box = _anchor_box(agent, sprite, left_x, top_y, width, height)
    agent.region_box = (0, 0, width, height)

    if agent.emote and agent.emote_timer > 0:
        emote_y = max(4, top_y - max(3, sh // 9))
        draw_emote(canvas, agent.emote, cx, emote_y, scale=max(1, sh // 32))


def render_stage_frame(
    agents: List[CharacterAgent],
    scene_id: str,
    width: int,
    height: int,
    t: float,
    particles: Optional[ParticleSystem] = None,
) -> np.ndarray:
    """Render all selected characters and world VFX on one full-bleed animated stage."""
    canvas = render_scene(scene_id, height, width, t)
    if particles is not None:
        particles.render(canvas, layer="bg")

    if not agents:
        if particles is not None:
            particles.render(canvas, layer="fg")
        return canvas

    meta = SCENES.get(scene_id, SCENES["sakura"])
    n = len(agents)
    scale_factor = 0.58 if n <= 3 else max(0.36, 0.56 - (n - 3) * 0.05)
    base_sprite_h = max(14, int(round(height * scale_factor)))
    horizon_y = int(height * meta.ground_ratio)
    floor_span = max(2, height - horizon_y - 3)

    for agent in sorted(agents, key=lambda a: a.depth):
        _render_agent_into_canvas(
            canvas, agent, base_sprite_h, horizon_y, floor_span, width, height, t
        )

    if particles is not None:
        particles.render(canvas, layer="fg")
    return canvas


def render_grid_frame(
    specs: List[CharacterSpec],
    scene_id: str,
    width: int,
    height: int,
    t: float,
    special_timer: float = 0.0,
    panel_agents: Optional[List[CharacterAgent]] = None,
    panel_particles: Optional[List[ParticleSystem]] = None,
) -> np.ndarray:
    """Tile 100% of the terminal into an edge-to-edge full-bleed mosaic of characters."""
    if not specs:
        return render_scene(scene_id, height, width, t)

    count = len(specs)
    rows, cols = compute_grid_dimensions(count, width, height)
    canvas = np.zeros((height, width, 3), dtype=np.uint8)

    y_edges = [int(round(r * height / rows)) for r in range(rows + 1)]
    special_amt = min(1.0, special_timer / 1.6) if special_timer > 0 else 0.0

    idx = 0
    for r in range(rows):
        y0, y1 = y_edges[r], y_edges[r + 1]
        cell_h = max(1, y1 - y0)
        remaining = count - idx
        row_cols = min(cols, remaining)
        if row_cols <= 0:
            break
        x_edges = [int(round(c * width / row_cols)) for c in range(row_cols + 1)]

        for c in range(row_cols):
            x0, x1 = x_edges[c], x_edges[c + 1]
            cell_w = max(1, x1 - x0)
            spec = specs[idx]
            cur_idx = idx
            idx += 1

            local_t = t + idx * 0.7
            if spec.kind == "custom":
                raw = spec.sample_custom_frame(local_t)
                panel = cover_crop_resize(raw, cell_w, cell_h)
                if panel_agents is not None and cur_idx < len(panel_agents):
                    # A full-bleed clip has no sprite to anchor to: use the panel.
                    panel_agents[cur_idx].sprite_box = (x0, y0, x1, y1)
                    panel_agents[cur_idx].region_box = (x0, y0, x1, y1)
            else:
                panel_scene = spec.default_scene if count > 1 else scene_id
                panel = render_scene(panel_scene, cell_h, cell_w, local_t)
                meta = SCENES.get(panel_scene, SCENES["sakura"])

                if panel_agents is not None and cur_idx < len(panel_agents):
                    p_agent = panel_agents[cur_idx]
                    p_part = (
                        panel_particles[cur_idx]
                        if panel_particles is not None and cur_idx < len(panel_particles)
                        else None
                    )
                    if p_part is not None:
                        p_part.render(panel, layer="bg")
                    desired_h = max(12, int(round(cell_h * 0.62)))
                    horizon_y = min(cell_h - 3, int(round(cell_h * (meta.ground_ratio + 0.12))))
                    _render_agent_into_canvas(
                        panel, p_agent, desired_h, horizon_y, 2, cell_w, cell_h, t
                    )
                    # Report the sprite in whole-canvas coordinates for the UI layer.
                    if p_agent.sprite_box is not None:
                        bx0, by0, bx1, by1 = p_agent.sprite_box
                        p_agent.sprite_box = (bx0 + x0, by0 + y0, bx1 + x0, by1 + y0)
                    p_agent.region_box = (x0, y0, x1, y1)
                    if p_part is not None:
                        p_part.render(panel, layer="fg")
                else:
                    cycle_act = _STATELESS_GRID_ACTIONS[
                        (int(local_t / 2.2) + cur_idx) % len(_STATELESS_GRID_ACTIONS)
                    ]
                    if special_amt > 0.0:
                        cycle_act = "special"
                    sprite_h = snap_pixel_sprite_height(
                        max(12, int(round(cell_h * 0.62))), max(12, cell_h - 2)
                    )
                    sprite = spec.render_sprite(
                        target_h=sprite_h,
                        t=local_t,
                        walking=(cycle_act == "walk"),
                        special=special_amt,
                        facing=1 if (idx % 2 == 1) else -1,
                        action=cycle_act,
                    )
                    sh, sw = sprite.shape[:2]
                    foot_y = min(cell_h - 3, int(round(cell_h * (meta.ground_ratio + 0.14))))
                    jump_lift = (
                        int(round(abs(math.sin(local_t * 4.5)) * cell_h * 0.10))
                        if cycle_act == "jump"
                        else 0
                    )
                    _draw_ground_shadow(
                        panel,
                        cell_w // 2,
                        min(cell_h - 1, foot_y + 1),
                        max(2, int(round(sw * 0.25))),
                        max(1, int(round(sh * 0.045))),
                        intensity=0.28,
                    )
                    alpha_blit(panel, sprite, (cell_w - sw) // 2, foot_y - jump_lift - sh + 1)

            canvas[y0:y1, x0:x1] = panel

            if c > 0 and x0 < width:
                canvas[y0:y1, x0] = np.array([18, 16, 36], dtype=np.uint8)
        if r > 0 and y0 < height:
            canvas[y0, :] = np.array([18, 16, 36], dtype=np.uint8)

    return canvas
