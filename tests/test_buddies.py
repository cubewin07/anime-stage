"""Tests for the buddy feel: calm agents, speech, hatching, friendship and the work around them."""

from __future__ import annotations

import json
import os
import random
import time
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from anime_stage import roster
from anime_stage.buddy import (
    BUBBLE_SHOW,
    CARD_TICKS,
    FADE_WINDOW,
    HATCH_TICKS,
    RARITIES,
    TICK_S,
    BuddySession,
    mentions,
    roll_profile,
)
from anime_stage.buddy_lines import GENERIC, LATE, SCENES, SOULS, pick_line
from anime_stage.buddy_ui import (
    BUBBLE_WIDTH,
    BUBBLE_WRAP,
    NARROW_QUIP_CAP,
    CellBox,
    buddy_overlays,
    layout_bubble,
)
from anime_stage.cells import clip, text_width, wrap
from anime_stage.characters import BUILTIN_SPECS, CharacterAgent, CharacterRegistry
from anime_stage.claude_watch import RESCAN_S, ClaudeSessionWatcher, SessionEvent, events_from_line
from anime_stage.companion import LINES, Companion, Config
from anime_stage.engine.egg import render_egg
from anime_stage.layouts import render_grid_frame, render_stage_frame
from anime_stage.memory import DAILY_CAP, DAY_S, LEVELS, NEW_DAY, BuddyMemory, BuddyRecord, level_of
from anime_stage.particles import ParticleSystem
from anime_stage.picker import _render_picker_canvas
from anime_stage.pulse_client import Event
from anime_stage.scenes import SCENE_ORDER
from anime_stage.scenes import SCENES as SCENE_NAMES
from anime_stage.terminal import HalfBlockRenderer, KittyGraphicsRenderer

NOON = 1_800_000_000.0


class FakeWatcher:
    def __init__(self) -> None:
        self.events: list = []

    def poll(self) -> list:
        events, self.events = self.events, []
        return events


class FakeFeed:
    def __init__(self) -> None:
        self.events: list = []

    def poll(self) -> list:
        events, self.events = self.events, []
        return events

    def close(self) -> None:
        pass


class Stage:
    """Buddies with a companion, run like app.py runs them."""

    def __init__(self, tmp_path: Path, *ids: str, known: bool = True, away: float = 0.0, friendship: int = 0,
                 config: Config = None, connected: bool = False, seed: int = 5) -> None:
        ids = ids or ("kitsune", "ronin", "slime")
        self.now = NOON
        self.t = 0.0
        self.rng = random.Random(seed)
        self.memory = BuddyMemory(path=tmp_path / "buddies.json", clock=lambda: self.now)
        if known:
            for cid in ids:
                self.memory.records[cid] = BuddyRecord(NOON - 9 * DAY_S, NOON - away * DAY_S, friendship=friendship)
        self.watcher = FakeWatcher()
        self.session = BuddySession(self.memory, watcher=self.watcher, rng=self.rng, hour=lambda: 14, owner="test")
        specs = [next(s for s in BUILTIN_SPECS if s.id == cid) for cid in ids]
        self.agents = CharacterAgent.create_group(specs, rng=self.rng, calm=True)
        self.particles = ParticleSystem()
        self.companion = Companion(config, feed=FakeFeed, rng=self.rng, clock=lambda: self.now)
        self.companion.__enter__()
        self.companion.voice, self.companion.on_reaction = self.session.voice, self.session.reacted
        self.session.cast(specs, 0)
        if connected:
            self.companion._feed.events.append(Event(kind="ready"))

    @property
    def minds(self):
        return self.session.minds

    @property
    def speaking(self):
        return [m for m in self.minds if m.speaking(self.session.tick)]

    def run(self, seconds: float, dt: float = 0.1) -> list:
        said = []
        for _ in range(max(1, round(seconds / dt))):
            self.t += dt
            self.now += dt
            before = [(m.said_at, m.text) for m in self.minds]
            systems = [self.particles] * len(self.agents)
            self.companion.update(self.agents, systems, dt)
            self.session.update(self.agents, systems, self.t, "sakura",
                                work=self.companion.enabled, pulse=self.companion.connected)
            for agent in self.agents:
                agent.step(dt, self.rng, particles=self.particles)
            assert len(self.speaking) <= 1, "one bubble at a time"
            said += [m.text for m, b in zip(self.minds, before) if m.text and (m.said_at, m.text) != b]
        return said

    def pulse(self, topic: str, **data) -> list:
        self.companion._feed.events.append(Event(topic=topic, data=data))
        return self.run(0.1)

    def draw(self, cols: int, rows: int):
        frame = render_stage_frame(self.agents, "sakura", cols * 2, rows * 4, self.t)
        return frame, buddy_overlays(self.session, frame, self.agents, cols, rows)


def lines(cid: str, kind: str) -> set:
    return set(SOULS[cid].lines.get(kind, ())) | set(GENERIC[kind])


# ---------------------------------------------------------------- who they are
def test_every_character_and_scene_has_its_own_words() -> None:
    assert set(SOULS) == {d.id for d in roster.all_defs()}
    assert len({s.nickname for s in SOULS.values()}) == len(SOULS)
    assert set(SCENES) == set(SCENE_ORDER)
    for cid, soul in SOULS.items():
        assert {"greet", "idle", "pet", "poke", "pass", "fail", "close"} <= set(soul.lines), cid
        assert set(soul.lines) <= set(GENERIC), cid


def test_profiles_are_deterministic_and_stats_follow_rarity() -> None:
    profiles = [roll_profile(c, owner=f"user{i}") for i in range(300) for c in ("kitsune", "oni")]
    assert roll_profile("oni", owner="a") == roll_profile("oni", owner="a")
    assert {p.rarity for p in profiles} >= {"common", "uncommon", "rare"}
    for p in profiles:
        floor = RARITIES[p.rarity][1]
        assert max(v for _, v in p.stats) >= floor + 50
        assert all(1 <= v <= 100 for _, v in p.stats)
        assert len(p.stars) == list(RARITIES).index(p.rarity) + 1
    assert 0 < sum(p.shiny for p in profiles) < 30


def test_lines_know_the_time_the_scene_and_the_friendship() -> None:
    def said(cid, kind, **kw):
        return {pick_line(cid, kind, random.Random(i), **kw) for i in range(400)}

    assert said("ronin", "idle", hour=2) & set(LATE)
    assert not said("ronin", "idle", hour=14) & set(LATE)
    assert set(SCENES["beach"]) <= said("neko", "scene", scene_id="beach")
    assert set(SOULS["oni"].lines["close"]) <= said("oni", "idle", close=True)
    assert not set(SOULS["oni"].lines["close"]) & said("oni", "idle")
    assert "boing" not in said("slime", "poke", recent=["boing"])
    assert "*boing*" not in said("slime", "poke", recent=["*boing*"])


# ---------------------------------------------------------------- calm agents
def test_calm_agents_stay_put_and_rest_most_of_the_time() -> None:
    agents = CharacterAgent.create_group(BUILTIN_SPECS[:3], rng=random.Random(4), calm=True)
    assert [a.facing for a in agents] == [1, -1, -1]
    start = [(a.x, a.depth) for a in agents]
    rng, seen = random.Random(2), []
    for _ in range(4000):
        for a in agents:
            a.step(0.1, rng)
            seen.append(a.action)
    assert [(a.x, a.depth) for a in agents] == start
    assert set(seen) <= {"idle", "quirk", "sleep"}
    assert "quirk" in seen and seen.count("idle") > 0.7 * len(seen)


def test_resting_buddies_breathe_smoothly_and_blink() -> None:
    agent = CharacterAgent.create_group(BUILTIN_SPECS[:1], calm=True)[0]
    rng = random.Random(1)
    agent.set_action("idle", duration=99.0, rng=rng)
    frames = []
    for i in range(24 * 9):
        agent.step(1 / 24, rng)
        frames.append(agent.spec.render_sprite(96, i / 24, live=agent.perform()).tobytes())
    rested = frames[24 * 3 :]
    assert agent.performer is not None and agent.performer.settled
    changes = sum(a != b for a, b in zip(rested, rested[1:]))
    assert 5 * 6 <= changes <= 14 * 6, "about ten small movements a second"

    held = {agent.spec.render_sprite(96, t, live=agent.performer).tobytes() for t in np.arange(0.0, 8.0, 1 / 24)}
    assert len(held) >= 2, "blinks even between two poses"


def test_lips_move_while_a_buddy_starts_to_talk() -> None:
    agent = CharacterAgent.create_group(BUILTIN_SPECS[:1], calm=True)[0]
    assert not agent.lips
    agent.say("Hello there!", 4.0)
    assert agent.lips
    rng = random.Random(1)
    for _ in range(60):
        agent.step(0.05, rng)
    assert agent.chatter and not agent.lips, "the bubble stays longer than the voice"


def test_boxes_do_not_hop_with_the_pose_and_cover_grid_panels() -> None:
    agents = CharacterAgent.create_group(BUILTIN_SPECS[:3], rng=random.Random(4), calm=True)
    boxes = []
    for action in ("idle", "jump", "wave", "slump"):
        for a in agents:
            a.set_action(action, duration=2.0, rng=random.Random(1))
        render_stage_frame(agents, "cyber", 240, 128, 0.4)
        boxes.append([a.sprite_box for a in agents])
    assert all(b == boxes[0] for b in boxes)

    specs = BUILTIN_SPECS[:4]
    panels = CharacterAgent.create_group(specs, confined=True, calm=True)
    render_grid_frame(specs, "cyber", 160, 100, 0.0, panel_agents=panels)
    assert len({a.region_box for a in panels}) == 4
    for a in panels:
        rx0, ry0, rx1, ry1 = a.region_box
        bx0, by0, bx1, by1 = a.sprite_box
        assert 0 <= rx0 <= bx0 < bx1 <= rx1 <= 160 and 0 <= ry0 <= by0 < by1 <= ry1 <= 100


# ---------------------------------------------------------------- speech
def test_greets_and_then_only_remarks_now_and_then(tmp_path: Path) -> None:
    stage = Stage(tmp_path)
    assert stage.run(4 * TICK_S - 0.2) == []
    (hello,) = stage.run(1.0)
    assert any(hello in lines(c, "greet") for c in ("kitsune", "ronin", "slime"))
    said = stage.run(600)
    assert 5 <= len(said) <= 14
    assert len(set(said)) > len(said) // 2


def test_bubbles_fade_and_go(tmp_path: Path) -> None:
    mind = Stage(tmp_path).minds[0]
    mind.say("hm.", 100)
    assert mind.speaking(100) and not mind.fading(100)
    assert mind.fading(100 + BUBBLE_SHOW - FADE_WINDOW) and mind.speaking(100 + BUBBLE_SHOW - 1)
    assert not mind.speaking(100 + BUBBLE_SHOW)


def test_old_friends_are_glad_to_see_you(tmp_path: Path) -> None:
    (hello,) = Stage(tmp_path, "oni", away=3).run(3)
    assert hello in GENERIC["welcome_back"]
    (hello,) = Stage(tmp_path, "oni", away=0.1).run(3)
    assert hello in lines("oni", "greet")


def test_keys_focus_talk_card_mute(tmp_path: Path) -> None:
    stage = Stage(tmp_path)
    s = stage.session
    stage.run(0.1)
    for key, focus in (("TAB", 1), ("RIGHT", 2), ("RIGHT", 0), ("LEFT", 2)):
        assert s.handle_key(key, stage.agents) and s.focus == focus
    assert s.handle_key("t", stage.agents)
    assert stage.speaking == [stage.minds[2]] and stage.speaking[0].text in lines("slime", "poke")
    s.handle_key("m", stage.agents)
    assert not stage.speaking and s.toast[0] == "speech muted"
    assert stage.run(400) == []
    s.handle_key("m", stage.agents)
    s.handle_key("i", stage.agents)
    _, overlays = stage.draw(110, 32)
    assert "DEBUGGING" in "".join(o[2] for o in overlays)
    assert not s.handle_key("d", stage.agents)


# ---------------------------------------------------------------- hatching
def test_strangers_hatch_once(tmp_path: Path) -> None:
    stage = Stage(tmp_path, "witch", "slime", known=False)
    stage.run(HATCH_TICKS * TICK_S / 2)
    assert all(0.4 < a.egg < 0.6 for a in stage.agents)
    _, overlays = stage.draw(110, 32)
    text = "".join(o[2] for o in overlays)
    assert "???" in text and "Stella" not in text, "no spoilers"
    stage.session.handle_key("SPACE", stage.agents)
    stage.session.handle_key("t", stage.agents)
    assert not stage.speaking and stage.minds[0].record.pets == 0, "still an egg"

    (first_words,) = stage.run(HATCH_TICKS * TICK_S / 2 + 0.2)
    assert first_words in GENERIC["hatch"]
    assert all(a.egg is None for a in stage.agents)
    assert "Stella" in "".join(o[2] for o in stage.draw(110, 32)[1])
    assert "PATIENCE" in "".join(o[2] for o in stage.draw(110, 32)[1]), "shows its card"
    stage.run(CARD_TICKS * TICK_S)
    assert "PATIENCE" not in "".join(o[2] for o in stage.draw(110, 32)[1])

    stage.session.cast([a.spec for a in stage.agents], stage.session.tick)
    assert not any(m.hatching for m in stage.minds)


def test_an_interrupted_egg_hatches_next_time(tmp_path: Path) -> None:
    stage = Stage(tmp_path, "witch", known=False)
    stage.run(HATCH_TICKS * TICK_S / 2)
    stage.memory.save()
    specs = [a.spec for a in stage.agents]

    def hatches(hatch: bool = True) -> bool:
        memory = BuddyMemory.load(stage.memory.path, stage.memory.clock)
        session = BuddySession(memory, hatch=hatch, owner="test")
        session.cast(specs, 0)
        memory.save()
        return session.minds[0].hatching

    assert hatches(), "you left before it was out"
    stage.run(HATCH_TICKS * TICK_S)
    stage.memory.save()
    assert not hatches()


def test_egg_wobbles_cracks_and_glows() -> None:
    accent = roster.get("oni").accent
    eggs = [render_egg(accent, 96, p) for p in (0.0, 0.2, 0.7, 1.0)]
    assert all(e.shape == eggs[0].shape and (e[..., 3] > 0).sum() > 400 for e in eggs)
    assert len({e.tobytes() for e in eggs}) == 4
    assert not np.array_equal(render_egg(roster.get("slime").accent, 96, 0.0), eggs[0]), "in its own colours"
    for size in (8, 13, 40, 300):
        assert render_egg(accent, size, 0.9).shape[0] == size


# ---------------------------------------------------------------- friendship
def test_petting_shows_hearts_and_wakes_a_sleeper(tmp_path: Path) -> None:
    stage = Stage(tmp_path, "neko")
    stage.run(0.1)
    stage.agents[0].set_action("sleep", duration=60.0, rng=stage.rng)
    stage.session.handle_key("SPACE", stage.agents)
    stage.run(0.1)
    assert stage.agents[0].action == "idle" and stage.agents[0].face_override == "joy"
    assert "♥" in "".join(o[2] for o in stage.draw(110, 32)[1])
    assert stage.minds[0].record.pets == 1
    stage.run(4)
    assert "♥" not in "".join(o[2] for o in stage.draw(110, 32)[1])


def test_nobody_talks_in_their_sleep(tmp_path: Path) -> None:
    stage = Stage(tmp_path, "witch", "slime")
    stage.run(20)

    def sleep() -> None:
        for agent in stage.agents:
            agent.set_action("sleep", duration=900.0, rng=stage.rng)

    sleep()
    for _ in range(12):
        stage.watcher.events = [SessionEvent("error")]
        assert stage.run(20) == []
        stage.session.scene_changed("beach", stage.agents)
        assert not stage.speaking
    stage.session.handle_key("t", stage.agents)
    assert stage.agents[0].action == "idle" and stage.speaking
    stage.run(20)
    sleep()
    stage.watcher.events = [SessionEvent("prompt", "mochi!")]
    stage.run(1.2)
    assert [a.action for a in stage.agents] == ["sleep", "idle"]


def test_friendship_takes_days_not_a_held_key(tmp_path: Path) -> None:
    now = [NOON]
    memory = BuddyMemory(path=tmp_path / "b.json", clock=lambda: now[0])
    for _ in range(500):
        rec = memory.pet("oni")
    assert (rec.pets, rec.friendship) == (500, DAILY_CAP)
    now[0] += DAY_S
    assert memory.meet("oni").friendship == DAILY_CAP + NEW_DAY
    memory.win("oni")
    assert rec.friendship > DAILY_CAP + NEW_DAY
    assert [level_of(need) for need, _ in LEVELS] == list(range(len(LEVELS)))
    assert level_of(LEVELS[1][0] - 1) == 0


def test_a_stage_left_open_is_not_time_apart(tmp_path: Path) -> None:
    stage = Stage(tmp_path, "oni")
    before = stage.minds[0].record.friendship
    stage.now += 3 * DAY_S
    stage.session.still_here()
    assert stage.memory.days_away("oni") == 0.0
    assert stage.minds[0].record.friendship == before + NEW_DAY


def test_a_new_level_is_celebrated(tmp_path: Path) -> None:
    stage = Stage(tmp_path, "yurei", friendship=LEVELS[1][0] - NEW_DAY - 1)
    stage.run(0.1)
    stage.session.handle_key("h", stage.agents)
    assert stage.session.toast[0] == f"♥ Yuki: {LEVELS[1][1]}"
    assert stage.speaking[0].text in lines("yurei", "level_up")


def test_memory_survives_restarts_other_windows_and_damage(tmp_path: Path) -> None:
    path = tmp_path / "deep" / "buddies.json"
    clock = lambda: NOON  # noqa: E731
    first, second = BuddyMemory.load(path, clock), BuddyMemory.load(path, clock)
    first.pet("oni")
    second.pet("idol")
    assert first.save() and second.save()
    both = BuddyMemory.load(path, clock)
    assert both.knows("oni") and both.knows("idol"), "two windows do not erase each other"
    assert both.records["oni"] == first.records["oni"]
    assert [p.name for p in path.parent.iterdir()] == ["buddies.json"]

    # Files from the first buddy version have no friendship yet.
    path.write_text(json.dumps({"version": 1, "buddies": {"neko": {"met": 5, "last_seen": 6, "pets": 7}}}))
    old = BuddyMemory.load(path, clock).records["neko"]
    assert (old.pets, old.friendship) == (7, 0)
    for junk in ("", "[]", "{", '{"buddies": 3}', '{"buddies": {"neko": {"met": NaN, "last_seen": Infinity}}}',
                 '{"buddies": {"neko": null, "oni": {"met": "x"}}}', "[" * 100_000, "\xff"):
        path.write_text(junk, encoding="latin-1")
        assert BuddyMemory.load(path, clock).records == {}, junk[:40]


def test_two_panes_with_the_same_buddy_add_up(tmp_path: Path) -> None:
    path, now = tmp_path / "b.json", [NOON]
    clock = lambda: now[0]  # noqa: E731
    first, second = BuddyMemory.load(path, clock), BuddyMemory.load(path, clock)
    for memory, pets in ((first, 3), (second, 2)):
        memory.meet("oni")
        for _ in range(pets):
            memory.pet("oni")
        assert memory.save()
    rec = BuddyMemory.load(path, clock).records["oni"]
    assert (rec.pets, rec.friendship) == (5, NEW_DAY + 5), "the day counts once"

    on_screen = first.records["oni"]
    for _ in range(4):  # an idle pane must not undo anything, nor count twice
        first.meet("oni")
        second.meet("oni")
        assert first.save() and second.save()
    assert BuddyMemory.load(path, clock).records["oni"].pets == on_screen.pets == 5
    for memory in (first, second):
        for _ in range(50):
            memory.pet("oni")
        memory.save()
    assert second.records["oni"].today == DAILY_CAP and second.records["oni"].pets == 105
    now[0] += DAY_S
    for memory in (first, second):
        memory.meet("oni")
        memory.save()
    assert BuddyMemory.load(path, clock).records["oni"].friendship == DAILY_CAP + NEW_DAY


def test_unwritable_memory_is_not_fatal(tmp_path: Path) -> None:
    (tmp_path / "file").write_text("")
    memory = BuddyMemory.load(tmp_path / "file" / "buddies.json")
    memory.pet("oni")
    assert memory.save() is False


# ---------------------------------------------------------------- work, from Pulse
def test_pulse_reactions_come_in_their_own_words(tmp_path: Path) -> None:
    stage = Stage(tmp_path, "mecha", connected=True)
    stage.run(20)
    before = stage.minds[0].record.friendship
    said = stage.pulse("dev/test/pass", repo="me/app")
    assert said and said[0] in lines("mecha", "pass")
    assert stage.minds[0].record.friendship == before + 2
    assert stage.agents[0].action != "idle", "and it moves, too"
    stage.run(20)
    said = stage.pulse("dev/test/fail", repo="me/app")
    assert said and said[0] in lines("mecha", "fail")
    assert stage.agents[0].action == "slump"


def test_lines_from_companion_toml_and_repo_names_are_kept(tmp_path: Path) -> None:
    config = Config(lines={**LINES, "pass": ("custom!",)})
    stage = Stage(tmp_path, "mecha", config=config, connected=True)
    stage.run(20)
    assert stage.pulse("dev/test/pass", repo="me/app") == ["custom!"]
    stage.run(20)
    stage.companion._feed.events.append(Event(topic="state/dev/agents", data={"sessions": {"s": "waiting"}}))
    said = stage.pulse("dev/agent/waiting", session="s", repo="me/app")
    assert said and "app" in said[0]


def test_an_agent_that_waits_is_announced_after_hatching(tmp_path: Path) -> None:
    stage = Stage(tmp_path, "witch", known=False, connected=True)
    stage.run(2)
    stage.companion._feed.events.append(Event(topic="state/dev/agents", data={"sessions": {"s": "waiting"}}))
    assert stage.pulse("dev/agent/waiting", session="s", repo="me/app") == []
    said = stage.run(5)
    assert any("app" in line for line in said), said


def test_focus_session_keeps_buddies_quiet(tmp_path: Path) -> None:
    stage = Stage(tmp_path)
    stage.run(0.1)
    for agent in stage.agents:
        agent.muted = True
    stage.session.handle_key("t", stage.agents)
    stage.session.update(stage.agents, [stage.particles] * 3, stage.t, "sakura")
    assert not stage.speaking


# ---------------------------------------------------------------- work, from Claude Code
def test_without_pulse_the_transcript_reports_the_work(tmp_path: Path) -> None:
    stage = Stage(tmp_path, "witch")
    stage.run(20)
    said = []
    for _ in range(12):
        stage.watcher.events = [SessionEvent("test"), SessionEvent("error")]
        said += stage.run(20)
    assert set(said) & lines("witch", "error") and not set(said) & {"*holds breath*"}
    assert len(set(said) & (lines("witch", "error"))) >= 2


def test_with_pulse_the_transcript_only_calls_names(tmp_path: Path) -> None:
    stage = Stage(tmp_path, "witch", "slime", connected=True)
    stage.run(20)
    said = []
    for _ in range(12):
        stage.watcher.events = [SessionEvent("error"), SessionEvent("commit")]
        said += stage.run(20)
    assert not set(said) & (lines("witch", "error") | lines("slime", "error"))
    stage.watcher.events = [SessionEvent("prompt", "hey mochi, fix this")]
    said = stage.run(1.2)
    assert stage.speaking[0].profile.nickname == "Mochi" and stage.speaking[0].text in lines("slime", "called")


def test_commits_count_even_if_nobody_comments(tmp_path: Path) -> None:
    stage = Stage(tmp_path, "witch")
    stage.run(20)
    before = stage.minds[0].record.friendship
    stage.watcher.events = [SessionEvent("commit"), SessionEvent("prompt", "thanks, stella")]
    stage.run(2)
    stage.session.handle_key("m", stage.agents)
    stage.watcher.events = [SessionEvent("commit")]
    stage.run(2)
    assert stage.minds[0].record.friendship == before + 4


def test_names_are_whole_words() -> None:
    assert mentions("Hi MOCHI!", "Mochi") and mentions("mochi", "Mochi")
    assert not mentions("mochiko", "Mochi") and not mentions("anything", "")


def test_switching_the_companion_off_stops_the_watching(tmp_path: Path) -> None:
    stage = Stage(tmp_path, "slime")
    stage.run(20)
    stage.companion.toggle(stage.agents)
    stage.watcher.events = [SessionEvent("prompt", "mochi?")]
    stage.run(3)
    assert stage.watcher.events, "not even read"


def _line(record: dict) -> str:
    return json.dumps(record, ensure_ascii=False) + "\n"


def _tool(name: str, **tool_input) -> dict:
    return {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": name, "input": tool_input}]}}


PROMPT = {"type": "user", "message": {"role": "user", "content": "hey Mochi, can you run the tests?"}}
TOOL_ERROR = {"type": "user", "message": {"content": [{"type": "tool_result", "is_error": True, "content": "boom"}]}}
DONE = {"type": "assistant", "message": {"content": [{"type": "text", "text": "ok"}], "stop_reason": "end_turn"}}


@pytest.mark.parametrize("record, kinds", [
    (PROMPT, ["prompt"]),
    (TOOL_ERROR, ["error"]),
    (_tool("Edit"), ["edit"]),
    (_tool("Bash", command="uv run pytest -q"), ["test"]),
    (_tool("Bash", command="git commit -m x"), ["commit"]),
    (_tool("Bash", command="ls"), ["bash"]),
    (DONE, ["done"]),
    ({"type": "pr-link", "prNumber": 6}, ["pr"]),
    ({**PROMPT, "isSidechain": True}, []),
    ({**PROMPT, "isMeta": True}, []),
    ({**PROMPT, "isCompactSummary": True}, []),
    ({"type": "user", "message": {"content": "<command-name>/clear"}}, []),
])
def test_transcript_lines_become_coarse_events(record: dict, kinds: list) -> None:
    assert [e.kind for e in events_from_line(_line(record))] == kinds


def test_watcher_follows_a_session_from_its_end(tmp_path: Path) -> None:
    project = tmp_path / "projects" / "demo"
    project.mkdir(parents=True)
    old = project / "old.jsonl"
    old.write_text(_line(PROMPT))
    os.utime(old, (time.time() - 3600, time.time() - 3600))
    live = project / "live.jsonl"
    live.write_text(_line(DONE))  # from before we attached

    watcher = ClaudeSessionWatcher(tmp_path / "projects")
    assert watcher.poll() == []
    prompt = _line({"type": "user", "message": {"content": "もち Zoë"}}).encode()
    cut = prompt.index("ë".encode()) + 1  # in the middle of a character
    for part, expected in ((_line(TOOL_ERROR).encode() + prompt[:cut], [SessionEvent("error")]),
                           (prompt[cut:], [SessionEvent("prompt", "もち Zoë")]), (b"{junk\n", [])):
        with live.open("ab") as fh:
            fh.write(part)
        assert watcher.poll() == expected


class Sessions:
    """Transcripts of several sessions, with a clock."""

    def __init__(self, root: Path) -> None:
        self.root, self.now = root / "demo", NOON
        self.root.mkdir()
        self.watcher = ClaudeSessionWatcher(root, clock=lambda: self.now)

    def write(self, name: str, *texts: str, age: float = 0.0) -> None:
        when = time.strftime("%Y-%m-%dT%H:%M:%S.123Z", time.gmtime(self.now - age))
        with (self.root / name).open("a") as fh:
            for text in texts:
                fh.write(_line({"type": "user", "message": {"content": text}, "timestamp": when}))
        os.utime(self.root / name, (self.now, self.now))

    def heard(self, seconds: int) -> list:
        out = []
        for _ in range(seconds):
            self.now += 1.0
            out += [e.text for e in self.watcher.poll()]
        return out


def test_watcher_hears_every_session_that_is_in_use(tmp_path: Path) -> None:
    s = Sessions(tmp_path)
    s.write("a.jsonl", "old")
    s.write("b.jsonl", "old")
    assert s.heard(1) == []
    said, heard = [], []
    for i in range(30):
        said.append(f"prompt {i}")
        s.write("ab"[i % 2] + ".jsonl", said[-1])
        heard += s.heard(1)
    assert heard == said


def test_watcher_hears_the_first_prompt_of_a_session(tmp_path: Path) -> None:
    s = Sessions(tmp_path)
    s.write("resumed.jsonl", "from yesterday")
    os.utime(s.root / "resumed.jsonl", (NOON - DAY_S, NOON - DAY_S))
    assert s.heard(3) == []
    s.write("new.jsonl", "hi mochi")
    assert s.heard(12) == ["hi mochi"]
    s.write("resumed.jsonl", "back again")
    assert s.heard(12) == ["back again"]
    s.write("copy.jsonl", "from yesterday", age=DAY_S)  # resuming can copy the history
    s.write("copy.jsonl", "now")
    assert s.heard(12) == ["now"]


def test_watcher_drops_what_it_missed_while_nobody_listened(tmp_path: Path) -> None:
    s = Sessions(tmp_path)
    s.write("a.jsonl", "old")
    s.heard(2)
    s.write("a.jsonl", "said while the picker was open")
    s.now += 600
    assert s.heard(12) == []
    s.write("a.jsonl", "and now?")
    assert s.heard(1) == ["and now?"]


def test_watcher_without_a_session_looks_only_now_and_then(tmp_path: Path) -> None:
    now = [NOON]
    stale = tmp_path / "demo" / "stale.jsonl"
    stale.parent.mkdir()
    stale.write_text("")
    os.utime(stale, (NOON - 7200, NOON - 7200))
    watcher = ClaudeSessionWatcher(tmp_path, clock=lambda: now[0])
    scans = []
    transcripts = watcher._transcripts
    watcher._transcripts = lambda: scans.append(1) or transcripts()
    for _ in range(30):
        assert watcher.poll() == []
        now[0] += 1.0
    assert len(scans) == 30 / RESCAN_S
    assert ClaudeSessionWatcher(tmp_path / "nope").poll() == []


# ---------------------------------------------------------------- drawing
def test_bubble_goes_beside_then_above_then_inline() -> None:
    region, anchor = CellBox(0, 0, 109, 31), CellBox(60, 10, 80, 25)
    text = "i blessed your next commit. you're welcome."
    left = layout_bubble(text, anchor, region, prefer=-1)
    assert left.box.width == BUBBLE_WIDTH and left.box.right < anchor.left
    assert left.tails == [(left.tails[0][0], anchor.left - 1, "─")]
    assert all(len(line) <= BUBBLE_WRAP for line in left.lines)
    assert layout_bubble(text, anchor, CellBox(0, 0, 119, 31), prefer=1).box.left > anchor.right

    above = layout_bubble(text, anchor, region, obstacles=[CellBox(30, 12, 58, 25), CellBox(82, 12, 109, 25)])
    assert not above.inline and above.box.bottom < anchor.top

    inline = layout_bubble(text, CellBox(2, 1, 30, 8), CellBox(0, 0, 32, 9))
    assert inline.inline and len(inline.lines[0]) <= NARROW_QUIP_CAP + 2


def test_bubble_keeps_clear_of_the_card(tmp_path: Path) -> None:
    region, card = CellBox(0, 0, 109, 31), CellBox(1, 1, 36, 17)
    for anchor in (CellBox(45, 10, 65, 27), CellBox(38, 20, 60, 30), CellBox(20, 18, 107, 30)):
        for prefer in (-1, 1):
            bubble = layout_bubble("hello", anchor, region, prefer=prefer, taken=card)
            assert bubble.inline or not bubble.box.overlaps(card)


@pytest.mark.parametrize("cols, rows", [(110, 32), (80, 24), (40, 50), (30, 10), (12, 5), (2, 2)])
def test_text_stays_on_the_screen(tmp_path: Path, cols: int, rows: int) -> None:
    stage = Stage(tmp_path)
    stage.run(3)
    stage.session.handle_key("SPACE", stage.agents)
    stage.session.handle_key("i", stage.agents)
    for focus in range(3):
        stage.session.handle_key("TAB", stage.agents)
        stage.session.handle_key("t", stage.agents)
        stage.session.handle_key("h", stage.agents)
        stage.session.notify("a note that is longer than some panes are wide")
        frame, overlays = stage.draw(cols, rows)
        assert overlays
        for row, col, text, *_ in overlays:
            assert 0 <= row < rows and 0 <= col and col + len(text) <= cols, (row, col, text)


def test_wide_text_is_measured_in_cells(tmp_path: Path) -> None:
    assert text_width("Zoe\u0301 フリ") == 8 and clip("フリーレン", 5) == "フリ"
    assert wrap("i blessed it", 9) == ["i blessed", "it"]
    lines = wrap("もう一度やってみよう ok がんばって", 10)
    assert all(text_width(line) <= 10 for line in lines)
    assert "".join(lines).replace(" ", "") == "もう一度やってみようokがんばって"

    stage = Stage(tmp_path, "witch")
    stage.run(1)
    mind = stage.minds[0]
    mind.profile = replace(mind.profile, nickname="フリーレン")
    stage.session._say(mind, "フリーレンのテストが失敗しました。もう一度やってみよう", True)
    stage.session.show_card = True
    stage.session.notify("♥ フリーレン: friend")
    for cols, rows in ((110, 32), (30, 12), (9, 5)):
        _, overlays = stage.draw(cols, rows)
        taken: dict = {}
        for row, col, text, *_ in overlays:
            assert 0 <= col and col + text_width(text) <= cols
            if text.strip():
                taken.setdefault(row, []).append((col, col + text_width(text)))
        if cols == 110:
            for spans in taken.values():
                spans.sort()
                assert all(a[1] <= b[0] for a, b in zip(spans, spans[1:])), spans
    half = HalfBlockRenderer().render_to_ansi(
        np.zeros((8, 7, 3), dtype=np.uint8), overlays=[(1, 2, "フリーレン", (9, 9, 9), None)])
    assert "mフリ\x1b" in half


def test_overlay_attributes_do_not_leak() -> None:
    frame = np.zeros((20, 40, 3), dtype=np.uint8)
    overlays = [(1, 2, "Mochi", (153, 153, 153), None, "3"), (2, -2, "plain", (255, 255, 255), (0, 0, 0))]
    half = HalfBlockRenderer().render_to_ansi(frame, overlays=overlays)
    assert "\x1b[0;3;38;2;153;153;153;48;2;0;0;0mMochi\x1b[0m" in half
    assert "\x1b[3;1H\x1b[0;38;2;255;255;255;48;2;0;0;0main\x1b[0m" in half, "clipped on the left"
    kitty = KittyGraphicsRenderer().render_to_ansi(frame, overlays=overlays, cols=40, rows=10)
    assert "\x1b[0;3;38;2;153;153;153mMochi\x1b[0m" in kitty, "the picture stays visible behind it"


def test_picker_introduces_the_buddy() -> None:
    specs = CharacterRegistry().all()
    stella = next(i for i, s in enumerate(specs) if s.id == "witch")
    profile = roll_profile("witch", owner="test")

    def text(cursor=stella, **kw) -> str:
        return "".join(o[2] for o in _render_picker_canvas(
            100, 30, 100, 60, specs, cursor, {specs[0].id}, "stage", "sakura", 0.0, **kw)[1])

    buddy = text(feel="buddy", profile=profile)
    assert "BUDDY" in buddy and "Stella the Starlight Witch" in buddy and profile.stars in buddy
    assert "the Sakura" not in text(cursor=0, feel="buddy", profile=roll_profile("kitsune", owner="test"))
    assert "LIVELY" in text(feel="lively", profile=profile)


@pytest.mark.parametrize("scene", SCENE_ORDER)
def test_picker_shows_the_whole_scene_name(scene: str) -> None:
    specs = CharacterRegistry().all()
    _, overlays = _render_picker_canvas(100, 30, 100, 60, specs, 0, {s.id for s in specs}, "stage", scene, 0.0)
    assert SCENE_NAMES[scene].name in "".join(o[2] for o in overlays)
