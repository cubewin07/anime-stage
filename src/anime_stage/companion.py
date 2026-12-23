"""Work companion: characters react to what happens on this Mac, reported by Pulse.

Pulse (https://github.com/cubewin07/pulse) is a local event bus. Its hooks report test
runs, builds, git activity and coding agents. Two kinds of input get different treatment:

* **Events** ("tests failed") play a short reaction and leave a mood that fades.
* **State** ("an agent is waiting") lasts until it changes, and is right again after a
  restart. One character waits at the front, or everyone sleeps while you are away.

Without Pulse, nothing happens and nothing is shown: the stage simply runs on its own.
"""

from __future__ import annotations

import queue
import random
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from anime_stage import __version__
from anime_stage.characters import CharacterAgent, get_config_dir
from anime_stage.particles import ParticleSystem
from anime_stage.pulse_client import Client, Event, PulseError, Subscription

TOPICS = ("dev/#", "state/dev/agents", "state/user/presence", "state/user/focus")

BREAK_LENGTH = 5 * 60.0  # being away this long counts as a break
IDLE_DELAY = 2 * 60.0  # Pulse reports "idle" this long after the last input (its default)
BREAK_REPEAT = 30 * 60.0
STOPPED = 5.0  # no frame for this long (Ctrl-Z, sleep): what happened meanwhile is not news
CALL_INTERVAL = 25.0  # seconds between the bubbles of a character that waits for you
FRONT = 0.95  # stage depth closest to the viewer

# Bubble texts. {repo} is the repository's name.
LINES: Dict[str, Tuple[str, ...]] = {
    "pass": ("Let's go!", "All green!", "Yes!"),
    "fail": ("Oh no...", "Hmm. Red.", "We can fix this."),
    "fail_again": ("...again?", "Still red...", "One more try!"),
    "command": ("It's finished!", "Done!"),
    "command_failed": ("That didn't work...", "It stopped."),
    "commit": ("Nice commit!", "Saved!"),
    "push": ("Shipped!", "Off it goes!"),
    "agent_done": ("{repo}: finished!",),
    "agent_waiting": ("{repo} needs you!",),
    "break": ("Break time?", "Let's stretch!"),
}

# Event topic -> (config switch, reaction).
_REACTIONS: Dict[str, Tuple[str, str]] = {
    "dev/test/pass": ("tests", "pass"),
    "dev/test/fail": ("tests", "fail"),
    "dev/build/pass": ("builds", "pass"),
    "dev/build/fail": ("builds", "fail"),
    "dev/ci/pass": ("ci", "pass"),
    "dev/ci/fail": ("ci", "fail"),
    "dev/cmd/end": ("commands", "command"),
    "dev/git/commit": ("git", "commit"),
    "dev/git/merge": ("git", "commit"),
    "dev/git/push": ("git", "push"),
    "dev/agent/done": ("agents", "agent_done"),
}
SWITCHES = ("tests", "builds", "ci", "commands", "git", "agents", "sleep_when_away")

# A reaction is not interrupted by one of lower priority: a long test run also ends a
# command, and the result of the test is the news.
_PRIORITY = {"pass": 3, "fail": 3, "break": 2, "commit": 2, "push": 2, "agent_done": 1, "command": 1}


class ConfigError(Exception):
    """companion.toml cannot be used."""


@dataclass
class Config:
    enabled: bool = True
    react: Dict[str, bool] = field(default_factory=lambda: {name: True for name in SWITCHES})
    break_after: float = 90 * 60.0  # seconds; 0 turns the reminder off
    late_night: Optional[Tuple[int, int]] = (23 * 60, 6 * 60)  # minutes of the day
    lines: Dict[str, Tuple[str, ...]] = field(default_factory=lambda: dict(LINES))


def _minutes(text: str) -> int:
    t = datetime.strptime(text.strip(), "%H:%M")
    return t.hour * 60 + t.minute


def parse_config(raw: Dict[str, Any]) -> Config:
    """Check the values of companion.toml. Raises ConfigError with the key at fault."""
    config = Config()
    for key, value in raw.items():
        if key == "enabled" or key in SWITCHES:
            if not isinstance(value, bool):
                raise ConfigError(f"{key} must be true or false")
            if key == "enabled":
                config.enabled = value
            else:
                config.react[key] = value
        elif key == "break_minutes":
            if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
                raise ConfigError("break_minutes must be a number, 0 for no reminder")
            config.break_after = value * 60.0
        elif key == "late_night":
            try:
                if value:
                    start, end = value.split("-")
                    config.late_night = (_minutes(start), _minutes(end))
                else:
                    config.late_night = None
            except (AttributeError, ValueError):
                raise ConfigError('late_night must look like "23:00-06:00", or "" for never') from None
        elif key == "lines":
            if not isinstance(value, dict):
                raise ConfigError("lines must be a table")
            for name, texts in value.items():
                if name not in LINES:
                    raise ConfigError(f"lines.{name} does not exist; use one of {', '.join(LINES)}")
                if not isinstance(texts, list) or not all(isinstance(t, str) for t in texts):
                    raise ConfigError(f"lines.{name} must be a list of texts")
                config.lines[name] = tuple(_printable(t, 40) for t in texts)
        else:
            raise ConfigError(f"unknown setting {key}")
    return config


def load_config() -> Config:
    """Read companion.toml from the config directory. Every setting is optional."""
    path = get_config_dir() / "companion.toml"
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return Config()
    except (OSError, UnicodeDecodeError) as e:
        raise ConfigError(f"{path}: {e}") from e
    try:
        import tomllib
    except ModuleNotFoundError:  # Python < 3.11
        import tomli as tomllib  # type: ignore[no-redef]
    try:
        return parse_config(tomllib.loads(text))
    except (tomllib.TOMLDecodeError, ConfigError) as e:
        raise ConfigError(f"{path}: {e}") from e


def _printable(text: str, limit: int) -> str:
    """Text for a bubble. Anything on this Mac can publish events, so escape sequences
    must not reach the terminal."""
    text = "".join(ch if ch.isprintable() else " " for ch in text).strip()
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _repo_name(event: Event) -> str:
    repo = event.data.get("repo")
    if event.sens != "normal" or not isinstance(repo, str):
        return ""
    return _printable(repo.rsplit("/", 1)[-1], 24)


def _is_repeat(event: Event) -> bool:
    """Whether the event restates what was already known, such as a CI status that is still
    the same. Versions of Pulse mark this as "refresh" or as "heartbeat"."""
    return bool(event.data.get("refresh") or event.data.get("heartbeat"))


class Feed:
    """Receives events in a thread, so that drawing never waits for Pulse."""

    def __init__(self, client: Optional[Client] = None) -> None:
        self._subscription: Subscription = (client or Client(client=f"anime-stage/{__version__}")).subscribe(*TOPICS)
        # If the stage is stopped (Ctrl-Z), the backlog waits in Pulse, which bounds it.
        self._queue: "queue.Queue[Event]" = queue.Queue(maxsize=256)
        self._closed = False
        threading.Thread(target=self._run, name="pulse", daemon=True).start()

    def _run(self) -> None:
        try:
            for event in self._subscription:
                while not self._closed:
                    try:
                        self._queue.put(event, timeout=0.5)
                        break
                    except queue.Full:
                        pass
        except PulseError:
            pass  # a daemon that refuses us is the same as none

    def poll(self) -> List[Event]:
        events = []
        while len(events) < 256:
            try:
                events.append(self._queue.get_nowait())
            except queue.Empty:
                break
        return events

    def close(self) -> None:
        self._closed = True
        self._subscription.close()


class Companion:
    """Turns events into what the characters do. Call update once per frame."""

    def __init__(
        self,
        config: Optional[Config] = None,
        enabled: bool = True,
        rng: Optional[random.Random] = None,
        clock: Callable[[], float] = time.time,
        feed: Callable[[], Any] = Feed,
    ) -> None:
        self.config = config or Config()
        self.enabled = enabled
        self._rng = rng or random.Random()
        self._clock = clock
        self._make_feed = feed
        # Set by the buddy feel: other words for a line of LINES, and what to do about a reaction.
        self.voice: Optional[Callable[[CharacterAgent, str], Optional[str]]] = None
        self.on_reaction: Optional[Callable[[str], None]] = None
        self._feed: Any = None
        self._forget()
        self._priority = 0
        self._busy = 0.0  # seconds left of the current reaction
        self._last_run: Dict[str, bool] = {}  # repository and kind -> passed
        self._last_update = clock()
        self._reminded_at: Optional[float] = None  # kept when Pulse restarts

    def _forget(self) -> None:
        """Pulse is gone, or events were lost: nothing is known any more."""
        self.connected = False
        self._agents: Dict[str, Any] = {}
        self._waiting_repos: Dict[str, str] = {}
        self._call_in = 0.0
        self._call_for = ""  # the session to name next, if it still waits
        self._away = False
        self._focus = False
        self._active_since: Optional[float] = None
        self._idle_since: Optional[float] = None
        self._remind_at: Optional[float] = None

    # ------------------------------------------------------------ life cycle
    def __enter__(self) -> "Companion":
        if self.enabled:
            self._feed = self._make_feed()
        return self

    def __exit__(self, *_: object) -> None:
        if self._feed is not None:
            self._feed.close()
            self._feed = None

    def toggle(self, agents: Sequence[CharacterAgent]) -> None:
        self.enabled = not self.enabled
        self.__exit__()
        self._forget()
        self.__enter__()
        if not self.enabled:
            for agent in agents:
                self._release(agent)

    @property
    def status(self) -> str:
        if not self.enabled:
            return "off"
        return "on" if self.connected else "on, waiting for Pulse"

    # ------------------------------------------------------------ input
    def _handle(self, event: Event, now: float) -> Optional[str]:
        """Update what is known. Returns the reaction to play, if any."""
        if event.kind == "reset":
            self._forget()
            return None
        self.connected = True
        if event.kind != "event":
            return None
        if event.topic == "state/dev/agents":
            before = self._waiting()
            self._agents = {} if event.cleared else event.data
            waiting = self._waiting()
            for session in waiting:
                if session not in before:
                    self._call_for, self._call_in = session, 0.0
            self._waiting_repos = {s: r for s, r in self._waiting_repos.items() if s in waiting}
        elif event.topic == "state/user/focus":
            self._focus = not event.cleared and event.data.get("active") is True
        elif event.topic == "state/user/presence":
            self._presence(event, now)
        elif event.topic == "dev/agent/waiting" and not event.replay:
            session = event.data.get("session")
            if isinstance(session, str):
                # Only the event has the name. Whether the agent waits is up to the state, which
                # follows right after: Pulse ignores events that arrive too late, and so must we.
                self._waiting_repos[session] = _repo_name(event)
        elif event.topic in _REACTIONS and not event.replay and not _is_repeat(event):
            switch, reaction = _REACTIONS[event.topic]
            return reaction if self.config.react[switch] else None
        return None

    def _waiting(self) -> List[str]:
        sessions = self._agents.get("sessions")
        if not isinstance(sessions, dict):
            return []
        return [s for s, status in sessions.items() if status == "waiting"]

    def _presence(self, event: Event, now: float) -> None:
        active = event.data.get("status") == "active"
        self._away = not active and not event.cleared
        if not active:
            if self._idle_since is None:
                self._idle_since = now - IDLE_DELAY
            return
        rested = self._idle_since is not None and now - self._idle_since >= BREAK_LENGTH
        self._idle_since = None
        if self._active_since is None or rested:
            self._active_since = now
            if event.replay:  # you were active before this program started
                try:
                    since = datetime.fromisoformat(event.ts.replace("Z", "+00:00")).timestamp()
                    self._active_since = min(now, since)
                except ValueError:
                    pass
            self._remind_at = self._active_since + self.config.break_after
            if event.replay and self._reminded_at is not None:  # maybe the same stretch of work
                self._remind_at = max(self._remind_at, self._reminded_at + BREAK_REPEAT)

    # ------------------------------------------------------------ output
    def update(
        self, agents: Sequence[CharacterAgent], particles: Sequence[ParticleSystem], dt: float
    ) -> None:
        """Take in new events and direct the agents on screen (particles: one per agent).

        Without agents, for example in the picker, it only keeps track of what happens.
        """
        if self._feed is None:
            return
        now = self._clock()
        stopped = now - self._last_update >= STOPPED
        if now - self._last_update >= BREAK_LENGTH and self._active_since is not None:
            self._active_since = now  # the Mac slept, or the stage was stopped
            self._remind_at = now + self.config.break_after
        self._last_update = now

        self._busy = max(0.0, self._busy - dt)
        self._call_in = max(0.0, self._call_in - dt)
        cast = list(zip(agents, particles))
        for event in self._feed.poll():
            reaction = self._handle(event, now)
            if reaction and cast and not stopped:
                self._react(reaction, event, cast)
        if not cast:
            return
        if self.config.break_after and self._remind_at is not None and now >= self._remind_at and not self._away:
            if self._react("break", None, cast):  # otherwise as soon as nothing is in its way
                self._reminded_at = now
                self._remind_at = now + BREAK_REPEAT
        self._direct(cast, dt, now)

    def _direct(self, cast: Sequence[Tuple[CharacterAgent, ParticleSystem]], dt: float, now: float) -> None:
        """Apply the lasting states."""
        agents = [agent for agent, _ in cast]
        waiting = self._waiting() if self.config.react["agents"] else []
        messenger = self._sociable(agents) if waiting else None
        asleep = self._away and self.config.react["sleep_when_away"]
        late = self._is_late(now)
        for agent, ps in cast:
            if agent is messenger:
                standing: Optional[str] = "wave"
            elif asleep:
                standing = "sleep"
            elif self._focus:
                standing = "idle"
            else:
                standing = None
            changed = standing != agent.standing_action
            agent.standing_action = standing
            agent.muted = self._focus
            if self._focus:
                agent.chatter = None
            if standing is not None:
                agent.emote_cooldown = max(agent.emote_cooldown, 1.0)  # no meetings meanwhile
                agent.brain.target_x = None
            if changed and self._busy <= 0.0 and agent.y_offset <= 0.02:
                agent.set_action(standing or "idle", duration=3.0 if standing else 1.0, rng=self._rng, particles=ps)
            elif changed:
                agent.state_timer = min(agent.state_timer, max(self._busy, 0.5))
            if late:
                agent.brain.nudge("sleepy", 0.35)
            self._move_depth(agent, agent is messenger, dt)

        if messenger is not None and self._call_in <= 0.0 and self._busy <= 0.0:
            self._call_in = CALL_INTERVAL
            session = self._call_for if self._call_for in waiting else waiting[0]
            self._call_for = waiting[(waiting.index(session) + 1) % len(waiting)]  # take turns
            self._say(messenger, "agent_waiting", self._waiting_repos.get(session) or "Your agent", 6.0)

    def _move_depth(self, agent: CharacterAgent, to_front: bool, dt: float) -> None:
        """Walk to the front of the stage, and later back."""
        if to_front and agent.home_depth is None:
            agent.home_depth = agent.depth
        if agent.home_depth is None:
            return
        goal = FRONT if to_front else agent.home_depth
        step = 0.5 * dt
        agent.depth += max(-step, min(step, goal - agent.depth))
        if not to_front and abs(agent.depth - goal) < 1e-6:
            agent.home_depth = None

    def _release(self, agent: CharacterAgent) -> None:
        agent.standing_action = None
        agent.muted = False
        if agent.home_depth is not None:
            agent.depth, agent.home_depth = agent.home_depth, None

    def _react(
        self, reaction: str, event: Optional[Event], cast: Sequence[Tuple[CharacterAgent, ParticleSystem]]
    ) -> bool:
        """Play a reaction. Returns False if something more important prevents it."""
        priority = _PRIORITY[reaction]
        if self._focus or (self._busy > 0.0 and priority < self._priority):
            return False
        repo = _repo_name(event) if event is not None else ""
        agents = [agent for agent, _ in cast]
        speaker = self._sociable(agents)
        line, duration = reaction, 2.4

        if reaction == "pass":
            self._play(cast, "jump", 1.6, "joy", "excited", "sparkle")
        elif reaction == "fail":
            duration = 4.0
            self._play(cast, "slump", duration, "sad", "grumpy")
        elif reaction == "break":
            duration = 6.0
            self._play(cast, "stretch", duration)
        elif reaction in ("commit", "push"):
            pair = self._neighbours(cast)
            self._play(pair, "high_five" if len(pair) == 2 else "jump", 1.8, "joy", None, "sparkle")
            speaker = pair[0][0]
        else:  # one character tells you
            one = [(a, p) for a, p in cast if a is speaker]
            failed = event is not None and event.data.get("exit", 0) != 0
            if reaction == "command" and failed:
                line = "command_failed"
                self._play(one, "slump", duration, "sad")
            else:
                self._play(one, "wave", duration, "joy")

        if event is not None and reaction in ("pass", "fail"):
            key = f"{event.data.get('repo')} {event.topic.rsplit('/', 1)[0]}"
            if reaction == "fail" and self._last_run.get(key) is False:
                line = "fail_again"
            if len(self._last_run) > 200:
                self._last_run.clear()
            self._last_run[key] = reaction == "pass"

        if self.on_reaction is not None:
            self.on_reaction(reaction)
        self._priority, self._busy = priority, duration
        self._say(speaker, line, repo or "Your agent", max(3.0, duration))
        return True

    def _play(
        self,
        cast: Sequence[Tuple[CharacterAgent, ParticleSystem]],
        action: str,
        duration: float,
        face: Optional[str] = None,
        mood: Optional[str] = None,
        burst: Optional[str] = None,
    ) -> None:
        for agent, ps in cast:
            agent.brain.target_x = None
            agent.set_action(action, duration=duration, rng=self._rng, particles=ps)
            agent.emote_cooldown = max(agent.emote_cooldown, duration)
            if face:
                agent.face_override, agent.face_timer = face, duration
            if mood:
                agent.brain.nudge(mood)
            if burst:
                ps.emit_social_burst(agent.x, agent.ground_y_norm, burst)

    def _say(self, agent: CharacterAgent, line: str, repo: str, duration: float) -> None:
        lines = self.config.lines[line]
        if self.voice is not None and lines == LINES[line]:  # your own lines come first
            text = self.voice(agent, line)
            lines = (text,) if text else lines
        if lines and not self._focus:
            agent.say(self._rng.choice(lines).replace("{repo}", repo), duration)

    @staticmethod
    def _sociable(agents: Sequence[CharacterAgent]) -> CharacterAgent:
        return max(agents, key=lambda a: a.brain.traits.sociability)

    @staticmethod
    def _neighbours(
        cast: Sequence[Tuple[CharacterAgent, ParticleSystem]],
    ) -> List[Tuple[CharacterAgent, ParticleSystem]]:
        """The two characters closest to each other, turned towards each other."""
        by_x = sorted(cast, key=lambda c: c[0].x)
        if len(by_x) < 2:
            return by_x
        left, right = min(zip(by_x, by_x[1:]), key=lambda pair: pair[1][0].x - pair[0][0].x)
        left[0].facing, right[0].facing = 1, -1
        return [left, right]

    def _is_late(self, now: float) -> bool:
        if self.config.late_night is None:
            return False
        start, end = self.config.late_night
        t = datetime.fromtimestamp(now)
        minute = t.hour * 60 + t.minute
        return start <= minute < end if start <= end else minute >= start or minute < end
