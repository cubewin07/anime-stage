"""Command-line entrypoint for anime-stage."""

from __future__ import annotations

import argparse
import random
import sys
import time
from typing import List, Optional

from anime_stage.app import run_stage
from anime_stage.characters import CharacterAgent, CharacterRegistry, update_agent_interactions
from anime_stage.layouts import render_grid_frame, render_stage_frame
from anime_stage.particles import ParticleSystem
from anime_stage.scenes import SCENE_ORDER
from anime_stage.terminal import HalfBlockRenderer


def run_smoke_test(registry: CharacterRegistry) -> int:
    """Render frames headlessly across Stage and Grid modes with VFX and verify performance."""
    specs = registry.all()
    rng = random.Random(7)
    agents = CharacterAgent.create_group(specs[:4], rng=rng)
    particles = ParticleSystem(max_particles=140)
    for a in agents:
        a.trigger_special(1.6, particles=particles)
    renderer = HalfBlockRenderer()

    timings: list[tuple[str, float]] = []
    for label, cols, rows in [("80x24", 80, 24), ("160x50", 160, 50)]:
        px_w, px_h = cols, rows * 2
        for mode in ("stage", "grid"):
            renderer.invalidate()
            t0 = time.perf_counter()
            for i in range(10):
                t = i * 0.05
                if mode == "stage":
                    update_agent_interactions(agents, 0.05, rng, particles=particles)
                    particles.step(0.05)
                    frame = render_stage_frame(agents, "sakura", px_w, px_h, t, particles=particles)
                else:
                    frame = render_grid_frame(specs[:4], "cyber", px_w, px_h, t, special_timer=1.0)
                ansi = renderer.render_to_ansi(frame)
                assert ansi.startswith("\x1b[?2026h") and ansi.endswith("\x1b[?2026l")
            avg_ms = (time.perf_counter() - t0) * 1000.0 / 10.0
            timings.append((f"{label}-{mode}", avg_ms))
            print(f"[smoke] {label} {mode:5s}: {avg_ms:5.2f} ms/frame")

    # Ensure standard 80x24 pane renders well under 20ms per frame.
    avg_80x24 = max(ms for lbl, ms in timings if lbl.startswith("80x24"))
    avg_160x50 = max(ms for lbl, ms in timings if lbl.startswith("160x50"))
    assert avg_80x24 < 20.0, f"80x24 frame time exceeded 20ms: {avg_80x24:.2f}ms"
    assert avg_160x50 < 25.0, f"160x50 frame time exceeded 25ms: {avg_160x50:.2f}ms"
    print("Smoke test OK.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="anime-stage",
        description="Full-screen 24-bit TrueColor animated anime characters for spare terminal panels.",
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
        default="stage",
        help="Full-screen layout mode (default: stage)",
    )
    parser.add_argument(
        "--scene",
        choices=SCENE_ORDER,
        default="sakura",
        help="Initial animated backdrop scene (default: sakura)",
    )
    parser.add_argument(
        "--fps",
        type=int,
        default=24,
        help="Target animation FPS (default: 24)",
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

    return run_stage(
        registry=registry,
        initial_ids=selected_ids,
        mode=args.mode,
        scene_id=args.scene,
        fps=args.fps,
        open_picker_first=open_picker,
    )


if __name__ == "__main__":
    raise SystemExit(main())
