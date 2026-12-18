"""Main animation playback loop and interactive hotkey controller."""

from __future__ import annotations

import random
import time
from typing import List, Optional, Union

from anime_stage.buddy import (
    TICK_S,
    BuddyMind,
    SpeechDirector,
    compose_companion_ui,
    make_minds,
    text_plate,
)
from anime_stage.claude_watch import ClaudeSessionWatcher
from anime_stage.memory import BuddyMemory
from anime_stage.characters import (
    CharacterAgent,
    CharacterRegistry,
    CharacterSpec,
    update_agent_interactions,
)
from anime_stage.layouts import render_grid_frame, render_stage_frame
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

_NEXT_ACTION_CYCLE = ("signature", "jump", "dash", "dance", "wave", "sleep")
FEELS = ("buddy", "lively")
TOAST_S = 1.8
WATCH_POLL_S = 1.0
MEMORY_SAVE_S = 30.0
Renderer = Union[KittyGraphicsRenderer, HalfBlockRenderer]


def _make_renderer(mode: str, scanlines: bool = False) -> Renderer:
    resolved = detect_renderer_mode(mode)
    return KittyGraphicsRenderer(crt_scanlines=scanlines) if resolved == "kitty" else HalfBlockRenderer()


def _help_overlays(
    frame,
    cols: int,
    rows: int,
    mode: str,
    scene_id: str,
    renderer: Renderer,
    speed: float,
    specs: List[CharacterSpec],
    feel: str = "buddy",
    muted: bool = False,
) -> List[Overlay]:
    """Compact corner keybind overlay shown only when toggled via '?'."""
    names = ", ".join(s.name for s in specs[:3])
    if len(specs) > 3:
        names += f" +{len(specs) - 3}"
    scan_tag = " CRT" if isinstance(renderer, KittyGraphicsRenderer) and renderer.crt_scanlines else ""
    mute_tag = " · MUTED" if feel == "buddy" and muted else ""
    lines = [
        f" Anime Stage [{feel.upper()} · {mode.upper()} · {SCENES[scene_id].name} · "
        f"{renderer.mode_name.upper()}{scan_tag} · {speed:.1f}x{mute_tag}] ",
        f" Active: {names} ",
    ]
    if feel == "buddy":
        lines += [
            " Space/h: Pet  t: Talk  Tab/←→: Focus  i: Card  m: Mute ",
            " Say a buddy's name in Claude Code and it answers       ",
            " f: Lively feel  p: Picker  l: Stage/Grid  b: Backdrop  ",
            " g: Pixel/Half  c: Scanlines  r: Random  +/-: Speed     ",
            " ?: Hide Help  q/Esc: Quit                              ",
        ]
    else:
        lines += [
            " p: Picker  l: Stage/Grid   b: Backdrop   Space: Burst ",
            " d: Dance   n: Next Action  g: Pixel/Half c: Scanlines  ",
            " r: Random  +/-: Speed      f: Buddy feel ?: Hide Help  ",
            " q/Esc: Quit                                            ",
        ]
    width = min(cols - 2, max(len(line) for line in lines))
    overlays: List[Overlay] = []
    for r_idx, line in enumerate(lines):
        if r_idx + 1 >= rows:
            break
        overlays.append(
            text_plate(frame, cols, rows, r_idx + 1, 2, line[:width].ljust(width), (242, 244, 255), (24, 20, 44))
        )
    return overlays


def _make_grid_state(
    specs: List[CharacterSpec], rng: random.Random, calm: bool = False
) -> tuple[List[CharacterAgent], List[ParticleSystem]]:
    panel_agents = CharacterAgent.create_group(specs, rng=rng, confined=True, calm=calm)
    panel_particles = [ParticleSystem(max_particles=48, seed=100 + i) for i in range(len(specs))]
    return panel_agents, panel_particles


def _toast_overlay(frame, cols: int, rows: int, text: str) -> Overlay:
    label = f" {text} "[: max(1, cols - 2)]
    return text_plate(frame, cols, rows, 0, max(0, cols - len(label) - 1), label, attrs="3")


def _meet(minds: List[BuddyMind], specs: List[CharacterSpec], memory: BuddyMemory, tick: int, hatch: bool) -> None:
    """Bring remembered companions back, and hatch the ones you've never met."""
    for mind, spec in zip(minds, specs):
        if not memory.knows(spec.id):
            if hatch and spec.kind == "builtin":
                mind.start_hatch(tick)
        elif memory.days_away(spec.id) >= 1.0:
            mind.greet_kind = "welcome_back"
        record = memory.meet(spec.id)
        mind.pets = record.pets
        mind.met = record.met


def run_stage(
    registry: CharacterRegistry,
    initial_ids: Optional[List[str]] = None,
    mode: str = "stage",
    scene_id: str = "sakura",
    fps: int = 24,
    open_picker_first: bool = False,
    renderer_mode: str = "auto",
    scanlines: bool = False,
    feel: str = "buddy",
    watch_claude: bool = True,
    hatch: bool = True,
    memory: Optional[BuddyMemory] = None,
) -> int:
    """Run the full-screen animated anime stage until the user quits.

    feel="buddy" plays the characters like the Claude Code companion: they stay put,
    breathe on a slow tick, blink, fidget, chat in speech bubbles and love being
    petted. feel="lively" is the action-packed mode with dashes, jumps and VFX.

    In buddy feel, companions you meet for the first time hatch from an egg, are
    remembered between runs (pets, last visit), and - with watch_claude - react to
    the newest local Claude Code session and answer when called by name.
    """
    memory = memory if memory is not None else BuddyMemory.load()
    watcher = ClaudeSessionWatcher() if watch_claude else None
    try:
        return _run_stage(
            registry, initial_ids, mode, scene_id, fps, open_picker_first,
            renderer_mode, scanlines, feel, watcher, hatch, memory,
        )
    finally:
        memory.save()


def _run_stage(
    registry: CharacterRegistry,
    initial_ids: Optional[List[str]],
    mode: str,
    scene_id: str,
    fps: int,
    open_picker_first: bool,
    renderer_mode: str,
    scanlines: bool,
    feel: str,
    watcher: Optional[ClaudeSessionWatcher],
    hatch: bool,
    memory: BuddyMemory,
) -> int:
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
    current_feel = feel if feel in FEELS else "buddy"

    with TerminalSession(clear_kitty=True) as session:
        if open_picker_first:
            picked = run_picker(
                session,
                renderer,
                registry,
                initial_selected=selected_ids or ["kitsune", "ronin", "slime"],
                initial_mode=current_mode,
                initial_scene=current_scene,
                initial_feel=current_feel,
            )
            if picked is None:
                return 0
            selected_ids = picked.selected_ids
            current_mode = picked.mode
            current_scene = picked.scene_id
            current_feel = picked.feel

        specs = registry.resolve_selection(selected_ids)
        if not specs:
            specs = registry.all()[:1]

        def build_cast(
            cast: List[CharacterSpec],
        ) -> tuple[List[CharacterAgent], List[CharacterAgent], List[ParticleSystem]]:
            calm = current_feel == "buddy"
            stage = CharacterAgent.create_group(cast, rng=rng, calm=calm)
            panels, panel_vfx = _make_grid_state(cast, rng, calm=calm)
            return stage, panels, panel_vfx

        agents, panel_agents, panel_particles = build_cast(specs)
        stage_particles = ParticleSystem(max_particles=140)

        speed = 1.0
        show_help = False
        show_card = False
        focus = 0
        toast: Optional[tuple[str, float]] = None
        grid_special_timer = 0.0
        next_action_idx = 0
        sim_time = 0.0
        minds: List[BuddyMind] = make_minds(specs)
        director = SpeechDirector(rng)
        _meet(minds, specs, memory, 0, hatch and current_feel == "buddy")
        next_watch = 0.0
        next_save = time.monotonic() + MEMORY_SAVE_S
        last_tick = time.monotonic()
        renderer.invalidate()

        def tick_now() -> int:
            return int(sim_time / TICK_S)

        def recast(new_specs: List[CharacterSpec]) -> None:
            nonlocal specs, agents, panel_agents, panel_particles, minds, focus, show_card
            specs = new_specs
            agents, panel_agents, panel_particles = build_cast(specs)
            stage_particles.clear()
            minds = make_minds(specs)
            _meet(minds, specs, memory, tick_now(), hatch and current_feel == "buddy")
            director.reset(tick_now(), greet=True)
            focus = 0
            show_card = False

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

            overlays: List[Overlay] = []
            if current_feel == "buddy":
                tick = tick_now()
                view_agents = agents if current_mode == "stage" else panel_agents
                if watcher is not None and loop_start >= next_watch:
                    next_watch = loop_start + WATCH_POLL_S
                    director.observe(watcher.poll(), minds, tick, focus=focus)
                director.update(minds, tick, focus=focus, scene_id=current_scene)
                for agent, mind in zip(view_agents, minds):
                    agent.buddy_pose = mind.pose(tick)
                    agent.egg_stage = mind.egg_stage(tick)
                if current_mode == "stage":
                    frame = render_stage_frame(agents, current_scene, px_w, px_h, sim_time)
                else:
                    frame = render_grid_frame(
                        specs, current_scene, px_w, px_h, sim_time, panel_agents=panel_agents
                    )
                overlays = compose_companion_ui(
                    frame,
                    view_agents,
                    minds,
                    tick,
                    cols,
                    rows,
                    focus=focus if len(specs) > 1 else None,
                    show_card=show_card,
                    muted=director.muted,
                    now=time.time(),
                )
            elif current_mode == "stage":
                update_agent_interactions(agents, dt, rng, particles=stage_particles)
                stage_particles.step(dt)
                frame = render_stage_frame(
                    agents, current_scene, px_w, px_h, sim_time, particles=stage_particles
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

            if toast is not None:
                if loop_start < toast[1]:
                    overlays.append(_toast_overlay(frame, cols, rows, toast[0]))
                else:
                    toast = None
            if show_help:
                overlays += _help_overlays(
                    frame,
                    cols,
                    rows,
                    current_mode,
                    current_scene,
                    renderer,
                    speed,
                    specs,
                    feel=current_feel,
                    muted=director.muted,
                )
            renderer.present(frame, overlays=overlays or None, cols=cols, rows=rows)

            if loop_start >= next_save:
                next_save = loop_start + MEMORY_SAVE_S
                memory.save()

            elapsed = time.monotonic() - loop_start
            wait = max(0.0, frame_interval - elapsed)
            key = read_key(timeout=wait)
            if key is None:
                continue

            buddy_feel = current_feel == "buddy"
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
                    initial_feel=current_feel,
                )
                if picked is None:
                    return 0
                current_mode = picked.mode
                current_scene = picked.scene_id
                current_feel = picked.feel
                recast(registry.resolve_selection(picked.selected_ids) or registry.all()[:1])
                last_tick = time.monotonic()
                renderer.invalidate()
            elif key == "f":
                current_feel = "lively" if buddy_feel else "buddy"
                agents, panel_agents, panel_particles = build_cast(specs)
                stage_particles.clear()
                grid_special_timer = 0.0
                if current_feel == "buddy":
                    director.reset(tick_now(), greet=True)
                toast = (f"{current_feel} feel", loop_start + TOAST_S)
                renderer.invalidate()
            elif key == "l":
                current_mode = "grid" if current_mode == "stage" else "stage"
                renderer.invalidate()
            elif key == "b":
                idx = SCENE_ORDER.index(current_scene)
                current_scene = SCENE_ORDER[(idx + 1) % len(SCENE_ORDER)]
                if buddy_feel:
                    director.react(minds, focus, "scene", tick_now(), scene_id=current_scene, chance=0.6)
            elif buddy_feel and key in ("SPACE", "h"):
                petted = minds[focus % len(minds)]
                if not petted.hatching(tick_now()):
                    petted.pet(tick_now())
                    petted.pets = memory.pet(specs[focus % len(specs)].id)
                    director.react(minds, focus, "pet", tick_now(), chance=0.5)
            elif buddy_feel and key == "t":
                if director.muted:
                    toast = ("speech is muted · m to unmute", loop_start + TOAST_S)
                else:
                    director.react(minds, focus, "poke", tick_now())
            elif buddy_feel and key in ("TAB", "RIGHT", "LEFT"):
                step = -1 if key == "LEFT" else 1
                focus = (focus + step) % len(specs)
            elif buddy_feel and key == "i":
                show_card = not show_card
            elif buddy_feel and key == "m":
                director.set_muted(not director.muted, minds)
                toast = ("speech muted" if director.muted else "speech on", loop_start + TOAST_S)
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
            elif buddy_feel:
                # Bursts, dances and action cycling belong to the lively feel.
                pass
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
            if key == "r":
                pool = registry.all()
                k = rng.randint(1, min(4, len(pool)))
                recast(rng.sample(pool, k=k))
                renderer.invalidate()
            elif key in ("+", "="):
                speed = min(2.5, round(speed + 0.25, 2))
            elif key == "-":
                speed = max(0.5, round(speed - 0.25, 2))
            elif key == "?":
                show_help = not show_help
                renderer.invalidate()
