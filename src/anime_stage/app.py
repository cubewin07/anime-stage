"""Main animation playback loop and interactive hotkey controller."""

from __future__ import annotations

import random
import time
from typing import List, Optional

from anime_stage.characters import (
    CharacterAgent,
    CharacterRegistry,
    CharacterSpec,
    update_agent_interactions,
)
from anime_stage.layouts import render_grid_frame, render_stage_frame
from anime_stage.picker import run_picker
from anime_stage.scenes import SCENE_ORDER, SCENES
from anime_stage.terminal import HalfBlockRenderer, Overlay, TerminalSession, get_size, read_key


def _help_overlays(
    cols: int,
    rows: int,
    mode: str,
    scene_id: str,
    speed: float,
    specs: List[CharacterSpec],
) -> List[Overlay]:
    """Compact corner keybind overlay shown only when toggled via '?'."""
    names = ", ".join(s.name for s in specs[:3])
    if len(specs) > 3:
        names += f" +{len(specs) - 3}"
    lines = [
        f" Anime Stage [{mode.upper()} · {SCENES[scene_id].name} · {speed:.1f}x] ",
        f" Active: {names} ",
        " p: Picker  l: Stage/Grid  b: Backdrop  Space: Burst ",
        " r: Random  +/-: Speed     ?: Hide Help  q/Esc: Quit  ",
    ]
    width = min(cols - 2, max(len(line) for line in lines))
    overlays: List[Overlay] = []
    for r_idx, line in enumerate(lines):
        if r_idx + 1 >= rows:
            break
        overlays.append((r_idx + 1, 2, line[:width].ljust(width), (242, 244, 255), (24, 20, 44)))
    return overlays


def run_stage(
    registry: CharacterRegistry,
    initial_ids: Optional[List[str]] = None,
    mode: str = "stage",
    scene_id: str = "sakura",
    fps: int = 24,
    open_picker_first: bool = False,
) -> int:
    """Run the full-screen animated anime stage until the user quits."""
    rng = random.Random()
    renderer = HalfBlockRenderer()
    target_fps = max(8, min(60, fps))
    frame_interval = 1.0 / target_fps

    selected_ids = list(initial_ids or [])
    if not selected_ids and not open_picker_first:
        selected_ids = ["kitsune", "neko", "ronin"]

    current_mode = mode if mode in ("stage", "grid") else "stage"
    current_scene = scene_id if scene_id in SCENES else SCENE_ORDER[0]

    with TerminalSession() as session:
        if open_picker_first:
            picked = run_picker(
                session,
                renderer,
                registry,
                initial_selected=selected_ids or ["kitsune", "neko", "ronin"],
                initial_mode=current_mode,
                initial_scene=current_scene,
            )
            if picked is None:
                return 0
            selected_ids = picked.selected_ids
            current_mode = picked.mode
            current_scene = picked.scene_id

        specs = registry.resolve_selection(selected_ids)
        if not specs:
            specs = registry.all()[:1]
        agents = CharacterAgent.create_group(specs, rng=rng)

        speed = 1.0
        show_help = False
        grid_special_timer = 0.0
        sim_time = 0.0
        last_tick = time.monotonic()
        renderer.invalidate()

        while True:
            loop_start = time.monotonic()
            raw_dt = min(0.1, max(0.0, loop_start - last_tick))
            last_tick = loop_start
            dt = raw_dt * speed
            sim_time += dt

            if session.consume_resize():
                renderer.invalidate()

            cols, rows = get_size()
            px_w, px_h = cols, rows * 2

            if current_mode == "stage":
                update_agent_interactions(agents, dt, rng)
                frame = render_stage_frame(agents, current_scene, px_w, px_h, sim_time)
            else:
                grid_special_timer = max(0.0, grid_special_timer - dt)
                frame = render_grid_frame(
                    specs, current_scene, px_w, px_h, sim_time, special_timer=grid_special_timer
                )

            overlays = (
                _help_overlays(cols, rows, current_mode, current_scene, speed, specs)
                if show_help
                else None
            )
            renderer.present(frame, overlays=overlays)

            elapsed = time.monotonic() - loop_start
            wait = max(0.0, frame_interval - elapsed)
            key = read_key(timeout=wait)
            if key is None:
                continue

            if key in ("q", "ESC", "CTRL_C"):
                return 0
            elif key == "p":
                picked = run_picker(
                    session,
                    renderer,
                    registry,
                    initial_selected=[s.id for s in specs],
                    initial_mode=current_mode,
                    initial_scene=current_scene,
                )
                if picked is None:
                    return 0
                specs = registry.resolve_selection(picked.selected_ids) or registry.all()[:1]
                agents = CharacterAgent.create_group(specs, rng=rng)
                current_mode = picked.mode
                current_scene = picked.scene_id
                last_tick = time.monotonic()
                renderer.invalidate()
            elif key == "l":
                current_mode = "grid" if current_mode == "stage" else "stage"
                renderer.invalidate()
            elif key == "b":
                idx = SCENE_ORDER.index(current_scene)
                current_scene = SCENE_ORDER[(idx + 1) % len(SCENE_ORDER)]
            elif key == "SPACE":
                for agent in agents:
                    agent.trigger_special(1.6)
                grid_special_timer = 1.6
            elif key == "r":
                pool = registry.all()
                k = rng.randint(1, min(4, len(pool)))
                specs = rng.sample(pool, k=k)
                agents = CharacterAgent.create_group(specs, rng=rng)
                renderer.invalidate()
            elif key in ("+", "="):
                speed = min(2.5, round(speed + 0.25, 2))
            elif key == "-":
                speed = max(0.5, round(speed - 0.25, 2))
            elif key == "?":
                show_help = not show_help
                renderer.invalidate()
