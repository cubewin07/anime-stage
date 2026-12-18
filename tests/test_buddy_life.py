"""Tests for hatching, memory, shiny companions and Claude Code session reactions."""

from __future__ import annotations

import json
import os
import random
import time
from pathlib import Path

import numpy as np

from anime_stage.app import _meet
from anime_stage.buddy import (
    HATCH_CARD_TICKS,
    HATCH_TICKS,
    BuddyMind,
    CellBox,
    SpeechDirector,
    _CHARACTER_LINES,
    _GENERIC_LINES,
    card_rows,
    compose_companion_ui,
    make_minds,
    mentions,
    roll_profile,
    sparkle_overlays,
)
from anime_stage.characters import BUILTIN_SPECS, CharacterAgent
from anime_stage.claude_watch import ClaudeSessionWatcher, SessionEvent, events_from_line
from anime_stage.layouts import render_stage_frame
from anime_stage.memory import DAY_S, BuddyMemory
from anime_stage.pixel_sprites import EGG_STAGES, render_egg_frame


def _line(record: dict) -> str:
    return json.dumps(record) + "\n"


PROMPT = {"type": "user", "message": {"role": "user", "content": "hey Mochi, can you run the tests?"}}
TOOL_ERROR = {"type": "user", "message": {"content": [{"type": "tool_result", "is_error": True, "content": "boom"}]}}
EDIT = {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Edit", "input": {}}]}}
TESTS = {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Bash", "input": {"command": "uv run pytest -q"}}]}}
COMMIT = {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Bash", "input": {"command": "git commit -m x"}}]}}
DONE = {"type": "assistant", "message": {"content": [{"type": "text", "text": "ok"}], "stop_reason": "end_turn"}}


def test_transcript_lines_become_coarse_events() -> None:
    assert events_from_line(_line(PROMPT)) == [SessionEvent("prompt", PROMPT["message"]["content"])]
    assert [e.kind for e in events_from_line(_line(TOOL_ERROR))] == ["error"]
    assert [e.kind for e in events_from_line(_line(EDIT))] == ["edit"]
    assert [e.kind for e in events_from_line(_line(TESTS))] == ["test"]
    assert [e.kind for e in events_from_line(_line(COMMIT))] == ["commit"]
    assert [e.kind for e in events_from_line(_line(DONE))] == ["done"]
    assert [e.kind for e in events_from_line(_line({"type": "pr-link", "prNumber": 6}))] == ["pr"]
    # Subagent chatter, command wrappers and junk are ignored.
    assert events_from_line(_line({**PROMPT, "isSidechain": True})) == []
    assert events_from_line(_line({"type": "user", "message": {"content": "<command-name>/clear"}})) == []
    assert events_from_line("{not json") == []


def test_watcher_follows_newest_session_from_its_end(tmp_path: Path) -> None:
    project = tmp_path / "projects" / "demo"
    project.mkdir(parents=True)
    old = project / "old.jsonl"
    old.write_text(_line(PROMPT))
    os.utime(old, (time.time() - 3600, time.time() - 3600))
    session = project / "live.jsonl"
    session.write_text(_line(EDIT))  # history from before we attached

    watcher = ClaudeSessionWatcher(tmp_path / "projects")
    assert watcher.poll() == [] and watcher.path == session, "attach without replaying history"
    with session.open("a") as fh:
        fh.write(_line(TOOL_ERROR))
        fh.write(_line(DONE)[:10])  # a line still being written
    assert [e.kind for e in watcher.poll()] == ["error"]
    with session.open("a") as fh:
        fh.write(_line(DONE)[10:])
    assert [e.kind for e in watcher.poll()] == ["done"]
    assert watcher.poll() == []


def test_watcher_ignores_stale_sessions_and_missing_dirs(tmp_path: Path) -> None:
    project = tmp_path / "projects" / "demo"
    project.mkdir(parents=True)
    stale = project / "stale.jsonl"
    stale.write_text("")
    os.utime(stale, (time.time() - 7200, time.time() - 7200))
    assert ClaudeSessionWatcher(tmp_path / "projects").poll() == []
    assert ClaudeSessionWatcher(tmp_path / "nope").poll() == []


def test_memory_round_trip_and_tolerates_corruption(tmp_path: Path) -> None:
    now = [1_000_000.0]
    path = tmp_path / "cfg" / "buddies.json"
    mem = BuddyMemory.load(path, clock=lambda: now[0])
    assert not mem.knows("slime")
    mem.meet("slime")
    assert mem.pet("slime") == 1 and mem.pet("slime") == 2
    assert mem.save() and path.exists()

    now[0] += 3 * DAY_S
    again = BuddyMemory.load(path, clock=lambda: now[0])
    assert again.knows("slime") and again.get("slime").pets == 2
    assert 2.9 < again.days_away("slime") < 3.1

    path.write_text("{oops")
    assert BuddyMemory.load(path).records == {}


def test_meeting_hatches_strangers_and_welcomes_back_old_friends(tmp_path: Path) -> None:
    now = [5_000_000.0]
    mem = BuddyMemory.load(tmp_path / "b.json", clock=lambda: now[0])
    specs = BUILTIN_SPECS[:2]
    minds = make_minds(specs, owner="t")
    _meet(minds, specs, mem, 0, hatch=True)
    assert all(m.hatching(0) for m in minds)

    now[0] += 2 * DAY_S
    minds = make_minds(specs, owner="t")
    _meet(minds, specs, mem, 0, hatch=True)
    assert not any(m.hatching(0) for m in minds)
    assert [m.greet_kind for m in minds] == ["welcome_back", "welcome_back"]

    minds = make_minds(specs, owner="t")
    _meet(minds, specs, mem, 0, hatch=True)
    assert [m.greet_kind for m in minds] == ["greet", "greet"], "seen moments ago: a plain hello"


def test_hatch_lifecycle_and_egg_frames() -> None:
    frames = [render_egg_frame("kitsune", s) for s in range(EGG_STAGES)]
    for i, f in enumerate(frames):
        assert f.shape == (32, 32, 4) and np.nonzero(f[:, :, 3])[0].max() == 31
        for g in frames[:i]:
            assert not np.array_equal(f, g)

    minds = make_minds(BUILTIN_SPECS[:2], owner="t")
    minds[0].start_hatch(10)
    director = SpeechDirector(random.Random(1), start_tick=10, clock=lambda: 12)
    stages = []
    for tick in range(10, 10 + HATCH_TICKS):
        director.update(minds, tick)
        stages.append(minds[0].egg_stage(tick))
        assert not any(m.speaking(tick) for m in minds), "nobody talks over a hatching"
    assert stages[0] == 0 and stages[-1] == EGG_STAGES - 1 and len(set(stages)) == EGG_STAGES
    hatched_at = 10 + HATCH_TICKS
    director.update(minds, hatched_at)
    assert minds[0].egg_stage(hatched_at) is None
    assert minds[0].speaking(hatched_at) and minds[0].reaction in _GENERIC_LINES["hatch"]
    assert minds[0].card_until == hatched_at + HATCH_CARD_TICKS
    assert not minds[0].just_hatched(hatched_at + 1), "announce only once"


def test_session_reactions_name_calls_and_cooldown() -> None:
    minds = make_minds(BUILTIN_SPECS, owner="t")
    director = SpeechDirector(random.Random(9), greet=False, clock=lambda: 12)
    called = director.observe([SessionEvent("prompt", "ok MOCHI, ship it")], minds, 100)
    assert called and minds[5].speaking(100) and called in _GENERIC_LINES["called"]
    assert not mentions("mochiato please", "Mochi") and mentions("thanks, Raiden!", "Raiden")

    for m in minds:
        m.hush()
    # Within the cooldown, routine events are ignored.
    assert director.observe([SessionEvent("commit")], minds, 110) is None
    # After it, a commit almost always gets a comment.
    hits = 0
    for trial in range(20):
        d = SpeechDirector(random.Random(trial), greet=False, clock=lambda: 12)
        for m in minds:
            m.hush()
        if d.observe([SessionEvent("bash"), SessionEvent("commit")], minds, 500):
            hits += 1
            speaker = next(m for m in minds if m.speaking(500))
            own = [line for lines in _CHARACTER_LINES.values() for line in lines.get("commit", ())]
            assert speaker.reaction in list(_GENERIC_LINES["commit"]) + own
    assert hits >= 15

    director.set_muted(True, minds)
    assert director.observe([SessionEvent("prompt", "Mochi?")], minds, 900) is None


def test_shiny_sparkles_and_card_memory_line() -> None:
    shiny = next(p for p in (roll_profile("slime", owner=f"u{i}") for i in range(5000)) if p.shiny)
    assert shiny.shiny
    rows = card_rows(shiny, 34, pets=3, met=0.0, now=2 * DAY_S)
    flat = "".join(seg[0] for row in rows for seg in row)
    assert "✦ SHINY" in flat and "♥ 3 pets" in flat and "met 2 days ago" in flat

    anchor, region = CellBox(40, 5, 60, 25), CellBox(0, 0, 99, 29)
    lit = [sparkle_overlays(t, anchor, region) for t in range(5)]
    assert all(lit) and len({tuple(o[:2] for o in ovs) for ovs in lit}) > 1, "sparkles should twinkle"

    # Hatching companions show "???" and no sparkles; the fresh card pops up afterwards.
    specs = BUILTIN_SPECS[:1]
    agents = CharacterAgent.create_group(specs, calm=True)
    mind = BuddyMind(profile=shiny, pets=1, met=0.0)
    mind.start_hatch(0)
    agents[0].egg_stage = mind.egg_stage(1)
    frame = render_stage_frame(agents, "beach", 100, 60, 0.0)
    text = "".join(o[2] for o in compose_companion_ui(frame, agents, [mind], 1, 100, 30))
    assert "???" in text and "✦" not in text
    mind.just_hatched(HATCH_TICKS)
    agents[0].egg_stage = None
    frame = render_stage_frame(agents, "beach", 100, 60, 0.0)
    text = "".join(o[2] for o in compose_companion_ui(frame, agents, [mind], HATCH_TICKS + 1, 100, 30, now=DAY_S))
    assert shiny.nickname in text and "DEBUGGING" in text and "1 pet" in text
