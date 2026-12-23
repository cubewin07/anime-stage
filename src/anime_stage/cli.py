"""Command-line entrypoint for anime-stage."""

from __future__ import annotations

import argparse
import random
import shutil
import sys
import time
from pathlib import Path
from typing import List, Optional

from anime_stage.app import FEELS, run_stage
from anime_stage.buddy import BuddySession
from anime_stage.buddy_ui import buddy_overlays
from anime_stage.characters import CharacterAgent, CharacterRegistry, update_agent_interactions
from anime_stage.claude_watch import ClaudeSessionWatcher
from anime_stage.companion import Companion, ConfigError, load_config
from anime_stage.engine.character import DRAW_BUDGET
from anime_stage.layouts import render_grid_frame, render_stage_frame
from anime_stage.memory import BuddyMemory
from anime_stage.particles import ParticleSystem
from anime_stage.repo_stage import RepoStage
from anime_stage.repo_watch import RepoConfigError, RepoWatch, choose_repos, load_repo_config
from anime_stage.scenes import SCENE_ORDER
from anime_stage.terminal import HalfBlockRenderer, KittyGraphicsRenderer


SMOKE_TICK = 1.0 / 24.0  # one frame at the default --fps


def run_smoke_test(registry: CharacterRegistry) -> int:
    """Benchmark Half-Block and HD Kitty Graphics rendering with VFX & multi-action AI."""
    specs = registry.all()
    rng = random.Random(7)
    agents = CharacterAgent.create_group(specs[:4], rng=rng)
    particles = ParticleSystem(max_particles=140)
    for a in agents:
        a.trigger_special(1.6, particles=particles)

    hb_renderer = HalfBlockRenderer()
    timings: list[tuple[str, float]] = []
    for label, cols, rows in [("80x24", 80, 24), ("160x50", 160, 50)]:
        px_w, px_h = hb_renderer.preferred_canvas_size(cols, rows)
        for mode in ("stage", "grid"):
            hb_renderer.invalidate()
            t0 = time.perf_counter()
            for i in range(10):
                t = i * 0.05
                DRAW_BUDGET.begin_tick(SMOKE_TICK * 0.4)
                if mode == "stage":
                    update_agent_interactions(agents, 0.05, rng, particles=particles)
                    particles.step(0.05)
                    frame = render_stage_frame(agents, "sakura", px_w, px_h, t, particles=particles)
                else:
                    frame = render_grid_frame(specs[:4], "cyber", px_w, px_h, t, special_timer=1.0)
                ansi = hb_renderer.render_to_ansi(frame)
                assert ansi.startswith("\x1b[?2026h") and ansi.endswith("\x1b[?2026l")
            avg_ms = (time.perf_counter() - t0) * 1000.0 / 10.0
            timings.append((f"{label}-{mode}", avg_ms))
            print(f"[smoke] halfblock {label} {mode:5s}: {avg_ms:5.2f} ms/frame")

    # Benchmark HD Kitty Graphics renderer (640px virtual canvas, zlib RGB transport).
    kitty_renderer = KittyGraphicsRenderer()
    k_cols, k_rows = 100, 35
    kx_w, kx_h = kitty_renderer.preferred_canvas_size(k_cols, k_rows)
    for mode in ("stage", "grid"):
        kitty_renderer.invalidate()
        t0 = time.perf_counter()
        for i in range(10):
            t = i * 0.05
            DRAW_BUDGET.begin_tick(SMOKE_TICK * 0.4)
            if mode == "stage":
                update_agent_interactions(agents, 0.05, rng, particles=particles)
                particles.step(0.05)
                frame = render_stage_frame(agents, "sakura", kx_w, kx_h, t, particles=particles)
            else:
                frame = render_grid_frame(specs[:4], "cyber", kx_w, kx_h, t, special_timer=1.0)
            ansi = kitty_renderer.render_to_ansi(frame, cols=k_cols, rows=k_rows)
            assert "\x1b_Ga=T,f=" in ansi
        avg_ms = (time.perf_counter() - t0) * 1000.0 / 10.0
        timings.append((f"kitty-{mode}", avg_ms))
        print(f"[smoke] kitty {kx_w}x{kx_h} {mode:5s}: {avg_ms:5.2f} ms/frame")

    # Buddies: a calm cast with speech bubble, names and card on top.
    session = BuddySession(BuddyMemory(), hatch=False, rng=rng)  # never saved
    buddies = CharacterAgent.create_group(specs[:4], rng=rng, calm=True)
    session.cast(specs[:4], 0)
    session.show_card = True
    kitty_renderer.invalidate()
    t0 = time.perf_counter()
    for i in range(10):
        DRAW_BUDGET.begin_tick(SMOKE_TICK * 0.4)
        session.update(buddies, [particles] * 4, 3.0 + i * 0.05, "sakura")
        frame = render_stage_frame(buddies, "sakura", kx_w, kx_h, i * 0.05, particles=particles)
        overlays = buddy_overlays(session, frame, buddies, k_cols, k_rows)
        assert overlays and kitty_renderer.render_to_ansi(frame, overlays=overlays, cols=k_cols, rows=k_rows)
    avg_ms = (time.perf_counter() - t0) * 1000.0 / 10.0
    timings.append(("kitty-buddy", avg_ms))
    print(f"[smoke] kitty {kx_w}x{kx_h} buddy: {avg_ms:5.2f} ms/frame")

    DRAW_BUDGET.begin_tick(None)
    avg_80x24 = max(ms for lbl, ms in timings if lbl.startswith("80x24"))
    avg_kitty = max(ms for lbl, ms in timings if lbl.startswith("kitty-"))
    assert avg_80x24 < 20.0, f"80x24 frame time exceeded 20ms: {avg_80x24:.2f}ms"
    # Hardly any frame above comes from the cache: four characters mid-special, drawn at full
    # Kitty resolution within the live loop's drawing cap. So this bounds the worst case.
    limit = SMOKE_TICK * 1000.0
    assert avg_kitty < limit, f"HD Kitty frame time exceeded {limit:.0f}ms: {avg_kitty:.2f}ms"
    print("Smoke test OK.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="anime-stage",
        description="Full-screen pixel-art anime characters, fully animated, for terminal panels.",
    )
    parser.add_argument(
        "--chars",
        help="Comma-separated character IDs to launch immediately (skipping picker)",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="Launch with all available characters selected",
    )
    parser.add_argument(
        "--random",
        type=int,
        metavar="N",
        help="Launch immediately with N randomly selected characters",
    )
    parser.add_argument(
        "--mode",
        choices=["stage", "grid"],
        default=None,
        help="Full-screen layout mode (default: stage, or grid for repositories)",
    )
    parser.add_argument(
        "--repos",
        action="store_true",
        help="One character per repository listed in repos.toml; its mood shows how the repository is doing",
    )
    parser.add_argument(
        "--repos-dir",
        type=Path,
        metavar="DIR",
        help="Like --repos, for every git repository found in DIR (three folders deep)",
    )
    parser.add_argument(
        "--scene",
        choices=SCENE_ORDER,
        default="sakura",
        help="Initial animated backdrop scene (default: sakura)",
    )
    parser.add_argument(
        "--renderer",
        choices=["auto", "kitty", "halfblock"],
        default="auto",
        help="Graphics backend: 'kitty' (pixel-perfect canvas in Herdr/Ghostty/Kitty), 'halfblock', or 'auto' (default: auto)",
    )
    parser.add_argument(
        "--scanlines",
        action="store_true",
        help="Enable subtle retro CRT scanlines in Kitty pixel mode",
    )
    parser.add_argument(
        "--fps",
        type=int,
        default=24,
        help="Target animation FPS (default: 24)",
    )
    parser.add_argument(
        "--feel",
        choices=FEELS,
        default="buddy",
        help="'buddy': calm companions that rest, talk and remember you. "
        "'lively': characters that roam, meet and show off (default: buddy)",
    )
    parser.add_argument(
        "--no-watch",
        action="store_true",
        help="Do not read your local Claude Code transcripts (buddies then react to Pulse only)",
    )
    parser.add_argument(
        "--no-hatch",
        action="store_true",
        help="Skip the egg when you meet a buddy for the first time",
    )
    parser.add_argument(
        "--companion",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="React to tests, builds, git and coding agents through Pulse (default: on, see companion.toml)",
    )
    parser.add_argument(
        "--list",
        action="store_true",
        help="List all built-in and custom characters and exit",
    )
    parser.add_argument(
        "--smoke-test",
        action="store_true",
        help="Run headless rendering benchmark and exit",
    )
    return parser


def _repo_stage(args: argparse.Namespace, registry: CharacterRegistry) -> RepoStage:
    """The cast for --repos and --repos-dir. Raises RepoConfigError when there is nothing to show."""
    if shutil.which("git") is None:
        raise RepoConfigError("git is not installed")
    config = load_repo_config()
    if args.repos_dir is not None and not args.repos_dir.expanduser().is_dir():
        raise RepoConfigError(f"{args.repos_dir} is not a folder")
    for repo in config.repos:
        if repo.character is not None and registry.get(repo.character) is None:
            raise RepoConfigError(f"repos.toml: no character {repo.character}; see anime-stage --list")
    repos, hidden = choose_repos(config, args.repos_dir, use_config=args.repos)
    if not repos:
        where = args.repos_dir or "repos.toml (or use --repos-dir DIR)"
        raise RepoConfigError(f"no git repositories in {where}")
    return RepoStage(RepoWatch(repos, config), registry, hidden=hidden)


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    registry = CharacterRegistry()

    if args.list:
        print("Available animated anime characters:")
        for spec in registry.all():
            kind = "custom" if spec.kind == "custom" else "builtin"
            print(f"  {spec.id:<16} [{kind}]  {spec.name} — {spec.tagline}")
        print("\nAvailable backdrop scenes:")
        for sid in SCENE_ORDER:
            print(f"  {sid}")
        return 0

    if args.smoke_test:
        return run_smoke_test(registry)

    open_picker = True
    selected_ids: List[str] = []

    if args.all:
        selected_ids = registry.ids()
        open_picker = False
    elif args.random is not None:
        pool = registry.ids()
        count = max(1, min(len(pool), args.random))
        selected_ids = random.sample(pool, k=count)
        open_picker = False
    elif args.chars:
        raw_ids = [item.strip() for item in args.chars.split(",") if item.strip()]
        resolved = registry.resolve_selection(raw_ids)
        if not resolved:
            print(f"No matching characters found for: {args.chars}", file=sys.stderr)
            print("Run `anime-stage --list` to see valid character IDs.", file=sys.stderr)
            return 1
        selected_ids = [s.id for s in resolved]
        open_picker = False

    try:
        config = load_config()
        repos = _repo_stage(args, registry) if args.repos or args.repos_dir else None
    except (ConfigError, RepoConfigError) as e:
        print(f"anime-stage: {e}", file=sys.stderr)
        return 1
    enabled = config.enabled if args.companion is None else args.companion

    return run_stage(
        registry=registry,
        initial_ids=selected_ids,
        mode=args.mode or ("stage" if repos is None else "grid"),
        scene_id=args.scene,
        fps=args.fps,
        open_picker_first=open_picker,
        renderer_mode=args.renderer,
        scanlines=args.scanlines,
        companion=Companion(config, enabled=enabled),
        feel=args.feel,
        buddies=BuddySession(
            BuddyMemory.load(),
            watcher=None if args.no_watch else ClaudeSessionWatcher(),
            hatch=not args.no_hatch,
        ),
        repos=repos,
    )


if __name__ == "__main__":
    raise SystemExit(main())
