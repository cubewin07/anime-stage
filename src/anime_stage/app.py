"""Main animation playback loop and interactive hotkey controller."""

from __future__ import annotations

import random
import time
from typing import List, Optional, Union

from anime_stage.characters import (
    CharacterAgent,
    CharacterRegistry,
    CharacterSpec,
    update_agent_interactions,
)
from anime_stage.companion import Companion
from anime_stage.layouts import chatter_overlays, render_grid_frame, render_stage_frame
from anime_stage.particles import ParticleSystem
from anime_stage.picker import run_picker
from anime_stage.scenes import SCENE_ORDER, SCENES
from anime_stage.terminal import (
    HalfBlockRenderer,
    KITTY_DELETE_ALL,
    KittyGraphicsRenderer,
    Overlay,
    TerminalSession,
    detect_renderer_mode,
    get_size,
    read_key,
)

_NEXT_ACTION_CYCLE = ("signature", "quirk", "jump", "dash", "dance", "wave", "sleep")
Renderer = Union[KittyGraphicsRenderer, HalfBlockRenderer]


def _make_renderer(mode: str, scanlines: bool = False) -> Renderer:
    resolved = detect_renderer_mode(mode)
    return KittyGraphicsRenderer(crt_scanlines=scanlines) if resolved == "kitty" else HalfBlockRenderer()


def _help_overlays(
    cols: int,
    rows: int,
    mode: str,
    scene_id: str,
    renderer: Renderer,
    speed: float,
    specs: List[CharacterSpec],
    companion: Companion,
) -> List[Overlay]:
    """Compact corner keybind overlay shown only when toggled via '?'."""
    names = ", ".join(s.name for s in specs[:3])
    if len(specs) > 3:
        names += f" +{len(specs) - 3}"
    scan_tag = " CRT" if isinstance(renderer, KittyGraphicsRenderer) and renderer.crt_scanlines else ""
    lines = [
        f" Anime Stage [{mode.upper()} · {SCENES[scene_id].name} · {renderer.mode_name.upper()}{scan_tag} · {speed:.1f}x] ",
        f" Active: {names} ",
        " p: Picker  l: Stage/Grid   b: Backdrop   Space: Burst ",
        " d: Dance   n: Next Action  g: Pixel/Half c: Scanlines  ",
        " r: Random  t: Chatter      +/-: Speed    ?: Hide Help ",
        f" w: Work companion [{companion.status}] ",
        " q/Esc: Quit ",
    ]
    width = min(cols - 2, max(len(line) for line in lines))
    overlays: List[Overlay] = []
    for r_idx, line in enumerate(lines):
        if r_idx + 1 >= rows:
            break
        overlays.append((r_idx + 1, 2, line[:width].ljust(width), (242, 244, 255), (24, 20, 44)))
    return overlays


def _make_grid_state(
    specs: List[CharacterSpec], rng: random.Random
) -> tuple[List[CharacterAgent], List[ParticleSystem]]:
    panel_agents = CharacterAgent.create_group(specs, rng=rng, confined=True)
    panel_particles = [ParticleSystem(max_particles=48, seed=100 + i) for i in range(len(specs))]
    return panel_agents, panel_particles


def run_stage(
    registry: CharacterRegistry,
    initial_ids: Optional[List[str]] = None,
    mode: str = "stage",
    scene_id: str = "sakura",
    fps: int = 24,
    open_picker_first: bool = False,
    renderer_mode: str = "auto",
    scanlines: bool = False,
    companion: Optional[Companion] = None,
) -> int:
    """Run the full-screen animated anime stage until the user quits."""
    rng = random.Random()
    crt_enabled = scanlines
    renderer: Renderer = _make_renderer(renderer_mode, scanlines=crt_enabled)
    target_fps = max(8, min(60, fps))
    frame_interval = 1.0 / target_fps

    selected_ids = list(initial_ids or [])
    if not selected_ids and not open_picker_first:
        selected_ids = ["kitsune", "ronin", "slime"]

    current_mode = mode if mode in ("stage", "grid") else "stage"
    current_scene = scene_id if scene_id in SCENES else SCENE_ORDER[0]

    companion = companion or Companion(enabled=False)
    with companion, TerminalSession(clear_kitty=True) as session:
        if open_picker_first:
            picked = run_picker(
                session,
                renderer,
                registry,
                initial_selected=selected_ids or ["kitsune", "ronin", "slime"],
                initial_mode=current_mode,
                initial_scene=current_scene,
                on_frame=lambda: companion.update([], [], 0.0),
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
        stage_particles = ParticleSystem(max_particles=140)
        panel_agents, panel_particles = _make_grid_state(specs, rng)

        speed = 1.0
        show_help = False
        show_chatter = True
        grid_special_timer = 0.0
        next_action_idx = 0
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
            px_w, px_h = renderer.preferred_canvas_size(cols, rows)

            if current_mode == "stage":
                companion.update(agents, [stage_particles] * len(agents), raw_dt)
            else:
                companion.update(panel_agents, panel_particles, raw_dt)

            is_kitty = isinstance(renderer, KittyGraphicsRenderer)
            if current_mode == "stage":
                update_agent_interactions(agents, dt, rng, particles=stage_particles)
                stage_particles.step(dt)
                frame = render_stage_frame(
                    agents,
                    current_scene,
                    px_w,
                    px_h,
                    sim_time,
                    particles=stage_particles,
                    chatter_icons=(show_chatter and not is_kitty),
                )
            else:
                grid_special_timer = max(0.0, grid_special_timer - dt)
                for pa, pp in zip(panel_agents, panel_particles):
                    pa.step(dt, rng, particles=pp, min_x=0.28, max_x=0.72)
                    pp.step(dt)
                frame = render_grid_frame(
                    specs,
                    current_scene,
                    px_w,
                    px_h,
                    sim_time,
                    special_timer=grid_special_timer,
                    panel_agents=panel_agents,
                    panel_particles=panel_particles,
                )

            overlays: List[Overlay] = []
            if show_chatter and current_mode == "stage" and is_kitty:
                overlays.extend(chatter_overlays(agents, px_w, px_h, cols, rows))
            if show_help:
                overlays.extend(
                    _help_overlays(cols, rows, current_mode, current_scene, renderer, speed, specs, companion)
                )
            renderer.present(frame, overlays=overlays or None, cols=cols, rows=rows)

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
                    on_frame=lambda: companion.update([], [], 0.0),
                )
                if picked is None:
                    return 0
                specs = registry.resolve_selection(picked.selected_ids) or registry.all()[:1]
                agents = CharacterAgent.create_group(specs, rng=rng)
                stage_particles.clear()
                panel_agents, panel_particles = _make_grid_state(specs, rng)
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
            elif key == "g":
                # Live toggle between retro Kitty Pixel Graphics and Half-Block TrueColor.
                if isinstance(renderer, KittyGraphicsRenderer):
                    session.stream.write(KITTY_DELETE_ALL + "\x1b[2J")
                    session.stream.flush()
                    renderer = HalfBlockRenderer()
                else:
                    renderer = KittyGraphicsRenderer(crt_scanlines=crt_enabled)
                renderer.invalidate()
            elif key == "c":
                if isinstance(renderer, KittyGraphicsRenderer):
                    crt_enabled = not crt_enabled
                    renderer.crt_scanlines = crt_enabled
            elif key == "SPACE":
                for agent in agents:
                    agent.trigger_special(1.6, particles=stage_particles)
                for pa, pp in zip(panel_agents, panel_particles):
                    pa.trigger_special(1.6, particles=pp)
                grid_special_timer = 1.6
            elif key == "d":
                for agent in agents:
                    agent.set_action("dance", duration=3.5, rng=rng, particles=stage_particles)
                    agent.emote = "note"
                    agent.emote_timer = 1.6
                for pa, pp in zip(panel_agents, panel_particles):
                    pa.set_action("dance", duration=3.5, rng=rng, particles=pp)
                    pa.emote = "note"
                    pa.emote_timer = 1.6
            elif key == "n":
                act = _NEXT_ACTION_CYCLE[next_action_idx % len(_NEXT_ACTION_CYCLE)]
                next_action_idx += 1
                for agent in agents:
                    agent.set_action(act, duration=2.4, rng=rng, particles=stage_particles)
                for pa, pp in zip(panel_agents, panel_particles):
                    pa.set_action(act, duration=2.4, rng=rng, particles=pp)
            elif key == "r":
                pool = registry.all()
                k = rng.randint(1, min(4, len(pool)))
                specs = rng.sample(pool, k=k)
                agents = CharacterAgent.create_group(specs, rng=rng)
                stage_particles.clear()
                panel_agents, panel_particles = _make_grid_state(specs, rng)
                renderer.invalidate()
            elif key in ("+", "="):
                speed = min(2.5, round(speed + 0.25, 2))
            elif key == "-":
                speed = max(0.5, round(speed - 0.25, 2))
            elif key == "t":
                show_chatter = not show_chatter
            elif key == "w":
                companion.toggle(agents + panel_agents)
            elif key == "?":
                show_help = not show_help
                renderer.invalidate()
