"""Full-bleed Stage and Grid layout compositors filling 100% of the terminal."""

from __future__ import annotations

import math
from typing import List, Tuple

import numpy as np

from anime_stage.characters import CharacterAgent, CharacterSpec
from anime_stage.scenes import SCENES, render_scene
from anime_stage.sprites import alpha_blit, cover_crop_resize, draw_emote


def _draw_ground_shadow(canvas: np.ndarray, cx: int, cy: int, rx: int, ry: int) -> None:
    """Blend a soft dark elliptical shadow beneath a character on the ground."""
    h, w, _ = canvas.shape
    x0 = max(0, cx - rx)
    x1 = min(w, cx + rx + 1)
    y0 = max(0, cy - ry)
    y1 = min(h, cy + ry + 1)
    if x1 <= x0 or y1 <= y0:
        return
    yy, xx = np.ogrid[y0:y1, x0:x1]
    norm = ((xx - cx) / max(1.0, rx)) ** 2 + ((yy - cy) / max(1.0, ry)) ** 2
    mask = norm <= 1.0
    patch = canvas[y0:y1, x0:x1]
    dark = (patch.astype(np.float32) * 0.45).astype(np.uint8)
    patch[mask] = dark[mask]


def compute_grid_dimensions(count: int, width: int, height: int) -> Tuple[int, int]:
    """Choose (rows, cols) that best fills (height, width) pixels for `count` items."""
    if count <= 1:
        return 1, 1

    best_score = float("inf")
    best_rc = (1, count)
    target_aspect = 1.25  # Slightly wide panels look great for full-bleed anime scenes.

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


def render_stage_frame(
    agents: List[CharacterAgent],
    scene_id: str,
    width: int,
    height: int,
    t: float,
) -> np.ndarray:
    """Render all selected characters roaming together on one full-bleed animated stage."""
    canvas = render_scene(scene_id, height, width, t)
    if not agents:
        return canvas

    meta = SCENES.get(scene_id, SCENES["sakura"])
    n = len(agents)
    # Scale characters generously so they occupy the full terminal stage cleanly.
    scale_factor = 0.62 if n == 1 else (0.55 if n <= 3 else max(0.38, 0.58 - (n - 3) * 0.04))
    base_sprite_h = max(14, int(round(height * scale_factor)))

    horizon_y = int(height * meta.ground_ratio)
    floor_span = max(2, height - horizon_y - 2)

    ordered = sorted(agents, key=lambda a: a.depth)
    for agent in ordered:
        depth_scale = 0.88 + agent.depth * 0.22
        sprite_h = max(12, min(height - 2, int(round(base_sprite_h * depth_scale))))
        special_amt = min(1.0, agent.special_timer / 1.6) if agent.special_timer > 0 else 0.0
        sprite = agent.spec.render_sprite(
            target_h=sprite_h,
            t=t + agent.phase,
            walking=agent.walking,
            special=special_amt,
            facing=agent.facing,
        )
        sh, sw = sprite.shape[:2]
        cx = int(round(agent.x * width))
        foot_y = min(height - 1, horizon_y + int(round(agent.depth * floor_span)))
        top_y = foot_y - sh
        left_x = cx - sw // 2

        _draw_ground_shadow(canvas, cx, foot_y, max(4, sw // 3), max(1, sh // 12))
        alpha_blit(canvas, sprite, left_x, top_y)

        if agent.emote and agent.emote_timer > 0:
            emote_y = max(4, top_y - max(3, sh // 8))
            draw_emote(canvas, agent.emote, cx, emote_y, scale=max(1, sh // 34))

    return canvas


def render_grid_frame(
    specs: List[CharacterSpec],
    scene_id: str,
    width: int,
    height: int,
    t: float,
    special_timer: float = 0.0,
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
        # Stretch the last row's cells evenly across 100% width so no dead space exists.
        x_edges = [int(round(c * width / row_cols)) for c in range(row_cols + 1)]

        for c in range(row_cols):
            x0, x1 = x_edges[c], x_edges[c + 1]
            cell_w = max(1, x1 - x0)
            spec = specs[idx]
            idx += 1

            local_t = t + idx * 0.7
            if spec.kind == "custom":
                raw = spec.sample_custom_frame(local_t)
                panel = cover_crop_resize(raw, cell_w, cell_h)
            else:
                panel_scene = spec.default_scene if count > 1 else scene_id
                panel = render_scene(panel_scene, cell_h, cell_w, local_t)
                sprite_h = max(12, int(round(cell_h * 0.74)))
                sprite = spec.render_sprite(
                    target_h=sprite_h,
                    t=local_t,
                    walking=(int(local_t / 2.2) % 2 == 0),
                    special=special_amt,
                    facing=1 if (idx % 2 == 1) else -1,
                )
                sh, sw = sprite.shape[:2]
                meta = SCENES.get(panel_scene, SCENES["sakura"])
                foot_y = min(cell_h - 1, int(round(cell_h * (meta.ground_ratio + 0.11))))
                _draw_ground_shadow(panel, cell_w // 2, foot_y, max(3, sw // 3), max(1, sh // 12))
                alpha_blit(panel, sprite, (cell_w - sw) // 2, foot_y - sh)

            canvas[y0:y1, x0:x1] = panel

            # Draw crisp 1px dark-indigo panel divider between adjacent cells.
            if c > 0 and x0 < width:
                canvas[y0:y1, x0] = np.array([18, 16, 36], dtype=np.uint8)
        if r > 0 and y0 < height:
            canvas[y0, :] = np.array([18, 16, 36], dtype=np.uint8)

    return canvas
