"""Main animation playback loop and interactive hotkey controller."""

from __future__ import annotations

import random
import time
from contextlib import contextmanager, nullcontext
from typing import Iterator, List, Optional, Union

from anime_stage.buddy import TICK_S, BuddySession
from anime_stage.buddy_ui import buddy_overlays
from anime_stage.characters import (
    CharacterAgent,
    CharacterRegistry,
    CharacterSpec,
    update_agent_interactions,
)
from anime_stage.companion import Companion
from anime_stage.engine.character import DRAW_BUDGET
from anime_stage.layouts import chatter_overlays, render_grid_frame, render_stage_frame
from anime_stage.memory import BuddyMemory
from anime_stage.particles import ParticleSystem
from anime_stage.picker import run_picker
from anime_stage.repo_stage import RepoStage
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

FEELS = ("buddy", "lively")
SAVE_EVERY = 30.0
_NEXT_ACTION_CYCLE = ("signature", "quirk", "jump", "dash", "dance", "wave", "sleep")
Renderer = Union[KittyGraphicsRenderer, HalfBlockRenderer]


def _make_renderer(mode: str, scanlines: bool = False) -> Renderer:
    resolved = detect_renderer_mode(mode)
    return KittyGraphicsRenderer(crt_scanlines=scanlines) if resolved == "kitty" else HalfBlockRenderer()


@contextmanager
def _uncapped_after() -> Iterator[None]:
    """Lift the live loop's drawing cap again when it ends."""
    try:
        yield
    finally:
        DRAW_BUDGET.begin_tick(None)


@contextmanager
def _saving(memory: BuddyMemory) -> Iterator[None]:
    """Save what the buddies remember, however the stage ends."""
    try:
        yield
    finally:
        memory.save()


def _help_overlays(
    cols: int,
    rows: int,
    mode: str,
    scene_id: str,
    renderer: Renderer,
    speed: float,
    specs: List[CharacterSpec],
    companion: Companion,
    feel: str = "lively",
    repos: Optional[RepoStage] = None,
) -> List[Overlay]:
    """Compact corner keybind overlay shown only when toggled via '?'."""
    names = ", ".join(s.name for s in specs[:3])
    if len(specs) > 3:
        names += f" +{len(specs) - 3}"
    scan_tag = " CRT" if isinstance(renderer, KittyGraphicsRenderer) and renderer.crt_scanlines else ""
    lines = [
        f" Anime Stage [{feel.upper()} · {mode.upper()} · {SCENES[scene_id].name} · {renderer.mode_name.upper()}{scan_tag} · {speed:.1f}x] ",
        f" Active: {names} ",
    ]
    if repos is not None:
        lines[1] = f" Repositories: {repos.status} "
        lines += [
            " l: Stage/Grid   b: Backdrop   Space: Burst ",
            " g: Pixel/Half   c: Scanlines  +/-: Speed   ",
        ]
    elif feel == "buddy":
        lines += [
            " Space/h: Pet  t: Talk  Tab/←/→: Focus  i: Card  m: Mute ",
            " p: Picker  l: Stage/Grid   b: Backdrop   f: Lively feel ",
            " r: Random  g: Pixel/Half   c: Scanlines  +/-: Speed    ",
        ]
    else:
        lines += [
            " p: Picker  l: Stage/Grid   b: Backdrop   Space: Burst ",
            " d: Dance   n: Next Action  g: Pixel/Half c: Scanlines  ",
            " r: Random  t: Chatter      +/-: Speed    f: Buddy feel ",
        ]
    lines += [f" w: Work companion [{companion.status}] ", " ?: Hide Help  q/Esc: Quit "]
    width = min(cols - 2, max(len(line) for line in lines))
    overlays: List[Overlay] = []
    for r_idx, line in enumerate(lines):
        if r_idx + 1 >= rows:
            break
        overlays.append((r_idx + 1, 2, line[:width].ljust(width), (242, 244, 255), (24, 20, 44)))
    return overlays


def _make_grid_state(
    specs: List[CharacterSpec], rng: random.Random, calm: bool = False
) -> tuple[List[CharacterAgent], List[ParticleSystem]]:
    panel_agents = CharacterAgent.create_group(specs, rng=rng, confined=True, calm=calm)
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
    feel: str = "buddy",
    buddies: Optional[BuddySession] = None,
    repos: Optional[RepoStage] = None,
) -> int:
    """Run the full-screen animated anime stage until the user quits.

    feel "buddy": calm companions that rest, talk, remember you and like being petted.
    feel "lively": the characters roam, meet and show off.
    repos: one character per repository instead, always in the lively feel.
    """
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

    current_feel = feel if feel in FEELS else FEELS[0]

    if repos is not None:
        current_feel, open_picker_first = "lively", False

    companion = companion or Companion(enabled=False)
    buddies = buddies or BuddySession(BuddyMemory.load())
    with repos or nullcontext(), companion, _saving(buddies.memory), _uncapped_after(), TerminalSession(clear_kitty=True) as session:
        if open_picker_first:
            picked = run_picker(
                session,
                renderer,
                registry,
                initial_selected=selected_ids or ["kitsune", "ronin", "slime"],
                initial_mode=current_mode,
                initial_scene=current_scene,
                on_frame=lambda: companion.update([], [], 0.0),
                initial_feel=current_feel,
            )
            if picked is None:
                return 0
            current_feel = picked.feel
            selected_ids = picked.selected_ids
            current_mode = picked.mode
            current_scene = picked.scene_id

        specs = repos.specs if repos is not None else registry.resolve_selection(selected_ids)
        if not specs:
            specs = registry.all()[:1]
        stage_particles = ParticleSystem(max_particles=140)

        speed = 1.0
        show_help = False
        show_chatter = True
        grid_special_timer = 0.0
        next_action_idx = 0
        sim_time = 0.0
        next_save = time.monotonic() + SAVE_EVERY

        def recast() -> None:
            """Put `specs` on the stage in the current feel."""
            nonlocal agents, panel_agents, panel_particles
            calm = current_feel == "buddy"
            agents = CharacterAgent.create_group(specs, rng=rng, calm=calm)
            panel_agents, panel_particles = _make_grid_state(specs, rng, calm)
            stage_particles.clear()
            companion.voice = buddies.voice if calm else None
            companion.on_reaction = buddies.reacted if calm else None
            if calm:
                buddies.cast(specs, int(sim_time / TICK_S))

        agents: List[CharacterAgent] = []
        panel_agents: List[CharacterAgent] = []
        panel_particles: List[ParticleSystem] = []
        recast()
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
            DRAW_BUDGET.begin_tick(frame_interval * 0.4)

            if current_mode == "stage":
                companion.update(agents, [stage_particles] * len(agents), raw_dt)
            else:
                companion.update(panel_agents, panel_particles, raw_dt)

            if repos is not None:
                if current_mode == "stage":
                    repos.update(agents, [stage_particles] * len(agents), raw_dt)
                else:
                    repos.update(panel_agents, panel_particles, raw_dt)

            is_kitty = isinstance(renderer, KittyGraphicsRenderer)
            buddy_feel = current_feel == "buddy"
            if buddy_feel:
                shown = agents if current_mode == "stage" else panel_agents
                systems = [stage_particles] * len(agents) if current_mode == "stage" else panel_particles
                buddies.update(
                    shown, systems, sim_time, current_scene,
                    work=companion.enabled, pulse=companion.connected,
                )
                for buddy, system in zip(shown, systems):
                    buddy.step(dt, rng, particles=system)
            if current_mode == "stage":
                if not buddy_feel:
                    update_agent_interactions(agents, dt, rng, particles=stage_particles)
                stage_particles.step(dt)
                frame = render_stage_frame(
                    agents,
                    current_scene,
                    px_w,
                    px_h,
                    sim_time,
                    particles=stage_particles,
                    chatter_icons=(show_chatter and not is_kitty and not buddy_feel),
                )
            else:
                grid_special_timer = max(0.0, grid_special_timer - dt)
                for pa, pp in zip(panel_agents, panel_particles):
                    if not buddy_feel:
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
            if buddy_feel:
                overlays.extend(buddy_overlays(buddies, frame, shown, cols, rows))
            elif show_chatter and current_mode == "stage" and is_kitty:
                overlays.extend(chatter_overlays(agents, px_w, px_h, cols, rows))
            if repos is not None:
                on_stage = current_mode == "stage"
                overlays.extend(
                    repos.overlays(frame, agents if on_stage else panel_agents, cols, rows, grid=not on_stage)
                )
            if show_help:
                overlays.extend(
                    _help_overlays(cols, rows, current_mode, current_scene, renderer, speed, specs, companion, current_feel, repos)
                )
            renderer.present(frame, overlays=overlays or None, cols=cols, rows=rows)

            if loop_start >= next_save:
                next_save = loop_start + SAVE_EVERY
                if buddy_feel:
                    buddies.still_here()
                buddies.memory.save()

            elapsed = time.monotonic() - loop_start
            wait = max(0.0, frame_interval - elapsed)
            key = read_key(timeout=wait)
            if key is None:
                continue

            if key in ("q", "ESC", "CTRL_C"):
                return 0
            elif repos is not None and key in ("p", "f", "r"):
                pass  # the cast belongs to the repositories
            elif key == "p":
                DRAW_BUDGET.begin_tick(None)
                picked = run_picker(
                    session,
                    renderer,
                    registry,
                    initial_selected=[s.id for s in specs],
                    initial_mode=current_mode,
                    initial_scene=current_scene,
                    on_frame=lambda: companion.update([], [], 0.0),
                    initial_feel=current_feel,
                )
                if picked is None:
                    return 0
                specs = registry.resolve_selection(picked.selected_ids) or registry.all()[:1]
                current_mode = picked.mode
                current_scene = picked.scene_id
                current_feel = picked.feel
                recast()
                last_tick = time.monotonic()
                renderer.invalidate()
            elif key == "l":
                current_mode = "grid" if current_mode == "stage" else "stage"
                renderer.invalidate()
            elif key == "b":
                idx = SCENE_ORDER.index(current_scene)
                current_scene = SCENE_ORDER[(idx + 1) % len(SCENE_ORDER)]
                if buddy_feel:
                    buddies.scene_changed(current_scene, shown)
            elif key == "f":
                current_feel = "lively" if buddy_feel else "buddy"
                recast()
                renderer.invalidate()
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
            elif key == "r":
                pool = registry.all()
                specs = rng.sample(pool, k=rng.randint(1, min(4, len(pool))))
                recast()
                renderer.invalidate()
            elif key in ("+", "="):
                speed = min(2.5, round(speed + 0.25, 2))
            elif key == "-":
                speed = max(0.5, round(speed - 0.25, 2))
            elif key == "w":
                companion.toggle(agents + panel_agents)
            elif key == "?":
                show_help = not show_help
                renderer.invalidate()
            elif buddy_feel:
                buddies.handle_key(key, shown)  # bursts and dances belong to the lively feel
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
            elif key == "t":
                show_chatter = not show_chatter
