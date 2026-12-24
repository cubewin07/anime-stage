"""Buddy feel: calm companions in the spirit of Claude Code's /buddy.

* They stay where they are, breathe, look around, blink, and now and then do their quirk.
* One at a time says something in a speech bubble that dims before it goes.
* You can pet them. They remember you, and a friendship grows (memory.py).
* Rarity, stats and a 1% chance of being shiny are rolled from your username, so your
  buddies stay yours. At the first meeting they hatch from an egg.
* They react to your work. Pulse reports it (companion.py) and moves them; here they only
  get their own words for it. Without Pulse, your Claude Code transcript has to do
  (claude_watch.py). It is also how a buddy hears its name.

Time is counted in ticks of half a second.
"""

from __future__ import annotations

import getpass
import hashlib
import random
import re
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable, Deque, Dict, List, Optional, Sequence, Tuple

from anime_stage.buddy_lines import SOULS, pick_line
from anime_stage.characters import CALM_TICK, CharacterAgent, CharacterSpec
from anime_stage.claude_watch import ClaudeSessionWatcher, SessionEvent
from anime_stage.memory import LEVELS, BuddyMemory, BuddyRecord
from anime_stage.particles import ParticleSystem

RGB = Tuple[int, int, int]

TICK_S = CALM_TICK
BUBBLE_SHOW = 20  # a bubble stays for 10 s ...
FADE_WINDOW = 6  # ... and dims for the last 3
LIPS_TICKS = 5  # how long the lips move when a bubble appears
PET_TICKS = 5
HATCH_TICKS = 10
CARD_TICKS = 16  # how long a new buddy shows its card
TOAST_TICKS = 5
WATCH_TICKS = 2
LONG_SESSION = int(2 * 3600 / TICK_S)
CLOSE_LEVEL = 3  # "best friend": says more personal things

SHINY_CHANCE = 0.01
RARITIES: Dict[str, Tuple[int, int, RGB]] = {  # weight, lowest stat, colour
    "common": (60, 5, (153, 153, 153)),
    "uncommon": (25, 15, (78, 186, 101)),
    "rare": (10, 25, (177, 185, 249)),
    "epic": (4, 35, (175, 135, 255)),
    "legendary": (1, 50, (255, 193, 7)),
}
STAT_NAMES: Tuple[str, ...] = ("DEBUGGING", "PATIENCE", "CHAOS", "WISDOM", "SNARK")
_SALT = "friend-2026-401"


# ---------------------------------------------------------------- identity
@dataclass(frozen=True)
class BuddyProfile:
    """Who a buddy is: shown on its name tag, bubble and card."""

    char_id: str
    nickname: str
    species: str
    rarity: str
    stats: Tuple[Tuple[str, int], ...]
    personality: str
    shiny: bool = False

    @property
    def color(self) -> RGB:
        return RARITIES[self.rarity][2]

    @property
    def stars(self) -> str:
        return "★" * (list(RARITIES).index(self.rarity) + 1)


def _owner() -> str:
    try:
        return getpass.getuser()
    except Exception:  # no user name in this environment: everyone gets the same buddies
        return "anon"


def roll_profile(char_id: str, name: str = "", kind: str = "builtin", owner: Optional[str] = None) -> BuddyProfile:
    """Roll a profile that is always the same for this user and character."""
    seed = "|".join((_owner() if owner is None else owner, char_id, _SALT))
    rng = random.Random(int.from_bytes(hashlib.sha256(seed.encode()).digest()[:8], "big"))
    rarity = rng.choices(list(RARITIES), weights=[w for w, _, _ in RARITIES.values()])[0]
    floor = RARITIES[rarity][1]
    peak = rng.choice(STAT_NAMES)
    dump = rng.choice([s for s in STAT_NAMES if s != peak])
    stats = []
    for stat in STAT_NAMES:
        if stat == peak:
            value = min(100, floor + 50 + rng.randrange(30))
        elif stat == dump:
            value = max(1, floor - 10 + rng.randrange(15))
        else:
            value = floor + rng.randrange(40)
        stats.append((stat, value))
    soul = SOULS.get(char_id) if kind == "builtin" else None
    return BuddyProfile(
        char_id=char_id,
        nickname=soul.nickname if soul else name or char_id,
        species=char_id.upper() if kind == "builtin" else "CLIP",
        rarity=rarity,
        stats=tuple(stats),
        personality=soul.personality if soul else "Imported from your collection. Has opinions about it.",
        shiny=rng.random() < SHINY_CHANCE,
    )


def mentions(text: str, name: str) -> bool:
    """Whether a prompt contains a buddy's name as a word."""
    return bool(name) and re.search(rf"(?<!\w){re.escape(name)}(?!\w)", text, re.IGNORECASE) is not None


# ---------------------------------------------------------------- one buddy
@dataclass
class BuddyMind:
    """What one buddy is doing right now: talking, being petted, hatching."""

    profile: BuddyProfile
    record: BuddyRecord
    greeting: str = "greet"
    text: Optional[str] = None
    said_at: int = 0
    cheerful: bool = True
    pet_at: Optional[int] = None
    hatch_at: Optional[int] = None  # None once it is out
    card_until: int = 0
    recent: Deque[str] = field(default_factory=lambda: deque(maxlen=8))

    def say(self, text: str, tick: int, cheerful: bool = True) -> None:
        self.text, self.said_at, self.cheerful = text, tick, cheerful
        self.recent.append(text)

    def speaking(self, tick: int) -> bool:
        return self.text is not None and tick - self.said_at < BUBBLE_SHOW

    def fading(self, tick: int) -> bool:
        return self.speaking(tick) and tick - self.said_at >= BUBBLE_SHOW - FADE_WINDOW

    def heart_frame(self, tick: int) -> Optional[int]:
        """Frame of the hearts that rise after a pet."""
        if self.pet_at is None or not 0 <= tick - self.pet_at < PET_TICKS:
            return None
        return tick - self.pet_at

    @property
    def hatching(self) -> bool:
        return self.hatch_at is not None


# ---------------------------------------------------------------- all of them
# What happened in the Claude Code session -> (chance of a remark, face), strongest first.
_SESSION: Tuple[Tuple[str, float, Optional[str]], ...] = (
    ("error", 0.7, "sad"),
    ("commit", 0.9, "joy"),
    ("pr", 0.9, "joy"),
    ("test", 0.5, "focused"),
    ("done", 0.35, "happy"),
    ("edit", 0.12, None),
    ("bash", 0.06, None),
)


class BuddySession:
    """The buddies on screen. Decides who speaks, so that there is only one bubble at a time."""

    GREET_DELAY = 4
    REMARK_EVERY = (90, 240)  # 45 s to 2 min between unprompted remarks
    SESSION_GAP = 30

    def __init__(
        self,
        memory: BuddyMemory,
        watcher: Optional[ClaudeSessionWatcher] = None,
        hatch: bool = True,
        rng: Optional[random.Random] = None,
        hour: Callable[[], int] = lambda: datetime.now().hour,
        owner: Optional[str] = None,
    ) -> None:
        self.memory = memory
        self.minds: List[BuddyMind] = []
        self.focus = 0
        self.muted = False
        self.show_card = False
        self.toast: Optional[Tuple[str, int]] = None  # text, last tick
        self._ids: List[str] = []
        self._watcher = watcher
        self._hatch = hatch
        self._rng = rng or random.Random()
        self._hour = hour
        self._owner = owner
        self.tick = 0
        self._scene: Optional[str] = None
        self._quiet = False
        self._long_session = False
        self._greet_at: Optional[int] = None
        self._remark_at = 0
        self._session_at = 0
        self._watched_at = -1
        self._last_speaker = -1
        self._news: Optional[Tuple[BuddyMind, str]] = None  # what happened while they hatched

    def cast(self, specs: Sequence[CharacterSpec], tick: int) -> None:
        """Bring these characters on screen. New ones hatch, old friends greet you."""
        self.tick = tick
        self._ids = [spec.id for spec in specs]
        self.minds = []
        for spec in specs:
            known, away = self.memory.knows(spec.id), self.memory.days_away(spec.id)
            mind = BuddyMind(
                roll_profile(spec.id, spec.name, spec.kind, self._owner),
                self.memory.meet(spec.id),
                greeting="welcome_back" if known and away >= 1.0 else "greet",
            )
            if not known:
                hatches = self._hatch and spec.kind == "builtin"
                mind.hatch_at = tick if hatches else None
                self.memory.hatch(spec.id, done=not hatches)
            self.minds.append(mind)
        self.focus = 0
        self.show_card = False
        self._last_speaker = -1
        self._news = None
        self.greet(tick)

    def still_here(self) -> None:
        """Call now and then while the buddies are on screen: this is time spent together."""
        for char_id, mind in zip(self._ids, self.minds):
            self._grow(mind, lambda cid=char_id: self.memory.meet(cid))

    def greet(self, tick: int) -> None:
        self._greet_at = tick + self.GREET_DELAY
        self._remark_at = tick + self._rng.randint(*self.REMARK_EVERY)

    # ------------------------------------------------------------ every frame
    def update(
        self,
        agents: Sequence[CharacterAgent],
        particles: Sequence[ParticleSystem],
        t: float,
        scene_id: str,
        work: bool = True,
        pulse: bool = False,
    ) -> None:
        """Call after the companion. `work`: react to work at all; `pulse`: it reports the work."""
        tick = self.tick = int(t / TICK_S)
        self._scene = scene_id
        self._quiet = any(a.muted for a in agents)  # a focus session
        self._long_session = tick >= LONG_SESSION and not pulse  # Pulse knows about breaks
        self._hatch_out(agents, particles, t)

        hatching = any(m.hatching for m in self.minds)
        for agent, mind in zip(agents, self.minds):
            if agent.chatter and self._may_speak():
                if hatching:
                    self._news = (mind, agent.chatter)
                else:
                    self._say(mind, agent.chatter, cheerful=False)
            agent.chatter = None
        if self._news is not None and not hatching:
            if self._may_speak():
                self._say(*self._news, cheerful=False)
            self._news = None
        if self._quiet:
            for mind in self.minds:
                mind.text = None
        if self._watcher is not None and work and tick % WATCH_TICKS == 0 and tick != self._watched_at:
            self._watched_at = tick
            self._observe(self._watcher.poll(), agents, pulse)
        self._chat(agents)

        for agent, mind in zip(agents, self.minds):
            petted = mind.heart_frame(tick) is not None
            talks = mind.speaking(tick) and mind.cheerful
            agent.talking = mind.speaking(tick) and tick - mind.said_at < LIPS_TICKS
            if (petted or talks) and agent.face_timer <= 0.0 and agent.action != "sleep":
                agent.face_override, agent.face_timer = "joy" if petted else "happy", TICK_S

    def _hatch_out(self, agents: Sequence[CharacterAgent], particles: Sequence[ParticleSystem], t: float) -> None:
        for agent, ps, mind in zip(agents, particles, self.minds):
            agent.egg = None
            if mind.hatch_at is None:
                continue
            progress = (t - mind.hatch_at * TICK_S) / (HATCH_TICKS * TICK_S)
            if progress < 1.0:
                agent.egg = max(0.0, progress)
                continue
            mind.hatch_at = None
            self.memory.hatch(mind.profile.char_id, done=True)
            agent.set_action("jump", duration=1.2, rng=self._rng, particles=ps)
            agent.face_override, agent.face_timer = "surprised", 1.5
            ps.emit_social_burst(agent.x, agent.ground_y_norm - 0.1, "sparkle")
            if not any(m.card_until > self.tick for m in self.minds):
                mind.card_until = self.tick + CARD_TICKS
                self._greet_at = None
                self._speak(mind, "hatch")

    def _chat(self, agents: Sequence[CharacterAgent]) -> None:
        """Greetings and unprompted remarks."""
        tick = self.tick
        if not self._may_speak() or any(m.hatching or m.speaking(tick) for m in self.minds):
            return
        awake = [i for i, a in enumerate(agents) if a.action != "sleep"]
        if not awake:
            return
        if self._greet_at is not None:
            if tick >= self._greet_at:
                self._greet_at = None
                back = [i for i in awake if self.minds[i].greeting == "welcome_back"]
                mind = self.minds[(back or ([self.focus] if self.focus in awake else awake))[0]]
                self._speak(mind, mind.greeting)
        elif tick >= self._remark_at:
            others = [i for i in awake if i != self._last_speaker]
            self._speak(self.minds[self._rng.choice(others or awake)], "idle")
            self._remark_at = tick + self._rng.randint(*self.REMARK_EVERY)

    def _observe(self, events: Sequence[SessionEvent], agents: Sequence[CharacterAgent], pulse: bool) -> None:
        """React to the Claude Code session."""
        kinds = set() if pulse else {e.kind for e in events}
        if "commit" in kinds:
            self.reacted("commit")  # counts, whether or not anybody comments on it
        if not self._may_speak() or any(m.hatching for m in self.minds):
            return
        for event in events:
            for agent, mind in zip(agents, self.minds):
                if event.kind == "prompt" and mentions(event.text, mind.profile.nickname):
                    self._wake(agent)
                    self._session_at = self.tick + self.SESSION_GAP
                    self._speak(mind, "called")
                    return
        if self.tick < self._session_at or any(m.speaking(self.tick) for m in self.minds):
            return
        awake = [i for i, a in enumerate(agents) if a.action != "sleep"]
        if not awake:
            return
        for kind, chance, face in _SESSION:
            if kind in kinds:
                self._session_at = self.tick + self.SESSION_GAP
                if self._rng.random() < chance:
                    i = self.focus if self.focus in awake and self._rng.random() < 0.5 else self._rng.choice(awake)
                    self._speak(self.minds[i], kind, cheerful=kind != "error")
                    if face:
                        agents[i].face_override, agents[i].face_timer = face, 4.0
                return

    # ------------------------------------------------------------ speech
    def _may_speak(self) -> bool:
        return bool(self.minds) and not self.muted and not self._quiet

    def _line(self, mind: BuddyMind, kind: str) -> str:
        return pick_line(
            mind.profile.char_id, kind, self._rng, recent=mind.recent, scene_id=self._scene, hour=self._hour(),
            long_session=self._long_session, close=mind.record.level >= CLOSE_LEVEL,
        )

    def _speak(self, mind: BuddyMind, kind: str, cheerful: bool = True) -> None:
        if self._may_speak():
            self._say(mind, self._line(mind, kind), cheerful)

    def _say(self, mind: BuddyMind, text: str, cheerful: bool) -> None:
        for other in self.minds:
            other.text = None
        mind.say(text, self.tick, cheerful)
        self._last_speaker = self.minds.index(mind)
        self._remark_at = max(self._remark_at, self.tick + BUBBLE_SHOW + self.REMARK_EVERY[0] // 2)

    # ------------------------------------------------------------ for the companion
    def voice(self, agent: CharacterAgent, line: str) -> Optional[str]:
        """The buddy's own words for something the companion wants it to say."""
        if line in ("agent_done", "agent_waiting"):
            return None  # these name the repository
        mind = next((m for m in self.minds if m.profile.char_id == agent.spec.id), None)
        return self._line(mind, line) if mind is not None else None

    def reacted(self, reaction: str) -> None:
        """A success brings everyone closer."""
        if reaction in ("pass", "commit", "push"):
            for char_id, mind in zip(self._ids, self.minds):
                self._grow(mind, lambda cid=char_id: self.memory.win(cid))

    def _grow(self, mind: BuddyMind, how: Callable[[], BuddyRecord]) -> bool:
        before = mind.record.level
        mind.record = how()
        if mind.record.level <= before:
            return False
        self.notify(f"♥ {mind.profile.nickname}: {LEVELS[mind.record.level][1]}")
        return True

    # ------------------------------------------------------------ keys
    def notify(self, text: str) -> None:
        self.toast = (text, self.tick + TOAST_TICKS)

    def handle_key(self, key: str, agents: Sequence[CharacterAgent]) -> bool:
        """Returns False if the key means nothing to buddies."""
        if key in ("SPACE", "h"):
            self.pet(agents)
        elif key == "t":
            if self.muted:
                self.notify("speech is muted · m to unmute")
            elif not self.minds[self.focus].hatching:
                self._greet_at = None
                self._wake(agents[self.focus])
                self._speak(self.minds[self.focus], "poke")
        elif key in ("TAB", "RIGHT", "LEFT"):
            self.focus = (self.focus + (-1 if key == "LEFT" else 1)) % len(self.minds)
        elif key == "i":
            self.show_card = not self.show_card
        elif key == "m":
            self.muted = not self.muted
            for mind in self.minds:
                mind.text = None
            self.notify("speech muted" if self.muted else "speech on")
        else:
            return False
        return True

    def _wake(self, agent: CharacterAgent) -> None:
        if agent.action == "sleep" and agent.standing_action is None:  # not while you are away
            agent.set_action("idle", duration=5.0, rng=self._rng)

    def pet(self, agents: Sequence[CharacterAgent]) -> None:
        mind, agent = self.minds[self.focus], agents[self.focus]
        if mind.hatching:
            return
        mind.pet_at = self.tick
        agent.squash(1.14, 0.85)
        self._wake(agent)
        closer = self._grow(mind, lambda: self.memory.pet(self._ids[self.focus]))
        if closer or self._rng.random() < 0.5:
            self._greet_at = None
            self._speak(mind, "level_up" if closer else "pet")

    def scene_changed(self, scene_id: str, agents: Sequence[CharacterAgent]) -> None:
        self._scene = scene_id
        if agents[self.focus].action == "sleep":
            return
        if self._rng.random() < 0.6 and not any(m.hatching for m in self.minds):
            self._speak(self.minds[self.focus], "scene")
