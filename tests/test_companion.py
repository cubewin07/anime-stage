"""Tests for the work companion: reactions to Pulse events, lasting states and config."""

from __future__ import annotations

import os
import random
import shutil
import subprocess
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

import pytest

from anime_stage.app import _help_overlays
from anime_stage.characters import BUILTIN_SPECS, CharacterAgent, update_agent_interactions
from anime_stage.companion import (
    BREAK_LENGTH,
    BREAK_REPEAT,
    FRONT,
    IDLE_DELAY,
    Companion,
    Config,
    ConfigError,
    Feed,
    load_config,
    parse_config,
)
from anime_stage.particles import ParticleSystem
from anime_stage.pulse_client import Client, Event
from anime_stage.terminal import HalfBlockRenderer

NOON = datetime(2026, 12, 1, 12, 0).timestamp()


class FakeFeed:
    def __init__(self) -> None:
        self.events: list = []
        self.closed = False

    def poll(self) -> list:
        events, self.events = self.events, []
        return events

    def close(self) -> None:
        self.closed = True


class Stage:
    """A cast, a companion and a clock that the test controls."""

    def __init__(self, *ids: str, config: Config = None, start: float = NOON) -> None:
        self.rng = random.Random(3)
        self.now = start
        specs = [next(s for s in BUILTIN_SPECS if s.id == i) for i in ids or ("kitsune", "ronin", "slime")]
        self.agents = CharacterAgent.create_group(specs, rng=self.rng)
        for agent in self.agents:  # only the companion speaks, and nobody meets
            agent.brain.chatter_cooldown = agent.emote_cooldown = 1e9
        self.particles = ParticleSystem()
        self.companion = Companion(config, rng=self.rng, clock=lambda: self.now, feed=FakeFeed)
        self.companion.__enter__()
        self.send(Event(kind="ready"))

    def send(self, *events: Event) -> None:
        self.companion._feed.events.extend(events)
        self.run(0.0)

    def event(self, topic: str, replay: bool = False, cleared: bool = False, ts: str = "", **data) -> None:
        self.send(Event(topic=topic, data=data, ts=ts, retain=cleared, _no_data=cleared, replay="state" if replay else None))

    def run(self, seconds: float, dt: float = 0.05) -> None:
        for _ in range(max(1, round(seconds / dt))):
            step = dt if seconds else 0.0
            self.now += step
            self.companion.update(self.agents, [self.particles] * len(self.agents), step)
            update_agent_interactions(self.agents, step, self.rng, particles=self.particles)

    def skip(self, seconds: float) -> None:
        """Let time pass in frames of a minute, without animating."""
        end = self.now + seconds
        while self.now < end:
            self.now = min(end, self.now + 60)
            self.companion.update(self.agents, [self.particles] * len(self.agents), 0.0)

    @property
    def actions(self) -> list:
        return [a.action for a in self.agents]

    @property
    def bubbles(self) -> list:
        return [a.chatter for a in self.agents if a.chatter]

    def agent_state(self, **sessions: str) -> None:
        self.event("state/dev/agents", sessions=sessions, waiting=list(sessions.values()).count("waiting"))


def test_pass_and_fail_move_the_whole_cast_and_the_mood_fades() -> None:
    stage = Stage()
    stage.event("dev/test/fail", repo="me/app")
    assert stage.actions == ["slump"] * 3
    assert {a.face for a in stage.agents} == {"sad"}
    assert {a.brain.mood for a in stage.agents} == {"grumpy"}
    assert len(stage.bubbles) == 1
    stage.run(60)
    assert not any(a.brain.nudges for a in stage.agents)
    assert "slump" not in stage.actions

    for agent in stage.agents:
        agent.brain.needs.rest = 0.0  # a tired character would stay sleepy
    stage.event("dev/build/pass", repo="me/app")
    assert stage.actions == ["jump"] * 3
    assert {a.brain.mood for a in stage.agents} == {"excited"}


def test_failing_twice_is_noticed_per_repository() -> None:
    config = parse_config({"lines": {"fail": ["first"], "fail_again": ["again"]}})
    stage = Stage(config=config)
    for repo, want in (("me/a", "first"), ("me/a", "again"), ("me/b", "first")):
        stage.event("dev/test/fail", repo=repo)
        assert stage.bubbles == [want]
        stage.run(10)
    stage.event("dev/test/pass", repo="me/a")
    stage.run(10)
    stage.event("dev/test/fail", repo="me/a")
    assert stage.bubbles == ["first"]


@pytest.mark.parametrize("order", [(0, 1), (1, 0)])
def test_a_test_result_wins_over_the_end_of_its_command(order) -> None:
    stage = Stage()
    events = [Event(topic="dev/cmd/end", data={"exit": 1}), Event(topic="dev/test/fail", data={"exit": 1})]
    stage.send(*(events[i] for i in order))
    assert stage.actions == ["slump"] * 3


def test_events_for_one_or_two_characters() -> None:
    stage = Stage("ronin", "idol", "kitsune")
    before = stage.actions
    stage.event("dev/agent/done", repo="me/app", session="s")
    assert stage.bubbles == ["app: finished!"]
    speaker = next(a for a in stage.agents if a.chatter)
    assert speaker.action == "wave" and speaker.brain.traits.sociability == max(
        a.brain.traits.sociability for a in stage.agents
    )
    assert sum(a != b for a, b in zip(stage.actions, before)) <= 1

    stage = Stage("ronin", "idol", "kitsune")
    stage.event("dev/git/push")
    pair = [a for a in stage.agents if a.action == "high_five"]
    assert len(pair) == 2 and sorted(a.facing for a in pair) == [-1, 1]
    assert min(pair, key=lambda a: a.x).facing == 1

    alone = Stage("ronin")
    alone.event("dev/git/commit")
    assert alone.actions == ["jump"]


def test_replayed_and_repeated_events_are_not_news() -> None:
    stage = Stage()
    before = stage.actions
    stage.event("dev/test/fail", replay=True)
    stage.event("dev/ci/fail", refresh=True)
    stage.event("dev/ci/fail", heartbeat=True)
    stage.event("dev/something/new")
    assert stage.actions == before


def test_a_waiting_agent_brings_one_character_to_the_front_until_answered() -> None:
    stage = Stage("ronin", "idol", "kitsune")
    depths = [a.depth for a in stage.agents]
    stage.event("dev/agent/waiting", session="s", repo="me/app")
    stage.agent_state(s="waiting")
    messenger = next(a for a in stage.agents if a.standing_action == "wave")
    assert messenger.chatter == "app needs you!"
    stage.run(120)
    assert messenger.action == "wave" and messenger.depth == pytest.approx(FRONT)
    assert [a for a in stage.agents if a.standing_action] == [messenger]

    stage.agent_state(s="running")
    stage.run(5)
    assert not any(a.standing_action for a in stage.agents)
    assert [a.depth for a in stage.agents] == pytest.approx(depths)


def test_a_waiting_event_that_arrives_too_late_is_ignored() -> None:
    stage = Stage()
    for sessions in ({"s": "running"}, {}):  # answered already, or the session has ended
        stage.agent_state(**sessions)
        stage.event("dev/agent/waiting", session="s", repo="me/app")  # Pulse sends no new state
        stage.run(5)
        assert not any(a.standing_action for a in stage.agents)
        assert not stage.bubbles


def test_every_waiting_agent_is_named() -> None:
    stage = Stage()
    stage.event("dev/agent/waiting", session="a", repo="me/app")
    stage.agent_state(a="waiting")
    assert stage.bubbles == ["app needs you!"]
    stage.run(3)
    stage.event("dev/agent/waiting", session="b", repo="me/api")
    stage.agent_state(a="waiting", b="waiting")
    assert stage.bubbles == ["api needs you!"]  # the new one at once
    heard = []
    for _ in range(60):
        stage.run(1)
        heard += [b for b in stage.bubbles if heard[-1:] != [b]]
    assert heard == ["api needs you!", "app needs you!", "api needs you!"]


def test_waiting_is_known_after_a_restart_and_forgotten_on_reset() -> None:
    stage = Stage()
    stage.event("state/dev/agents", replay=True, sessions={"s": "waiting"})
    assert any(a.standing_action == "wave" for a in stage.agents)
    assert stage.bubbles == ["Your agent needs you!"]
    assert stage.companion.status == "on"
    stage.send(Event(kind="reset"))
    assert not any(a.standing_action for a in stage.agents)
    assert stage.companion.status == "on, waiting for Pulse"


def test_everyone_sleeps_while_you_are_away_except_the_messenger() -> None:
    stage = Stage()
    stage.event("state/user/presence", status="idle")
    stage.run(30)
    assert stage.actions == ["sleep"] * 3
    stage.agent_state(s="waiting")
    stage.run(5)
    assert sorted(stage.actions) == ["sleep", "sleep", "wave"]
    stage.event("state/user/presence", status="active")
    stage.agent_state()
    stage.run(8)
    assert not any(a.standing_action for a in stage.agents)


def test_focus_is_quiet() -> None:
    stage = Stage()
    stage.event("state/user/focus", active=True)
    stage.event("dev/test/fail")
    stage.agent_state(s="waiting")
    for _ in range(60):
        stage.run(1)
        assert not stage.bubbles
        assert "slump" not in stage.actions
    assert sorted(stage.actions) == ["idle", "idle", "wave"]  # someone still waits, silently
    stage.event("state/user/focus", cleared=True)
    assert not any(a.muted for a in stage.agents)


def test_break_reminder() -> None:
    config = parse_config({"lines": {"break": ["Break?"]}})
    stage = Stage(config=config)
    ts = datetime.fromtimestamp(NOON - 60 * 60, timezone.utc).isoformat().replace("+00:00", "Z")
    stage.event("state/user/presence", replay=True, ts=ts, status="active")  # for an hour already
    stage.skip(29 * 60)
    assert "stretch" not in stage.actions
    stage.event("state/user/presence", status="idle")  # too short to be a break
    stage.skip(BREAK_LENGTH - IDLE_DELAY - 60)
    stage.event("state/user/presence", status="active")
    stage.run(1)
    assert stage.actions == ["stretch"] * 3
    assert stage.bubbles == ["Break?"]

    stage.run(20)
    assert "stretch" not in stage.actions
    stage.event("state/user/presence", status="idle")
    stage.skip(BREAK_LENGTH - IDLE_DELAY)  # Pulse noticed only after a while
    stage.event("state/user/presence", status="active")
    stage.run(10)
    stage.skip(BREAK_REPEAT + 60)
    assert "stretch" not in stage.actions  # the break counted


def test_repeated_presence_does_not_restart_the_break_timer() -> None:
    stage = Stage()
    stage.event("state/user/presence", status="active")
    stage.skip(80 * 60)
    stage.event("state/user/presence", status="active")
    stage.skip(11 * 60)
    assert stage.actions == ["stretch"] * 3


def test_a_break_reminder_waits_for_the_end_of_focus() -> None:
    stage = Stage()
    stage.event("state/user/presence", status="active")
    stage.event("state/user/focus", active=True)
    stage.skip(95 * 60)
    assert "stretch" not in stage.actions
    stage.event("state/user/focus", cleared=True)
    assert stage.actions == ["stretch"] * 3


def test_a_reconnect_does_not_repeat_the_break_reminder() -> None:
    stage = Stage()
    ts = datetime.fromtimestamp(NOON - 89 * 60, timezone.utc).isoformat()
    stage.event("state/user/presence", replay=True, ts=ts, status="active")
    stage.skip(2 * 60)
    assert stage.actions == ["stretch"] * 3
    stage.run(20)
    stage.send(Event(kind="reset"))
    stage.event("state/user/presence", replay=True, ts=ts, status="active")
    stage.run(1)
    assert "stretch" not in stage.actions
    stage.skip(BREAK_REPEAT)
    assert stage.actions == ["stretch"] * 3


def test_sleep_of_the_mac_is_a_break() -> None:
    stage = Stage()
    stage.event("state/user/presence", status="active")
    stage.skip(80 * 60)
    stage.now += 8 * 3600  # no frames meanwhile
    stage.run(1)
    assert "stretch" not in stage.actions


def test_late_night_makes_sleepy() -> None:
    late = datetime(2026, 12, 1, 23, 30).timestamp()
    night, day = Stage("slime", start=late), Stage("slime")
    for stage in (night, day):
        stage.agents[0].brain.needs.rest = 0.45
        stage.run(0.1)
    assert night.agents[0].brain.mood == "sleepy"
    assert day.agents[0].brain.mood != "sleepy"
    assert Stage(start=datetime(2026, 12, 1, 5, 59).timestamp()).companion._is_late(late)
    assert not Stage().companion._is_late(NOON)


def test_toggle_releases_the_cast() -> None:
    stage = Stage()
    feed = stage.companion._feed
    depths = [a.depth for a in stage.agents]
    stage.agent_state(s="waiting")
    stage.run(3)
    stage.companion.toggle(stage.agents)
    assert feed.closed and stage.companion.status == "off"
    assert not any(a.standing_action for a in stage.agents)
    assert [a.depth for a in stage.agents] == depths
    stage.companion.toggle(stage.agents)
    assert stage.companion.status == "on, waiting for Pulse"


def test_what_happened_in_the_picker_is_not_news() -> None:
    stage = Stage()
    before = stage.actions
    stage.event("state/user/presence", status="active")
    for minute in range(91):  # the picker calls update without a cast
        stage.companion._feed.events.append(Event(topic="dev/test/fail", data={"repo": "me/app"}))
        stage.now += 60
        stage.companion._last_update = stage.now - 0.05
        stage.companion.update([], [], 0.0)
    stage.agent_state(s="waiting")
    assert "slump" not in stage.actions
    assert stage.actions == ["stretch"] * 3  # the time in the picker was no break
    assert before != stage.actions


def test_what_happened_while_the_stage_was_stopped_is_not_news() -> None:
    stage = Stage()
    before = stage.actions
    stage.now += 60
    stage.event("dev/test/fail")
    assert stage.actions == before
    stage.event("dev/test/fail")
    assert stage.actions == ["slump"] * 3


def test_switches() -> None:
    stage = Stage(config=parse_config({"tests": False, "agents": False, "sleep_when_away": False}))
    before = stage.actions
    stage.event("dev/test/fail")
    stage.agent_state(s="waiting")
    stage.event("state/user/presence", status="away")
    assert stage.actions == before


def test_text_from_events_cannot_reach_the_terminal_as_escape_sequences() -> None:
    stage = Stage()
    stage.event("dev/agent/done", repo="me/\x1b]0;evil\x07\n" + "x" * 500)
    (bubble,) = stage.bubbles
    assert bubble.isprintable() and len(bubble) < 40
    stage.run(10)
    stage.event("dev/agent/done", repo=["not", "text"])
    assert stage.bubbles == ["Your agent: finished!"]


def test_config(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("ANIME_STAGE_CONFIG_DIR", str(tmp_path))
    assert load_config().enabled
    path = tmp_path / "companion.toml"
    path.write_text('enabled = false\nci = false\nbreak_minutes = 45\nlate_night = "22:30-05:00"\n[lines]\npass = ["Ship it!"]\n')
    config = load_config()
    assert not config.enabled and not config.react["ci"] and config.react["tests"]
    assert config.break_after == 45 * 60 and config.late_night == (22 * 60 + 30, 5 * 60)
    assert config.lines["pass"] == ("Ship it!",) and config.lines["fail"]
    assert parse_config({"late_night": ""}).late_night is None
    for bad in (
        'tests = "yes"', "break_minutes = -1", 'late_night = "late"', "late_night = 5", "unknown = 1",
        "[lines]\nnope = []", '[lines]\npass = "x"', "not toml",
    ):
        path.write_text(bad)
        with pytest.raises(ConfigError, match="companion.toml"):
            load_config()


def test_help_shows_the_connection() -> None:
    stage = Stage()
    rows = _help_overlays(100, 30, "stage", "sakura", HalfBlockRenderer(), 1.0, [a.spec for a in stage.agents], stage.companion)
    assert any("Work companion [on]" in row[2] for row in rows)


PULSE_REPO = Path(os.environ.get("PULSE_REPO", Path(__file__).resolve().parents[2] / "pulse"))


@pytest.mark.skipif(
    not (PULSE_REPO / "cmd" / "pulse").is_dir() or shutil.which("go") is None,
    reason="needs Go and a checkout of Pulse next to this one (or PULSE_REPO)",
)
def test_with_the_real_daemon(monkeypatch) -> None:
    directory = tempfile.mkdtemp(prefix="pulsed-", dir="/tmp")  # short enough for a socket path
    config = Path(directory, "config.toml")
    config.write_text("producers.presence.enabled = false\nproducers.sys.enabled = false\n")
    monkeypatch.setenv("PULSED_STATE_DIR", directory)
    monkeypatch.setenv("PULSED_CONFIG", str(config))
    monkeypatch.delenv("PULSED_SOCKET", raising=False)
    binary = Path(directory, "pulse")
    subprocess.run(["go", "build", "-o", str(binary), "./cmd/pulse"], cwd=PULSE_REPO, check=True)
    daemon = subprocess.Popen([str(binary), "daemon"], stderr=subprocess.DEVNULL)
    stage = Stage()
    stage.companion._forget()
    stage.companion._feed = Feed()

    def wait_for(condition) -> None:
        deadline = time.monotonic() + 15
        while not condition():
            assert time.monotonic() < deadline, "nothing happened"
            time.sleep(0.02)
            stage.run(0.05)

    try:
        wait_for(lambda: stage.companion.connected)
        client = Client(client="test/1")
        assert client.publish("dev/agent/waiting", {"session": "s", "repo": "me/app"})
        wait_for(lambda: "app needs you!" in stage.bubbles)
        assert client.publish("dev/agent/end", {"session": "s"})
        wait_for(lambda: not any(a.standing_action for a in stage.agents))
        assert client.publish("dev/test/fail", {"repo": "me/app"})
        wait_for(lambda: stage.actions == ["slump"] * 3)
        daemon.kill()
        wait_for(lambda: not stage.companion.connected)
    finally:
        daemon.kill()
        daemon.wait()
        stage.companion.__exit__()
        shutil.rmtree(directory)
