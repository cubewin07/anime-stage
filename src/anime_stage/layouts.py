"""Full-bleed Stage and Grid layout compositors with retro pixel shadows and VFX."""

from __future__ import annotations

import math
from typing import Dict, List, Optional, Tuple

import numpy as np

from anime_stage.characters import AFTERIMAGE_TINTS, CharacterAgent, CharacterSpec
from anime_stage.engine.character import BODY_FRACTION, DESIGN_HEIGHT
from anime_stage.engine.egg import render_egg
from anime_stage.engine.palette import NEUTRAL_LIGHT, Light
from anime_stage.particles import ParticleSystem
from anime_stage.scenes import SCENES, draw_foreground, render_backdrop, render_scene
from anime_stage.sprites import (
    alpha_blit,
    alpha_blit_tinted,
    cover_crop_resize,
    draw_emote,
    draw_speech_bubble_icon,
    hop,
    resting_bounds,
)

_STATELESS_GRID_ACTIONS = ("dance", "signature", "jump", "walk", "wave")


def scene_light(scene_id: str) -> Light:
    """Build character rim + ambient Light from the active scene's metadata."""
    meta = SCENES.get(scene_id, SCENES["sakura"])
    return Light(key=meta.key_light, direction=meta.light_dir, ambient=meta.ambient)


def snap_pixel_sprite_height(desired_h: int, max_h: int) -> int:
    """Clamp a sprite height and round it to an even pixel count.

    Built-in characters are rasterised natively at any height, so there is no "clean
    scale" to snap to any more; even heights simply keep the sprite cache small while a
    window is being resized.
    """
    h = max(12, min(max_h, desired_h))
    return max(12, h - (h % 2))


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


def _record_boxes(
    agent: CharacterAgent, cx: int, foot_y: int, sw: int, sh: int, width: int, height: int
) -> None:
    """Note where the resting figure is, for bubbles and names. Jumps and poses do not move it."""
    left, right, top = resting_bounds(agent.spec.id) if agent.spec.kind == "builtin" else (0.0, 1.0, 0.0)
    if agent.facing < 0:
        left, right = 1.0 - right, 1.0 - left
    x0, y0 = cx - sw // 2, foot_y - sh + 1
    agent.sprite_box = (
        max(0, min(width - 1, int(x0 + left * sw))),
        max(0, min(height - 1, int(y0 + top * sh))),
        max(1, min(width, int(math.ceil(x0 + right * sw)))),
        max(1, min(height, foot_y + 1)),
    )
    agent.region_box = (0, 0, width, height)


def _footprint(spec: CharacterSpec) -> float:
    """Half the width of a character's shadow, as a fraction of the sprite height."""
    if spec.kind != "builtin":
        return 0.24
    left, right, _ = resting_bounds(spec.id)
    return max(0.20, min(0.36, (right - left) * 0.48))


def _render_egg_into_canvas(
    canvas: np.ndarray, agent: CharacterAgent, sprite_h: int, horizon_y: int, floor_span: int, light: Light
) -> None:
    from anime_stage import roster

    height, width, _ = canvas.shape
    defn = roster.get(agent.spec.id)
    egg = render_egg(defn.accent if defn is not None else (255, 220, 140), sprite_h, agent.egg or 0.0, light)
    sh, sw = egg.shape[:2]
    cx = int(round(agent.x * width))
    foot_y = min(height - 2, horizon_y + int(round(agent.depth * floor_span)))
    agent.ground_y_norm = foot_y / max(1, height)
    _draw_ground_shadow(canvas, cx, min(height - 1, foot_y + 1), max(2, sh // 5), max(1, sh // 22))
    alpha_blit(canvas, egg, cx - sw // 2, foot_y - sh + 1)
    _record_boxes(agent, cx, foot_y, sw, sh, width, height)
    agent.bubble_px = None


def _render_agent_into_canvas(
    canvas: np.ndarray,
    agent: CharacterAgent,
    base_sprite_h: int,
    horizon_y: int,
    floor_span: int,
    width: int,
    height: int,
    t: float,
    chatter_icons: bool = False,
    light: Light = NEUTRAL_LIGHT,
) -> None:
    """Render an agent's pixel contact shadow, afterimages, animated sprite, and emote."""
    # Characters nearer the camera (deeper on the floor) are drawn a little larger. Every
    # sprite is rasterised at its own size, so all of them share the canvas pixel grid.
    depth_scale = 0.88 + 0.24 * max(0.0, min(1.0, agent.depth))
    raw_h = max(12, min(height - 2, int(round(base_sprite_h * depth_scale))))
    sprite_h = (
        snap_pixel_sprite_height(raw_h, height - 2)
        if agent.spec.kind == "builtin"
        else raw_h
    )
    if agent.egg is not None:
        _render_egg_into_canvas(canvas, agent, sprite_h, horizon_y, floor_span, light)
        return
    special_amt = min(1.0, agent.special_timer / 1.6) if agent.special_timer > 0 else 0.0
    body = agent.performer
    unit = body.character.unit(sprite_h) if body is not None else sprite_h * BODY_FRACTION / DESIGN_HEIGHT
    agent.fit_stage(width / unit, height / unit)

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
        expression=agent.face,
        light=light,
        talk=agent.lips,
        live=agent.perform(),
    )
    sh, sw = sprite.shape[:2]
    cx = int(round(agent.x * width))
    foot_y = min(height - 2, horizon_y + int(round(agent.depth * floor_span)))
    agent.ground_y_norm = foot_y / max(1, height)

    # Compact pixel contact shadow directly beneath the feet.
    height_shrink = max(0.45, 1.0 - agent.y_offset * 2.2)
    shadow_rx = max(2, int(round(sh * _footprint(agent.spec) * height_shrink)))
    shadow_ry = max(1, int(round(sh * 0.045 * height_shrink)))
    _draw_ground_shadow(
        canvas, cx, min(height - 1, foot_y + 1), shadow_rx, shadow_ry, intensity=0.28 * height_shrink
    )

    if agent.afterimages:
        tint = AFTERIMAGE_TINTS.get(agent.spec.id, (160, 225, 255))
        for ax, ay, af, aa, look in agent.afterimages:
            ghost = look if look is not None else sprite if af == agent.facing else sprite[:, ::-1]
            gh, gw = ghost.shape[:2]
            gx = int(round(ax * width)) - gw // 2
            gy = foot_y - int(round(ay * height)) - gh + 1
            alpha_blit_tinted(canvas, ghost, gx, gy, alpha_scale=aa * 0.65, tint_rgb=tint)
    agent.last_sprite = sprite

    lift_px = int(round(agent.y_offset * height))
    top_y = foot_y - lift_px - sh + 1
    left_x = cx - sw // 2
    alpha_blit(canvas, sprite, left_x, top_y)
    _record_boxes(agent, cx, foot_y, sw, sh, width, height)
    # Head-top anchor (canvas px) for chatter bubbles; sprites leave ~20% headroom.
    agent.bubble_px = (cx, max(0, top_y + sh // 5))

    if agent.emote and agent.emote_timer > 0:
        emote_y = max(4, top_y + sh // 14)
        draw_emote(canvas, agent.emote, cx, emote_y, scale=max(1, sh // 60))
    elif chatter_icons and agent.chatter:
        from anime_stage import roster

        defn = roster.get(agent.spec.id)
        accent = defn.accent if defn is not None else (240, 236, 255)
        bubble_y = max(4, top_y + sh // 9)
        draw_speech_bubble_icon(canvas, cx, bubble_y, scale=max(1, sh // 60), accent=accent)


def render_stage_frame(
    agents: List[CharacterAgent],
    scene_id: str,
    width: int,
    height: int,
    t: float,
    particles: Optional[ParticleSystem] = None,
    chatter_icons: bool = False,
) -> np.ndarray:
    """Render all selected characters and world VFX on one full-bleed animated stage."""
    canvas = render_backdrop(scene_id, height, width, t)
    if particles is not None:
        particles.render(canvas, layer="bg")

    if not agents:
        draw_foreground(scene_id, canvas, t)
        if particles is not None:
            particles.render(canvas, layer="fg")
        return canvas

    meta = SCENES.get(scene_id, SCENES["sakura"])
    n = len(agents)
    scale_factor = 0.70 if n <= 3 else max(0.42, 0.67 - (n - 3) * 0.04)
    base_sprite_h = max(14, int(round(height * scale_factor)))
    horizon_y = int(height * meta.ground_ratio)
    floor_span = max(2, height - horizon_y - 3)

    light = scene_light(scene_id)
    for agent in sorted(agents, key=lambda a: a.depth):
        _render_agent_into_canvas(
            canvas, agent, base_sprite_h, horizon_y, floor_span, width, height, t,
            chatter_icons=chatter_icons,
            light=light,
        )

    # Scene foreground (framing + weather) sits in front of the characters.
    draw_foreground(scene_id, canvas, t)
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
                    # The clip fills its panel, so names and bubbles go to the panel's edges.
                    panel_agents[cur_idx].sprite_box = panel_agents[cur_idx].region_box = (x0, y0, x1, y1)
            else:
                panel_scene = spec.default_scene if count > 1 else scene_id
                panel = render_backdrop(panel_scene, cell_h, cell_w, local_t)
                meta = SCENES.get(panel_scene, SCENES["sakura"])
                light = scene_light(panel_scene)

                if panel_agents is not None and cur_idx < len(panel_agents):
                    p_agent = panel_agents[cur_idx]
                    p_part = (
                        panel_particles[cur_idx]
                        if panel_particles is not None and cur_idx < len(panel_particles)
                        else None
                    )
                    if p_part is not None:
                        p_part.render(panel, layer="bg")
                    desired_h = max(12, int(round(cell_h * 0.72)))
                    horizon_y = min(cell_h - 3, int(round(cell_h * (meta.ground_ratio + 0.12))))
                    _render_agent_into_canvas(
                        panel, p_agent, desired_h, horizon_y, 2, cell_w, cell_h, t, light=light
                    )
                    if p_agent.sprite_box is not None:  # from the panel to the whole canvas
                        bx0, by0, bx1, by1 = p_agent.sprite_box
                        p_agent.sprite_box = (bx0 + x0, by0 + y0, bx1 + x0, by1 + y0)
                    p_agent.region_box = (x0, y0, x1, y1)
                    draw_foreground(panel_scene, panel, local_t)
                    if p_part is not None:
                        p_part.render(panel, layer="fg")
                else:
                    cycle_act = _STATELESS_GRID_ACTIONS[
                        (int(local_t / 2.2) + cur_idx) % len(_STATELESS_GRID_ACTIONS)
                    ]
                    if special_amt > 0.0:
                        cycle_act = "special"
                    sprite_h = snap_pixel_sprite_height(
                        max(12, int(round(cell_h * 0.72))), max(12, cell_h - 2)
                    )
                    sprite = spec.render_sprite(
                        target_h=sprite_h,
                        t=local_t,
                        walking=(cycle_act == "walk"),
                        special=special_amt,
                        facing=1 if (idx % 2 == 1) else -1,
                        action=cycle_act,
                        light=light,
                    )
                    sh, sw = sprite.shape[:2]
                    foot_y = min(cell_h - 3, int(round(cell_h * (meta.ground_ratio + 0.14))))
                    jump_lift = int(round(hop(local_t)[1] * cell_h * 0.10)) if cycle_act == "jump" else 0
                    _draw_ground_shadow(
                        panel,
                        cell_w // 2,
                        min(cell_h - 1, foot_y + 1),
                        max(2, int(round(sh * 0.24))),
                        max(1, int(round(sh * 0.045))),
                        intensity=0.28,
                    )
                    alpha_blit(panel, sprite, (cell_w - sw) // 2, foot_y - jump_lift - sh + 1)
                    draw_foreground(panel_scene, panel, local_t)

            canvas[y0:y1, x0:x1] = panel

            if c > 0 and x0 < width:
                canvas[y0:y1, x0] = np.array([18, 16, 36], dtype=np.uint8)
        if r > 0 and y0 < height:
            canvas[y0, :] = np.array([18, 16, 36], dtype=np.uint8)

    return canvas


def chatter_overlays(
    agents: List[CharacterAgent],
    canvas_w: int,
    canvas_h: int,
    cols: int,
    rows: int,
) -> List[Tuple[int, int, str, Tuple[int, int, int], Optional[Tuple[int, int, int]]]]:
    """Speech-bubble text overlays (terminal cells) above each chatting agent on the stage.

    The stage canvas fills the terminal, so canvas pixels map linearly onto cells. Bubbles
    are pushed apart so neighbours never overlap on the same row.
    """
    from anime_stage import roster

    out = []
    taken: Dict[int, List[Tuple[int, int]]] = {}
    for agent in sorted(agents, key=lambda a: a.x):
        if not agent.chatter or agent.bubble_px is None or canvas_w <= 0 or canvas_h <= 0:
            continue
        px, py = agent.bubble_px
        text = f" {agent.chatter} "
        if len(text) > cols:
            continue
        col = int(px * cols / canvas_w) - len(text) // 2
        col = max(0, min(cols - len(text), col))
        start_row = max(0, int(py * rows / canvas_h) - 2)
        row = start_row
        # Bump upward until this row segment is free so bubbles never overlap.
        while row >= 0 and any(not (col + len(text) <= c0 or col >= c1) for c0, c1 in taken.get(row, [])):
            row -= 1
        if row < 0:
            continue
        taken.setdefault(row, []).append((col, col + len(text)))
        defn = roster.get(agent.spec.id)
        accent = defn.accent if defn is not None else (240, 236, 255)
        bg = tuple(int(c * 0.35 + 250 * 0.65) for c in accent)
        out.append((row, col, text, (30, 22, 48), bg))
    return out
