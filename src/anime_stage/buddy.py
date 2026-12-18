"""Claude Code /buddy-style companion feel: calm poses, speech bubbles, pets and cards.

Everything here is tuned to match the little companion that sits beside the Claude
Code prompt:

* The sprite only changes pose on a slow 500 ms tick. It holds a resting frame most
  of the time, fidgets now and then, and blinks once per 7.5 s loop.
* It talks in a rounded speech bubble (wrapped at 30 columns, 34 wide) that stays
  up for ~10 s and dims for its last ~3 s so you know it's about to go.
* While it is talking or being petted it gets excited and cycles its poses.
* Petting makes hearts float up and out over ~2.5 s.
* It has a name tag (italic, dim; inverted when focused), a rarity with stars and
  colour, five stats and a 1% chance of being shiny, all rolled deterministically so
  your companion is yours.
* The first time you meet, it hatches from an egg and shows you its card.
* It notices your Claude Code session (see claude_watch.py) and answers when you say
  its name in a prompt.
"""

from __future__ import annotations

import datetime as _dt
import getpass
import hashlib
import math
import random
import re
import textwrap
from collections import deque
from dataclasses import dataclass, field
from typing import Callable, Deque, Dict, List, Optional, Sequence, Tuple

import numpy as np

from anime_stage.pixel_sprites import BUDDY_FRAME_COUNT

RGB = Tuple[int, int, int]
Overlay = tuple  # (row, col, text, fg, bg[, sgr_attrs]); see terminal.Overlay

# ------------------------------------------------------------------------------
# Timing (identical to the companion's)
# ------------------------------------------------------------------------------

TICK_S = 0.5  # one pose step every 500 ms
BUBBLE_SHOW = 20  # ticks a speech bubble stays up (~10 s)
FADE_WINDOW = 6  # for the last ~3 s the bubble dims
PET_BURST_TICKS = 5  # hearts float for ~2.5 s after a pet
HATCH_TICKS = 10  # the egg wobbles, cracks and bursts over ~5 s
HATCH_CARD_TICKS = 16  # then the new companion's card stays up ~8 s
# Egg stage per hatch tick: wobble, wobble harder, crack, burst.
HATCH_SEQUENCE: Tuple[int, ...] = (0, 1, 0, 2, 1, 2, 3, 3, 4, 4)
SHINY_CHANCE = 0.01

# Mostly rest (0), an occasional fidget (1, 2) and one blink (-1, drawn on the rest
# frame) per 15-tick (7.5 s) loop.
IDLE_SEQUENCE: Tuple[int, ...] = (0, 0, 0, 0, 1, 0, 0, 0, -1, 0, 0, 2, 0, 0, 0)

HEART = "♥"
# Hearts float up and out over five ticks, then fade to dots.
PET_HEARTS: Tuple[str, ...] = (
    f"   {HEART}    {HEART}   ",
    f"  {HEART}  {HEART}   {HEART}  ",
    f" {HEART}   {HEART}  {HEART}   ",
    f"{HEART}  {HEART}      {HEART} ",
    "·    ·   ·  ",
)

BUBBLE_WRAP = 30
BUBBLE_WIDTH = 34
BUBBLE_MIN_WIDTH = 16
NARROW_QUIP_CAP = 24

# ------------------------------------------------------------------------------
# Colours (Claude Code dark theme)
# ------------------------------------------------------------------------------

INACTIVE: RGB = (153, 153, 153)
HEART_COLOR: RGB = (175, 135, 255)  # theme "autoAccept"
SHINY_COLOR: RGB = (255, 230, 120)
TEXT_COLOR: RGB = (236, 236, 240)
PANEL_BG: RGB = (24, 23, 30)

RARITIES: Tuple[str, ...] = ("common", "uncommon", "rare", "epic", "legendary")
RARITY_WEIGHTS: Dict[str, int] = {
    "common": 60,
    "uncommon": 25,
    "rare": 10,
    "epic": 4,
    "legendary": 1,
}
RARITY_COLORS: Dict[str, RGB] = {
    "common": INACTIVE,  # inactive
    "uncommon": (78, 186, 101),  # success
    "rare": (177, 185, 249),  # permission
    "epic": (175, 135, 255),  # autoAccept
    "legendary": (255, 193, 7),  # warning
}
RARITY_STARS: Dict[str, str] = {
    "common": "★",
    "uncommon": "★★",
    "rare": "★★★",
    "epic": "★★★★",
    "legendary": "★★★★★",
}
RARITY_FLOOR: Dict[str, int] = {
    "common": 5,
    "uncommon": 15,
    "rare": 25,
    "epic": 35,
    "legendary": 50,
}
STAT_NAMES: Tuple[str, ...] = ("DEBUGGING", "PATIENCE", "CHAOS", "WISDOM", "SNARK")
_SALT = "friend-2026-401"


# ------------------------------------------------------------------------------
# Poses
# ------------------------------------------------------------------------------


def idle_pose(tick: int, excited: bool = False, frame_count: int = BUDDY_FRAME_COUNT) -> Tuple[int, bool]:
    """Return (frame, blink) for a tick. Excited companions cycle every pose."""
    if excited:
        return tick % frame_count, False
    step = IDLE_SEQUENCE[tick % len(IDLE_SEQUENCE)]
    if step == -1:
        return 0, True
    return step % frame_count, False


# ------------------------------------------------------------------------------
# Identity: name, personality, rarity, stats
# ------------------------------------------------------------------------------


@dataclass(frozen=True)
class Soul:
    nickname: str
    personality: str


SOULS: Dict[str, Soul] = {
    "kitsune": Soul("Sakura", "A shrine fox who looks serene and is absolutely plotting something."),
    "neko": Soul("Neko", "A night-owl DJ cat who debugs to lo-fi and judges your playlist."),
    "ronin": Soul("Raiden", "A storm swordsman of few words. Most of them are 'hm.'"),
    "witch": Soul("Stella", "A starry-eyed witch who treats every bug like a new constellation."),
    "mecha": Soul("Bolt", "An earnest little guardian robot. Takes pane security very seriously."),
    "slime": Soul("Mochi", "A crowned slime. Squishy, loyal, mostly water."),
}


@dataclass(frozen=True)
class BuddyProfile:
    """Who a companion is: shown on its name tag, bubble border and stats card."""

    char_id: str
    nickname: str
    species: str
    rarity: str
    stats: Tuple[Tuple[str, int], ...]
    personality: str
    shiny: bool = False

    @property
    def color(self) -> RGB:
        return RARITY_COLORS[self.rarity]

    @property
    def stars(self) -> str:
        return RARITY_STARS[self.rarity]


def _seeded_rng(*parts: str) -> random.Random:
    digest = hashlib.sha256("|".join(parts).encode("utf-8")).digest()
    return random.Random(int.from_bytes(digest[:8], "big"))


def _owner() -> str:
    try:
        return getpass.getuser()
    except Exception:  # noqa: BLE001 - any failure just means "no stable owner"
        return "anon"


def roll_stats(rng: random.Random, rarity: str) -> Tuple[Tuple[str, int], ...]:
    """One peak stat, one dump stat, the rest scattered above the rarity floor."""
    floor = RARITY_FLOOR[rarity]
    peak = rng.choice(STAT_NAMES)
    dump = rng.choice([s for s in STAT_NAMES if s != peak])
    out: List[Tuple[str, int]] = []
    for name in STAT_NAMES:
        if name == peak:
            value = min(100, floor + 50 + rng.randrange(30))
        elif name == dump:
            value = max(1, floor - 10 + rng.randrange(15))
        else:
            value = floor + rng.randrange(40)
        out.append((name, value))
    return tuple(out)


def roll_profile(char_id: str, name: str = "", kind: str = "builtin", owner: Optional[str] = None) -> BuddyProfile:
    """Deterministically roll a companion profile for this user and character."""
    rng = _seeded_rng(owner if owner is not None else _owner(), char_id, _SALT)
    rarity = rng.choices(RARITIES, weights=[RARITY_WEIGHTS[r] for r in RARITIES])[0]
    stats = roll_stats(rng, rarity)
    shiny = rng.random() < SHINY_CHANCE
    soul = SOULS.get(char_id) if kind == "builtin" else None
    if soul is None:
        soul = Soul(name or char_id, "Imported from your collection. Has opinions about it.")
    species = char_id.upper() if kind == "builtin" else "CLIP"
    return BuddyProfile(
        char_id=char_id,
        nickname=soul.nickname,
        species=species,
        rarity=rarity,
        stats=stats,
        personality=soul.personality,
        shiny=shiny,
    )


# ------------------------------------------------------------------------------
# Things companions say
# ------------------------------------------------------------------------------

_GENERIC_LINES: Dict[str, Tuple[str, ...]] = {
    "greet": ("oh hi!", "*waves*", "you're back!", "hello hello."),
    "idle": (
        "*looks around*",
        "*stretches*",
        "nice pane you've got here.",
        "still here. still cute.",
        "what are we building today?",
        "*hums quietly*",
        "i believe in your next commit.",
        "take a breath. you're doing fine.",
        "is it snack o'clock?",
        "*watches your cursor intently*",
    ),
    "pet": ("*happy wiggle*", "again!", "hehe.", "ok that was nice."),
    "poke": ("hm?", "you rang?", "*blinks at you*", "yes? i'm listening."),
    "scene": ("ooh, new view.", "i like it here.", "*looks around*"),
    "hatch": ("*blinks* ...hi. are you mine?", "*crawls out of the shell* hello!", "i'm new here. what's a terminal?"),
    "welcome_back": ("you're back! i missed you.", "oh! it's been a while.", "*perks up* there you are."),
    "called": ("you said my name?", "*ears up* yes?", "that's me!", "present!"),
    # Reactions to the Claude Code session running next door.
    "error": (
        "ooh. that one stung.",
        "errors are just plot twists.",
        "*winces* red text.",
        "it'll work on the next try. probably.",
    ),
    "commit": ("committed! *tiny applause*", "another one in the history books.", "ship it ship it ship it.", "*salutes the commit*"),
    "pr": ("a pull request! so official.", "*fans self* a PR.", "may your reviewers be kind."),
    "test": ("tests running... *holds breath*", "come on, green. come on.", "*crosses tiny fingers*"),
    "done": ("nice turn.", "that went well, i think.", "*nods approvingly*", "all done? good job, both of you."),
    "edit": ("ooh, fresh code.", "*peeks at the diff*", "careful, that file bites."),
    "bash": ("*watches the terminal scroll*", "so many commands.", "beep boop, says the shell."),
}

_CHARACTER_LINES: Dict[str, Dict[str, Tuple[str, ...]]] = {
    "kitsune": {
        "greet": ("ah, a visitor. welcome to the shrine.", "*ears perk up* oh, it's you."),
        "idle": (
            "*tail swish*",
            "i'm not plotting anything. probably.",
            "i blessed your next commit. you're welcome.",
            "a fox's work is never done. or started.",
            "*polishes the shrine bell*",
            "foxfire's on standby. just say the word.",
            "you look like you need tea.",
        ),
        "pet": ("*happy fox noises*", "ears are a premium service.", "mm. acceptable. continue.", "my tail approves."),
        "poke": ("*ears twitch*", "the shrine is open. what do you seek?"),
        "error": ("a curse! i'll fetch the charms.",),
        "commit": ("i blessed that commit. probably.",),
    },
    "neko": {
        "greet": ("yo. pane's live.", "*lowers headphones* oh hey."),
        "idle": (
            "*bobs head to a beat you can't hear*",
            "drop's coming. any second now.",
            "lo-fi beats to debug to.",
            "*scratches the deck*",
            "uptime: purrfect.",
            "i rewired the lights again.",
            "this pane has great acoustics.",
        ),
        "pet": ("*purrs at 128 bpm*", "behind the ears. yes. there.", "+1 to vibes.", "ok ok, you can stay."),
        "poke": ("*slides one headphone off*", "requests? i take requests."),
        "error": ("record scratch.",),
        "done": ("and that's a wrap. *drops mic*",),
    },
    "ronin": {
        "greet": ("you have returned.", "*nods once*"),
        "idle": (
            "...",
            "hm.",
            "the storm waits. so do i.",
            "*adjusts scarf*",
            "patience is also a blade.",
            "a clean cut. a clean diff.",
            "the wind smells like rain.",
        ),
        "pet": ("...this is unnecessary.", "*does not smile. mostly.*", "hm. fine.", "do not tell the others."),
        "poke": ("speak.", "*hand moves to hilt* ...oh. it's you."),
        "error": ("a misstep. breathe. strike again.",),
        "commit": ("clean.",),
    },
    "witch": {
        "greet": ("the stars said you'd come!", "*waves staff* hiii!"),
        "idle": (
            "the stars say: ship it!",
            "*twirls staff*",
            "magic is just debugging with sparkles.",
            "mercury's in retrograde. blame it.",
            "i charted a lucky constellation for you.",
            "*hums a little spell*",
            "one more spell and then bed. promise.",
        ),
        "pet": ("*giggles*", "hehe, that tickles!", "+10 mana!", "careful, the hat!"),
        "poke": ("yes yes? need a spell?", "*peeks out from under the hat*"),
        "error": ("the stars did NOT foresee that.",),
        "test": ("i'm casting pass-the-tests!",),
    },
    "mecha": {
        "greet": ("OPERATOR DETECTED. HELLO.", "*boot chime* ready!"),
        "idle": (
            "SYSTEMS NOMINAL.",
            "*whirr*",
            "scanning for bugs... 0 found. suspicious.",
            "beam saber charged. morale high.",
            "i am guarding this pane.",
            "battery 99%. good day.",
            "requesting snacks. oil-based.",
        ),
        "pet": ("AFFECTION DETECTED.", "*happy beeps*", "chassis warmth +3°.", "logging this as a core memory."),
        "poke": ("AWAITING ORDERS.", "*visor brightens* yes?"),
        "error": ("ERROR DETECTED. DEPLOYING HUGS.",),
        "test": ("RUNNING DIAGNOSTICS...",),
    },
    "slime": {
        "greet": ("blub! (hello!)", "*bounces* you're here!"),
        "idle": (
            "*wobble*",
            "blub.",
            "i'm mostly water. and crown.",
            "*jiggles thoughtfully*",
            "i ate a bug. a real one.",
            "squish.",
            "the crown stays on.",
        ),
        "pet": ("*happy wobble*", "squishhh~", "blub blub!", "*melts a little*"),
        "poke": ("blub?", "*boing*"),
        "error": ("*wobbles nervously*",),
        "done": ("*happy bounce*",),
    },
}

_SCENE_LINES: Dict[str, Tuple[str, ...]] = {
    "sakura": ("the petals are extra pink today.", "hanami season, apparently."),
    "cyber": ("neon hours. my favorite.", "it's always raining in this city."),
    "rooftop": ("you can see every star from up here.", "nice view. don't look down."),
    "beach": ("smells like salt and sunscreen.", "the sunset's doing the thing again."),
    "shrine": ("so quiet you can hear the bells.", "dawn already? huh."),
}

_TIME_LINES: Dict[str, Tuple[str, ...]] = {
    "late": (
        "it's late. go to sleep.",
        "the moon is judging us.",
        "*yawns* still coding?",
        "nothing good gets merged after 2am.",
    ),
    "morning": ("morning! coffee first.", "early bird gets the merge.", "*yawns* sun's up."),
    "long": ("you've been at this a while. water?", "stretch break? i'll guard the pane."),
}

LONG_SESSION_TICKS = int(2 * 3600 / TICK_S)


def mentions(text: str, name: str) -> bool:
    """Whether a prompt addresses a companion by name (whole word, any case)."""
    if not text or not name:
        return False
    return re.search(rf"(?<![\w]){re.escape(name)}(?![\w])", text, flags=re.IGNORECASE) is not None


def pick_line(
    char_id: str,
    kind: str,
    rng: random.Random,
    recent: Sequence[str] = (),
    scene_id: Optional[str] = None,
    hour: Optional[int] = None,
    session_ticks: int = 0,
) -> str:
    """Pick something in character to say, avoiding lines said recently."""
    own = _CHARACTER_LINES.get(char_id, {})
    pool: List[str] = []
    if kind == "scene":
        pool += list(_SCENE_LINES.get(scene_id or "", ())) * 2
        pool += list(_GENERIC_LINES["scene"])
    else:
        pool += list(own.get(kind, ())) * 2
        pool += list(_GENERIC_LINES.get(kind, _GENERIC_LINES["idle"]))
        if kind in ("greet", "welcome_back", "hatch"):
            pool = list(own.get(kind, ())) * 2 + list(_GENERIC_LINES.get(kind, ()))
        if kind == "idle":
            if hour is not None and 0 <= hour < 5:
                pool += list(_TIME_LINES["late"]) * 2
            elif hour is not None and 5 <= hour < 10:
                pool += list(_TIME_LINES["morning"])
            if session_ticks >= LONG_SESSION_TICKS:
                pool += list(_TIME_LINES["long"]) * 2
    fresh = [line for line in pool if line not in recent]
    return rng.choice(fresh or pool or list(_GENERIC_LINES["idle"]))


# ------------------------------------------------------------------------------
# Per-companion state
# ------------------------------------------------------------------------------


@dataclass
class BuddyMind:
    """What one companion is doing right now: talking, being petted, idling."""

    profile: BuddyProfile
    offset: int = 0
    reaction: Optional[str] = None
    reaction_tick: int = 0
    pet_tick: Optional[int] = None
    recent: Deque[str] = field(default_factory=lambda: deque(maxlen=8))
    pets: int = 0
    met: Optional[float] = None
    greet_kind: str = "greet"
    hatch_tick: Optional[int] = None
    card_until: int = -1
    _announced_hatch: bool = True

    def start_hatch(self, tick: int) -> None:
        self.hatch_tick = tick
        self._announced_hatch = False
        self.greet_kind = "hatch"

    def hatching(self, tick: int) -> bool:
        return self.hatch_tick is not None and tick - self.hatch_tick < HATCH_TICKS

    def egg_stage(self, tick: int) -> Optional[int]:
        if not self.hatching(tick) or self.hatch_tick is None:
            return None
        return HATCH_SEQUENCE[max(0, tick - self.hatch_tick)]

    def just_hatched(self, tick: int) -> bool:
        """True once, on the first tick after the egg bursts."""
        if self._announced_hatch or self.hatch_tick is None or self.hatching(tick):
            return False
        self._announced_hatch = True
        self.card_until = tick + HATCH_CARD_TICKS
        return True

    def say(self, text: str, tick: int) -> None:
        self.reaction = text
        self.reaction_tick = tick
        self.recent.append(text)

    def hush(self) -> None:
        self.reaction = None

    def pet(self, tick: int) -> None:
        self.pet_tick = tick

    def bubble_age(self, tick: int) -> int:
        return tick - self.reaction_tick if self.reaction is not None else 0

    def speaking(self, tick: int) -> bool:
        return self.reaction is not None and self.bubble_age(tick) < BUBBLE_SHOW

    def fading(self, tick: int) -> bool:
        return self.speaking(tick) and self.bubble_age(tick) >= BUBBLE_SHOW - FADE_WINDOW

    def petting(self, tick: int) -> bool:
        return self.pet_tick is not None and 0 <= tick - self.pet_tick < PET_BURST_TICKS

    def heart_frame(self, tick: int) -> Optional[int]:
        return tick - self.pet_tick if self.petting(tick) and self.pet_tick is not None else None

    def update(self, tick: int) -> None:
        if self.reaction is not None and self.bubble_age(tick) >= BUBBLE_SHOW:
            self.reaction = None

    def pose(self, tick: int) -> Tuple[int, bool]:
        excited = self.speaking(tick) or self.petting(tick)
        return idle_pose(tick + self.offset, excited=excited)


def make_minds(specs: Sequence[object], owner: Optional[str] = None) -> List[BuddyMind]:
    """One mind per character spec, with staggered idle loops so they don't blink in sync."""
    minds: List[BuddyMind] = []
    for idx, spec in enumerate(specs):
        profile = roll_profile(
            getattr(spec, "id"),
            name=getattr(spec, "name", ""),
            kind=getattr(spec, "kind", "builtin"),
            owner=owner,
        )
        minds.append(BuddyMind(profile=profile, offset=(idx * 6) % len(IDLE_SEQUENCE)))
    return minds


class SpeechDirector:
    """Decides who talks and when, so there is only ever one bubble on screen."""

    GREET_DELAY = 4  # ~2 s after the companions appear
    AMBIENT_MIN = 90  # ~45 s between unprompted remarks...
    AMBIENT_MAX = 240  # ...up to ~2 min

    def __init__(
        self,
        rng: Optional[random.Random] = None,
        start_tick: int = 0,
        greet: bool = True,
        clock: Optional[Callable[[], int]] = None,
    ) -> None:
        self.rng = rng or random.Random()
        self.clock = clock or (lambda: _dt.datetime.now().hour)
        self.muted = False
        self.session_start = start_tick
        self.last_speaker: Optional[int] = None
        self._greet_at: Optional[int] = None
        self._next_ambient = 0
        self._next_session_react = 0
        self.reset(start_tick, greet=greet)

    def reset(self, tick: int, greet: bool = True) -> None:
        self._greet_at = tick + self.GREET_DELAY if greet else None
        self._next_ambient = tick + self.rng.randint(self.AMBIENT_MIN, self.AMBIENT_MAX)
        self.last_speaker = None

    def set_muted(self, muted: bool, minds: Sequence[BuddyMind]) -> None:
        self.muted = muted
        if muted:
            for mind in minds:
                mind.hush()

    def update(
        self,
        minds: Sequence[BuddyMind],
        tick: int,
        focus: int = 0,
        scene_id: Optional[str] = None,
    ) -> None:
        for mind in minds:
            mind.update(tick)
        hatched = [i for i, m in enumerate(minds) if m.just_hatched(tick)]
        if any(m.hatching(tick) for m in minds):
            return
        if hatched and not self.muted:
            self._greet_at = None
            self._speak(minds, hatched[0], "hatch", tick, scene_id)
            return
        if self.muted or not minds or any(m.speaking(tick) for m in minds):
            return
        if self._greet_at is not None:
            if tick >= self._greet_at:
                self._greet_at = None
                idx = focus % len(minds)
                returning = [i for i, m in enumerate(minds) if m.greet_kind == "welcome_back"]
                if returning:
                    idx = returning[0]
                self._speak(minds, idx, minds[idx].greet_kind, tick, scene_id)
            return
        if tick >= self._next_ambient:
            others = [i for i in range(len(minds)) if i != self.last_speaker]
            self._speak(minds, self.rng.choice(others or [0]), "idle", tick, scene_id)
            self._next_ambient = tick + self.rng.randint(self.AMBIENT_MIN, self.AMBIENT_MAX)

    def react(
        self,
        minds: Sequence[BuddyMind],
        idx: int,
        kind: str,
        tick: int,
        scene_id: Optional[str] = None,
        chance: float = 1.0,
    ) -> Optional[str]:
        """Have companion `idx` respond to something the user just did."""
        if self.muted or not minds or self.rng.random() > chance:
            return None
        self._greet_at = None
        return self._speak(minds, idx % len(minds), kind, tick, scene_id)

    # Session reactions: how likely a companion is to comment, strongest first.
    SESSION_CHANCE: Tuple[Tuple[str, float], ...] = (
        ("error", 0.7),
        ("commit", 0.9),
        ("pr", 0.9),
        ("test", 0.5),
        ("done", 0.35),
        ("edit", 0.12),
        ("bash", 0.06),
    )
    SESSION_GAP = 30  # at least ~15 s between unprompted session remarks

    def observe(
        self,
        events: Sequence[object],
        minds: Sequence[BuddyMind],
        tick: int,
        focus: int = 0,
    ) -> Optional[str]:
        """React to what just happened in the Claude Code session, like the companion does."""
        if self.muted or not minds or not events:
            return None
        if any(m.hatching(tick) for m in minds):
            return None
        for event in events:
            if getattr(event, "kind", "") != "prompt":
                continue
            text = getattr(event, "text", "")
            for idx, mind in enumerate(minds):
                if mentions(text, mind.profile.nickname):
                    self._next_session_react = tick + self.SESSION_GAP
                    return self._speak(minds, idx, "called", tick, None)
        if tick < self._next_session_react or any(m.speaking(tick) for m in minds):
            return None
        kinds = {getattr(e, "kind", "") for e in events}
        for kind, chance in self.SESSION_CHANCE:
            if kind in kinds:
                self._next_session_react = tick + self.SESSION_GAP
                if self.rng.random() > chance:
                    return None
                idx = focus % len(minds) if self.rng.random() < 0.5 else self.rng.randrange(len(minds))
                return self._speak(minds, idx, kind, tick, None)
        return None

    def _speak(
        self,
        minds: Sequence[BuddyMind],
        idx: int,
        kind: str,
        tick: int,
        scene_id: Optional[str],
    ) -> str:
        speaker = minds[idx]
        for other in minds:
            if other is not speaker:
                other.hush()
        line = pick_line(
            speaker.profile.char_id,
            kind,
            self.rng,
            recent=speaker.recent,
            scene_id=scene_id,
            hour=self.clock(),
            session_ticks=tick - self.session_start,
        )
        speaker.say(line, tick)
        self.last_speaker = idx
        self._next_ambient = max(self._next_ambient, tick + BUBBLE_SHOW + self.AMBIENT_MIN // 2)
        return line


# ------------------------------------------------------------------------------
# Terminal-cell layout: bubbles, hearts, name tags, card
# ------------------------------------------------------------------------------


@dataclass(frozen=True)
class CellBox:
    """Inclusive rectangle of terminal cells."""

    left: int
    top: int
    right: int
    bottom: int

    @property
    def width(self) -> int:
        return self.right - self.left + 1

    @property
    def height(self) -> int:
        return self.bottom - self.top + 1


class CellGrid:
    """Maps between canvas pixels and the terminal cells they are shown in."""

    def __init__(self, cols: int, rows: int, px_w: int, px_h: int) -> None:
        self.cols = max(1, cols)
        self.rows = max(1, rows)
        self.px_w = max(1, px_w)
        self.px_h = max(1, px_h)

    def box_to_cells(self, box_px: Tuple[int, int, int, int]) -> CellBox:
        x0, y0, x1, y1 = box_px
        left = int(x0 * self.cols / self.px_w)
        top = int(y0 * self.rows / self.px_h)
        right = max(left, math.ceil(x1 * self.cols / self.px_w) - 1)
        bottom = max(top, math.ceil(y1 * self.rows / self.px_h) - 1)
        return CellBox(
            max(0, min(self.cols - 1, left)),
            max(0, min(self.rows - 1, top)),
            max(0, min(self.cols - 1, right)),
            max(0, min(self.rows - 1, bottom)),
        )

    def cells_to_px(self, box: CellBox) -> Tuple[int, int, int, int]:
        x0 = int(round(box.left * self.px_w / self.cols))
        x1 = int(round((box.right + 1) * self.px_w / self.cols))
        y0 = int(round(box.top * self.px_h / self.rows))
        y1 = int(round((box.bottom + 1) * self.px_h / self.rows))
        return max(0, x0), max(0, y0), min(self.px_w, x1), min(self.px_h, y1)


def fill_cells(frame: np.ndarray, grid: CellGrid, box: CellBox, color: RGB) -> None:
    """Paint a solid backing behind text, so it reads in both half-block and Kitty modes."""
    x0, y0, x1, y1 = grid.cells_to_px(box)
    if x1 > x0 and y1 > y0:
        frame[y0:y1, x0:x1] = np.array(color, dtype=np.uint8)


def darken_cells(frame: np.ndarray, grid: CellGrid, box: CellBox, keep: float = 0.5) -> None:
    x0, y0, x1, y1 = grid.cells_to_px(box)
    if x1 > x0 and y1 > y0:
        patch = frame[y0:y1, x0:x1].astype(np.uint16)
        frame[y0:y1, x0:x1] = (patch * int(keep * 256) >> 8).astype(np.uint8)


def wrap_text(text: str, width: int) -> List[str]:
    lines = textwrap.wrap(text, width=max(1, width), break_long_words=True, break_on_hyphens=False)
    return lines or [""]


@dataclass
class BubbleLayout:
    """Where a speech bubble goes. `inline` is the narrow fallback: a quote on the name row."""

    box: CellBox
    lines: List[str]
    tails: List[Tuple[int, int, str]]
    inline: bool = False


def _clamp(value: int, lo: int, hi: int) -> int:
    return max(lo, min(hi, value)) if hi >= lo else lo


def layout_bubble(
    text: str,
    anchor: CellBox,
    region: CellBox,
    prefer: int = -1,
    obstacles: Sequence[CellBox] = (),
) -> BubbleLayout:
    """Place a bubble beside the sprite (tail `─`), else above it (tail `╲`), else inline."""

    def beside(direction: int) -> Optional[BubbleLayout]:
        rows_overlap = [o for o in obstacles if o.bottom >= anchor.top and o.top <= anchor.bottom]
        if direction < 0:
            limit = max([region.left] + [o.right + 1 for o in rows_overlap if o.right < anchor.left])
            avail = (anchor.left - 1) - limit
        else:
            limit = min([region.right] + [o.left - 1 for o in rows_overlap if o.left > anchor.right])
            avail = limit - anchor.right - 1
        width = min(BUBBLE_WIDTH, avail)
        if width < BUBBLE_MIN_WIDTH:
            return None
        lines = wrap_text(text, min(BUBBLE_WRAP, width - 4))
        height = len(lines) + 2
        if height > region.height:
            return None
        mouth = anchor.top + (anchor.height * 3) // 10
        top = _clamp(mouth - height // 2, region.top, region.bottom - height + 1)
        tail_row = _clamp(mouth, top + 1, top + height - 2)
        if direction < 0:
            tail_col = anchor.left - 1
            left = tail_col - width
        else:
            tail_col = anchor.right + 1
            left = tail_col + 1
        return BubbleLayout(CellBox(left, top, left + width - 1, top + height - 1), lines, [(tail_row, tail_col, "─")])

    def above() -> Optional[BubbleLayout]:
        width = min(BUBBLE_WIDTH, region.width - 2)
        if width < BUBBLE_MIN_WIDTH:
            return None
        lines = wrap_text(text, min(BUBBLE_WRAP, width - 4))
        height = len(lines) + 2
        tail_rows = min(2, (anchor.top - region.top) - height)
        if tail_rows < 1:
            return None
        head_x = (anchor.left + anchor.right) // 2
        # Like the companion: the bubble hugs the right, its tail drops from near its
        # right edge and leans in toward the sprite's head.
        left = _clamp(head_x - width + 8, region.left, region.right - width + 1)
        start = _clamp(head_x - (tail_rows - 1), left + 2, left + width - 3)
        lean = 1 if head_x >= start else -1
        top = anchor.top - tail_rows - height
        glyph = "╲" if lean > 0 else "╱"
        tails = [(top + height + i, start + i * lean, glyph) for i in range(tail_rows)]
        return BubbleLayout(CellBox(left, top, left + width - 1, top + height - 1), lines, tails)

    for attempt in (lambda: beside(prefer), lambda: beside(-prefer), above):
        placed = attempt()
        if placed is not None:
            return placed

    cap = max(1, min(NARROW_QUIP_CAP, region.width - 4))
    quip = text if len(text) <= cap else text[: max(1, cap - 1)] + "…"
    return BubbleLayout(anchor, [f'"{quip}"'], [], inline=True)


def _box_overlays(
    frame: np.ndarray,
    grid: CellGrid,
    box: CellBox,
    border: RGB,
    rows: Sequence[Sequence[Tuple[str, RGB, str]]],
) -> List[Overlay]:
    """A rounded box on a dark backing, like the companion's bubble on a dark terminal."""
    overlays: List[Overlay] = []
    inner_w = box.width - 2
    if inner_w < 1 or box.height < 3:
        return overlays
    fill_cells(frame, grid, box, PANEL_BG)
    overlays.append((box.top, box.left, "╭" + "─" * inner_w + "╮", border, PANEL_BG))
    overlays.append((box.bottom, box.left, "╰" + "─" * inner_w + "╯", border, PANEL_BG))
    for i in range(box.height - 2):
        r = box.top + 1 + i
        overlays.append((r, box.left, "│", border, PANEL_BG))
        used = 0
        for text, fg, attrs in rows[i] if i < len(rows) else ():
            text = text[: max(0, inner_w - used)]
            if not text:
                continue
            overlays.append((r, box.left + 1 + used, text, fg, PANEL_BG, attrs))
            used += len(text)
        if used < inner_w:
            overlays.append((r, box.left + 1 + used, " " * (inner_w - used), TEXT_COLOR, PANEL_BG))
        overlays.append((r, box.right, "│", border, PANEL_BG))
    return overlays


def bubble_overlays(
    frame: np.ndarray,
    grid: CellGrid,
    layout: BubbleLayout,
    color: RGB,
    fading: bool,
) -> List[Overlay]:
    border = INACTIVE if fading else color
    text_fg = INACTIVE if fading else TEXT_COLOR
    rows = [[(" " + line, text_fg, "3")] for line in layout.lines]
    overlays = _box_overlays(frame, grid, layout.box, border, rows)
    for r, c, glyph in layout.tails:
        fill_cells(frame, grid, CellBox(c, r, c, r), PANEL_BG)
        overlays.append((r, c, glyph, border, PANEL_BG))
    return overlays


def heart_overlays(frame_idx: int, anchor: CellBox, region: CellBox) -> List[Overlay]:
    pattern = PET_HEARTS[max(0, min(len(PET_HEARTS) - 1, frame_idx))]
    rise = frame_idx // 2 if anchor.height >= 8 else 0
    row = max(region.top, anchor.top - 1 - rise)
    overlays: List[Overlay] = []
    for i, ch in enumerate(pattern):
        if ch == " ":
            continue
        col = anchor.left + int((i + 0.5) * anchor.width / len(pattern))
        overlays.append((row, col, ch, HEART_COLOR, None, "1"))
    return overlays


_SPARKLE_SPOTS: Tuple[Tuple[float, float], ...] = ((-0.1, 0.15), (1.05, 0.3), (0.2, -0.05), (0.95, 0.75), (-0.05, 0.6))


def sparkle_overlays(tick: int, anchor: CellBox, region: CellBox) -> List[Overlay]:
    """Shiny companions twinkle: two of five spots light up each tick."""
    overlays: List[Overlay] = []
    for i, (fx, fy) in enumerate(_SPARKLE_SPOTS):
        phase = (tick + i * 2) % 5
        if phase > 1:
            continue
        col = anchor.left + int(round(fx * (anchor.width - 1)))
        row = anchor.top + int(round(fy * (anchor.height - 1)))
        if region.left <= col <= region.right and region.top <= row <= region.bottom:
            overlays.append((row, col, "✦" if phase == 0 else "·", SHINY_COLOR, None, "1"))
    return overlays


def _ago(seconds: float) -> str:
    days = int(seconds // 86400)
    if days >= 1:
        return f"{days} day{'s' if days != 1 else ''} ago"
    hours = int(seconds // 3600)
    if hours >= 1:
        return f"{hours}h ago"
    return "today"


def _name_row(anchor: CellBox, region: CellBox) -> int:
    return min(anchor.bottom + 1, region.bottom)


def name_overlay(
    frame: np.ndarray,
    grid: CellGrid,
    profile: BuddyProfile,
    anchor: CellBox,
    region: CellBox,
    focused: bool,
    hatching: bool = False,
) -> Overlay:
    nickname = "???" if hatching else profile.nickname
    text = f" {nickname} " if focused else nickname
    text = text[: max(1, region.width)]
    row = _name_row(anchor, region)
    center = (anchor.left + anchor.right + 1) // 2
    col = _clamp(center - len(text) // 2, region.left, region.right - len(text) + 1)
    if focused:
        return (row, col, text, profile.color, None, "1;3;7")
    darken_cells(frame, grid, CellBox(col, row, col + len(text) - 1, row), keep=0.45)
    return (row, col, text, INACTIVE, None, "3")


def inline_quip_overlay(
    frame: np.ndarray,
    grid: CellGrid,
    layout: BubbleLayout,
    color: RGB,
    fading: bool,
    region: CellBox,
) -> Overlay:
    text = layout.lines[0][: max(1, region.width)]
    row = _name_row(layout.box, region)
    center = (layout.box.left + layout.box.right + 1) // 2
    col = _clamp(center - len(text) // 2, region.left, region.right - len(text) + 1)
    darken_cells(frame, grid, CellBox(col, row, col + len(text) - 1, row), keep=0.35)
    return (row, col, text, INACTIVE if fading else color, None, "3")


def card_rows(
    profile: BuddyProfile,
    inner_w: int,
    pets: int = 0,
    met: Optional[float] = None,
    now: Optional[float] = None,
) -> List[List[Tuple[str, RGB, str]]]:
    """Contents of the stats card, like the one `/buddy` shows."""
    text_w = max(8, inner_w - 2)
    badge = f"{profile.stars} {profile.rarity.upper()}"
    shiny = " ✦ SHINY" if profile.shiny else ""
    gap = max(1, text_w - len(badge) - len(shiny) - len(profile.species))
    rows: List[List[Tuple[str, RGB, str]]] = [
        [
            (" " + badge, profile.color, "1"),
            (shiny, SHINY_COLOR, "1"),
            (" " * gap + profile.species, INACTIVE, ""),
        ],
        [],
        [(" " + profile.nickname, profile.color, "1")],
    ]
    for line in wrap_text(f'"{profile.personality}"', text_w):
        rows.append([(" " + line, TEXT_COLOR, "3")])
    rows.append([])
    bar_w = max(4, min(10, text_w - 16))
    for name, value in profile.stats:
        filled = int(round(value / 100 * bar_w))
        rows.append(
            [
                (f" {name:<10}", INACTIVE, ""),
                ("█" * filled, profile.color, ""),
                ("░" * (bar_w - filled), INACTIVE, "2"),
                (f" {value:>3}", TEXT_COLOR, ""),
            ]
        )
    if met is not None:
        rows.append([])
        when = _ago(max(0.0, (now if now is not None else met) - met))
        hearts = f" {HEART} {pets} pet{'s' if pets != 1 else ''}"
        rows.append([(hearts, HEART_COLOR, ""), (f" · met {when}", INACTIVE, "3")])
    return rows


def card_overlays(
    frame: np.ndarray,
    grid: CellGrid,
    profile: BuddyProfile,
    anchor: CellBox,
    region: CellBox,
    pets: int = 0,
    met: Optional[float] = None,
    now: Optional[float] = None,
) -> List[Overlay]:
    width = min(36, region.width - 2)
    if width < 26:
        return []
    rows = card_rows(profile, width - 2, pets=pets, met=met, now=now)
    if len(rows) + 2 > region.height:
        rows = [r for r in rows if r]  # drop spacer rows first
    if len(rows) + 2 > region.height:
        return []
    height = len(rows) + 2
    center = (region.left + region.right) // 2
    if (anchor.left + anchor.right) // 2 < center:
        left = region.right - width  # buddy on the left: card goes right
    else:
        left = region.left + 1
    top = region.top + (1 if region.height > height + 1 else 0)
    box = CellBox(left, top, left + width - 1, top + height - 1)
    return _box_overlays(frame, grid, box, profile.color, rows)


def compose_companion_ui(
    frame: np.ndarray,
    agents: Sequence[object],
    minds: Sequence[BuddyMind],
    tick: int,
    cols: int,
    rows: int,
    focus: Optional[int] = None,
    show_card: bool = False,
    muted: bool = False,
    now: Optional[float] = None,
) -> List[Overlay]:
    """Paint text backings into `frame` and return overlays for name tags, hearts, bubbles and card.

    `agents` are CharacterAgents rendered into `frame` this frame (their `sprite_box`
    and `region_box` are in canvas pixels); `minds` is aligned with them.
    """
    px_h, px_w = frame.shape[:2]
    grid = CellGrid(cols, rows, px_w, px_h)
    entries = []
    for idx, (agent, mind) in enumerate(zip(agents, minds)):
        box_px = getattr(agent, "sprite_box", None)
        if box_px is None:
            continue
        region_px = getattr(agent, "region_box", None) or (0, 0, px_w, px_h)
        entries.append((idx, agent, mind, grid.box_to_cells(box_px), grid.box_to_cells(region_px)))

    names: List[Overlay] = []
    hearts: List[Overlay] = []
    bubbles: List[Overlay] = []
    card: List[Overlay] = []
    sprite_boxes = [e[3] for e in entries]

    for idx, agent, mind, box, region in entries:
        layout: Optional[BubbleLayout] = None
        if mind.speaking(tick) and not muted and mind.reaction:
            layout = layout_bubble(
                mind.reaction,
                box,
                region,
                prefer=-1 if getattr(agent, "facing", -1) < 0 else 1,
                obstacles=[b for b in sprite_boxes if b is not box],
            )
        fading = mind.fading(tick)
        if layout is not None and layout.inline:
            names.append(inline_quip_overlay(frame, grid, layout, mind.profile.color, fading, region))
        else:
            names.append(
                name_overlay(
                    frame, grid, mind.profile, box, region, focused=(focus == idx), hatching=mind.hatching(tick)
                )
            )
        if mind.profile.shiny and not mind.hatching(tick):
            hearts.extend(sparkle_overlays(tick, box, region))
        heart_idx = mind.heart_frame(tick)
        if heart_idx is not None:
            hearts.extend(heart_overlays(heart_idx, box, region))
        if layout is not None and not layout.inline:
            bubbles.extend(bubble_overlays(frame, grid, layout, mind.profile.color, fading))

    chosen = None
    if show_card and entries:
        chosen = next((e for e in entries if e[0] == (focus or 0)), entries[0])
    else:
        # A freshly hatched companion shows you its card for a few seconds.
        chosen = next((e for e in entries if e[2].card_until > tick), None)
    if chosen is not None:
        _, _, mind, box, region = chosen
        card = card_overlays(frame, grid, mind.profile, box, region, pets=mind.pets, met=mind.met, now=now)

    return names + hearts + bubbles + card


def text_plate(
    frame: np.ndarray,
    cols: int,
    rows: int,
    row: int,
    col: int,
    text: str,
    fg: RGB = TEXT_COLOR,
    bg: RGB = PANEL_BG,
    attrs: str = "",
) -> Overlay:
    """A one-line label with a solid backing painted into the frame (toasts, help)."""
    px_h, px_w = frame.shape[:2]
    grid = CellGrid(cols, rows, px_w, px_h)
    fill_cells(frame, grid, CellBox(col, row, col + max(0, len(text) - 1), row), bg)
    return (row, col, text, fg, bg, attrs)
