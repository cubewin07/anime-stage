"""Personality engine: traits → needs → mood → utility-scored behaviours, relationships, chatter.

Each `CharacterAgent` owns a `Brain`. Needs drift over time depending on what the agent is
doing; a small utility AI scores candidate behaviours from needs × traits (+ mood and
relationships with whoever is on stage), and pair-specific interactions fire when two
characters meet.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Dict, List, Optional, Sequence, Tuple

from anime_stage import roster
from anime_stage.roster import Traits

if TYPE_CHECKING:  # pragma: no cover
    from anime_stage.characters import CharacterAgent

MOODS = ("happy", "excited", "sleepy", "grumpy", "shy", "focused")

# Mood -> default face (characters may override via CharacterDef.mood_expressions).
MOOD_FACES: Dict[str, str] = {
    "happy": "happy",
    "excited": "excited",
    "sleepy": "sleepy",
    "grumpy": "angry",
    "shy": "shy",
    "focused": "focused",
}

# Mood -> walk speed multiplier.
MOOD_SPEED: Dict[str, float] = {
    "happy": 1.0,
    "excited": 1.3,
    "sleepy": 0.6,
    "grumpy": 0.85,
    "shy": 0.75,
    "focused": 1.0,
}

# Mood -> particle emission interval multiplier (smaller = more frequent).
MOOD_PARTICLE_INTERVAL: Dict[str, float] = {
    "happy": 1.0,
    "excited": 0.65,
    "sleepy": 1.4,
    "grumpy": 1.35,
    "shy": 1.15,
    "focused": 0.9,
}

MOOD_FADE = 0.02  # per second, see Brain.nudge

GENERIC_LINES: Dict[str, Tuple[str, ...]] = {
    "greet": ("Hi hi!", "Yo!", "Hey there~"),
    "cheer": ("Yay!", "Let's go!", "Woo!"),
    "duet": ("La la~", "Dance with me!", "♪♪♪"),
    "tag": ("Tag, you're it!", "Catch me!", "Hehe!"),
    "sleepy": ("*yawn*", "Five more min...", "zzz..."),
    "grumpy": ("Hmph.", "Not now.", "Ugh..."),
    "excited": ("So hyped!", "Let's goooo!", "Wheee!"),
}


@dataclass
class Needs:
    """Urgency in 0..1 (higher = wants it more)."""

    rest: float = 0.2
    social: float = 0.4
    fun: float = 0.4
    show: float = 0.3

    def clamp(self) -> None:
        for name in ("rest", "social", "fun", "show"):
            setattr(self, name, max(0.0, min(1.0, getattr(self, name))))


# Per-second need drift while performing each action (negative = satisfies the need).
_ACTION_EFFECTS: Dict[str, Tuple[float, float, float, float]] = {
    #            rest    social   fun     show
    "idle":     (-0.02,  0.03,   0.03,   0.02),
    "walk":     (0.02,   0.03,   -0.02,  0.02),
    "dash":     (0.08,   0.02,   -0.06,  0.00),
    "jump":     (0.05,   0.02,   -0.08,  0.00),
    "dance":    (0.04,   -0.04,  -0.12,  -0.05),
    "wave":     (0.00,   -0.15,  -0.02,  0.00),
    "sleep":    (-0.22,  0.02,   0.02,   0.01),
    "slump":    (0.00,   0.02,   0.03,   0.00),
    "stretch":  (-0.10,  0.00,   -0.02,  0.00),
    "high_five": (0.00,  -0.20,  -0.08,  0.00),
    "quirk":    (-0.03,  0.02,   -0.07,  0.00),
    "signature": (0.06,  0.00,   -0.05,  -0.25),
    "special":  (0.06,   0.00,   -0.05,  -0.20),
}

_DURATIONS: Dict[str, Tuple[float, float]] = {
    "signature": (1.7, 2.6),
    "walk": (1.8, 3.4),
    "jump": (0.85, 1.25),
    "dance": (2.2, 3.6),
    "dash": (0.75, 1.15),
    "idle": (1.0, 2.0),
    "quirk": (2.2, 3.4),
    "sleep": (2.6, 4.2),
    "wave": (1.2, 1.8),
}


@dataclass(frozen=True)
class Interaction:
    """A pair interaction: what each side does, the shared emote and who says what."""

    kind: str
    a_action: str
    b_action: str
    emote: str
    a_line: Tuple[str, ...] = ()
    b_line: Tuple[str, ...] = ()
    a_face: Optional[str] = None
    b_face: Optional[str] = None
    duration: float = 2.0
    a_flee: bool = False  # side A runs away instead of facing B
    b_flee: bool = False
    a_chase: bool = False  # side A dashes toward B


# Relationship table: (a, b) -> (affinity -1..1, signature interaction or None).
RELATIONSHIPS: Dict[Tuple[str, str], Tuple[float, Optional[Interaction]]] = {
    ("ronin", "mecha"): (0.4, Interaction(
        "spar", "signature", "signature", "sparkle",
        ("Draw.",), ("Combat mode!",), "focused", "angry", 2.2)),
    ("ronin", "ninja"): (-0.3, Interaction(
        "standoff", "idle", "idle", "sparkle",
        ("...",), ("...!",), "focused", "focused", 2.4)),
    ("kitsune", "witch"): (0.8, Interaction(
        "tea", "idle", "wave", "heart",
        ("Tea time~?",), ("Two sugars!",), "happy", "happy", 2.6)),
    ("neko", "idol"): (0.7, Interaction(
        "concert", "signature", "dance", "note",
        ("Drop the beat!",), ("Encore!",), "excited", "sing", 3.0)),
    ("oni", "idol"): (0.6, Interaction(
        "drum_vocals", "signature", "dance", "note",
        ("DON DON!",), ("Sing along~",), "excited", "sing", 3.0)),
    ("witch", "yurei"): (0.9, Interaction(
        "ghost_friend", "wave", "wave", "heart",
        ("Boo to you too~",), ("H-hello...",), "happy", "shy", 2.2)),
    ("dragon", "slime"): (0.3, Interaction(
        "chase", "dash", "jump", "sparkle",
        ("Rawr! Snack!",), ("Not a snack!!",), "excited", "surprised", 1.2, a_chase=True)),
    ("tengu", "witch"): (-0.1, Interaction(
        "hat_heist", "dash", "jump", "sparkle",
        ("Nice hat! Mine!",), ("HEY! My hat!",), "smug", "angry", 1.2, a_chase=True)),
    ("neko", "mecha"): (0.5, Interaction(
        "hack", "quirk", "idle", "note",
        ("Firmware update~",), ("BEEP?!",), "smug", "surprised", 2.0)),
    ("kitsune", "slime"): (0.5, Interaction(
        "poke", "wave", "jump", "heart",
        ("Boop!",), ("Bloop!",), "joy", "joy", 1.6)),
}

_YUREI_HIDE = Interaction(
    "hide", "idle", "walk", "sparkle",
    ("Oh? Hello~",), ("Eep!",), "surprised", "shy", 1.6, b_flee=True)


def relationship(a: str, b: str) -> Tuple[float, Optional[Interaction], bool]:
    """Return (affinity, interaction, swapped) for an unordered pair."""
    if (a, b) in RELATIONSHIPS:
        aff, inter = RELATIONSHIPS[(a, b)]
        return aff, inter, False
    if (b, a) in RELATIONSHIPS:
        aff, inter = RELATIONSHIPS[(b, a)]
        return aff, inter, True
    # Yurei is shy of everyone she has no special bond with.
    if b == "yurei":
        return -0.2, _YUREI_HIDE, False
    if a == "yurei":
        return -0.2, _YUREI_HIDE, True
    return 0.1, None, False


def affinity(a: str, b: str) -> float:
    return relationship(a, b)[0]


@dataclass
class Brain:
    char_id: str
    traits: Traits
    lines: Sequence[str] = ()
    mood_faces: Dict[str, str] = field(default_factory=dict)
    needs: Needs = field(default_factory=Needs)
    mood: str = "happy"
    chatter_cooldown: float = 3.0
    target_x: Optional[float] = None
    heading: Optional[int] = None  # direction of the chosen action, None if it does not matter
    # Mood -> extra score from something that happened. Fades by MOOD_FADE per second.
    nudges: Dict[str, float] = field(default_factory=dict)

    @classmethod
    def for_character(cls, char_id: str, rng: Optional[random.Random] = None) -> "Brain":
        rng = rng or random.Random(hash(char_id) & 0xFFFF)
        defn = roster.get(char_id)
        traits = defn.traits if defn else Traits()
        lines = tuple(defn.chatter) if defn else ()
        faces = dict(defn.mood_expressions) if defn else {}
        needs = Needs(
            rest=rng.uniform(0.0, 0.35),
            social=rng.uniform(0.2, 0.6),
            fun=rng.uniform(0.2, 0.6),
            show=rng.uniform(0.1, 0.5),
        )
        brain = cls(char_id=char_id, traits=traits, lines=lines, mood_faces=faces, needs=needs,
                    chatter_cooldown=rng.uniform(1.5, 6.0))
        brain.update_mood()
        return brain

    # ------------------------------------------------------------ needs & mood
    def tick(self, dt: float, action: str) -> None:
        self._drift(dt, action)
        self.settle(dt)

    def settle(self, dt: float) -> None:
        """Let moods from events fade, without needs that build up."""
        self.chatter_cooldown = max(0.0, self.chatter_cooldown - dt)
        self.nudges = {m: v - MOOD_FADE * dt for m, v in self.nudges.items() if v > MOOD_FADE * dt}
        self.update_mood()

    def _drift(self, dt: float, action: str) -> None:
        tr = self.traits
        eff = _ACTION_EFFECTS.get(action, _ACTION_EFFECTS["idle"])
        n = self.needs
        # Energetic characters tire slower; sociable ones get lonely faster; playful ones bore faster.
        n.rest += eff[0] * dt * (1.3 - 0.6 * tr.energy if eff[0] > 0 else 1.0)
        n.social += eff[1] * dt * (0.5 + tr.sociability if eff[1] > 0 else 1.0)
        n.fun += eff[2] * dt * (0.5 + tr.playfulness if eff[2] > 0 else 1.0)
        n.show += eff[3] * dt * (0.4 + 0.6 * (1.0 - tr.shyness) if eff[3] > 0 else 1.0)
        n.clamp()

    def nudge(self, mood: str, strength: float = 1.0) -> None:
        """Push towards a mood. At strength 1 it lasts for roughly half a minute."""
        self.nudges[mood] = max(strength, self.nudges.get(mood, 0.0))
        self.update_mood()

    def update_mood(self) -> None:
        n, tr = self.needs, self.traits
        scores = {
            "sleepy": n.rest * 1.4 - 0.25,
            "grumpy": (n.rest + n.social) * 0.5 - 0.35 - tr.playfulness * 0.2,
            "excited": n.show * 0.6 + tr.energy * 0.5 - n.rest * 0.8,
            "shy": tr.shyness * 0.9 - n.social * 0.2,
            "focused": tr.focus * 0.7 - n.fun * 0.3,
            "happy": 0.45 + tr.playfulness * 0.1 - n.rest * 0.3,
        }
        for mood, extra in self.nudges.items():
            scores[mood] += extra
        self.mood = max(scores, key=lambda k: scores[k])

    @property
    def face(self) -> str:
        return self.mood_faces.get(self.mood, MOOD_FACES[self.mood])

    @property
    def speed(self) -> float:
        return MOOD_SPEED.get(self.mood, 1.0) * (0.75 + 0.5 * self.traits.energy)

    @property
    def particle_interval_scale(self) -> float:
        return MOOD_PARTICLE_INTERVAL.get(self.mood, 1.0)

    # ------------------------------------------------------------ decisions
    def score_behaviours(self, agent: "CharacterAgent", others: Sequence["CharacterAgent"]) -> Dict[str, float]:
        n, tr = self.needs, self.traits
        friend, foe = self._closest_by_affinity(agent, others)
        s: Dict[str, float] = {
            "idle": 0.18 + tr.focus * 0.1,
            "walk": 0.22 + tr.energy * 0.2,
            "quirk": 0.12 + n.fun * 0.35 + tr.focus * 0.15,
            "dance": n.fun * 0.6 * tr.playfulness + 0.05,
            "jump": n.fun * 0.35 * tr.energy + 0.04,
            "dash": tr.energy * 0.25 * (1.0 - n.rest),
            "signature": n.show * 0.8 * (1.0 - 0.6 * tr.shyness) + 0.04,
            "sleep": max(0.0, n.rest - 0.35) * 1.8,
        }
        if friend is not None:
            s["approach"] = n.social * tr.sociability * 1.1
        if foe is not None:
            s["avoid"] = tr.shyness * 0.6 + max(0.0, -affinity(self.char_id, foe.spec.id)) * 0.4
        quarry = self._chase_target(agent, others)
        if quarry is not None:
            s["chase"] = (n.fun * 0.45 + tr.playfulness * 0.4) * tr.energy
        if self.mood == "sleepy":
            s["sleep"] *= 1.6
            s["dash"] *= 0.3
        elif self.mood == "excited":
            s["signature"] *= 1.4
            s["dance"] *= 1.3
        elif self.mood == "grumpy":
            s["dance"] *= 0.4
            if "approach" in s:
                s["approach"] *= 0.4
        return s

    def choose(
        self, agent: "CharacterAgent", others: Sequence["CharacterAgent"], rng: random.Random
    ) -> Tuple[str, float]:
        scores = self.score_behaviours(agent, others)
        scores.pop(agent.action, None)  # avoid repeating the same behaviour back-to-back
        # Soft-max-ish weighted pick keeps variety while respecting utilities.
        items = [(k, max(0.0, v) ** 1.6 + 0.01) for k, v in scores.items()]
        total = sum(w for _, w in items)
        r = rng.uniform(0.0, total)
        acc = 0.0
        choice = items[-1][0]
        for k, w in items:
            acc += w
            if r <= acc:
                choice = k
                break

        self.target_x = self.heading = None
        if choice in ("approach", "avoid"):
            friend, foe = self._closest_by_affinity(agent, others)
            other = friend if choice == "approach" else foe
            if other is not None:
                if choice == "approach":
                    self.target_x = other.x
                    self.heading = 1 if other.x >= agent.x else -1
                else:
                    self.heading = -1 if other.x >= agent.x else 1
            choice = "walk"
        elif choice == "chase":
            quarry = self._chase_target(agent, others)
            if quarry is not None:
                self.target_x = quarry.x
                self.heading = 1 if quarry.x >= agent.x else -1
            choice = "dash"
        lo, hi = _DURATIONS.get(choice, (1.5, 2.5))
        return choice, rng.uniform(lo, hi)

    def _chase_target(
        self, agent: "CharacterAgent", others: Sequence["CharacterAgent"]
    ) -> Optional["CharacterAgent"]:
        if self.traits.playfulness < 0.4:
            return None
        best: Optional["CharacterAgent"] = None
        best_score = 0.0
        for o in others:
            if o is agent:
                continue
            _, inter, swapped = relationship(self.char_id, o.spec.id)
            dist = abs(o.x - agent.x)
            if dist < 0.08:
                continue
            bonus = 2.0 if (inter is not None and inter.a_chase and not swapped) else 1.0
            score = bonus / (0.2 + dist)
            if score > best_score:
                best, best_score = o, score
        return best

    def _closest_by_affinity(
        self, agent: "CharacterAgent", others: Sequence["CharacterAgent"]
    ) -> Tuple[Optional["CharacterAgent"], Optional["CharacterAgent"]]:
        friend = foe = None
        best_f = best_e = 0.0
        for o in others:
            if o is agent:
                continue
            aff = affinity(self.char_id, o.spec.id)
            closeness = 1.0 / (0.15 + abs(o.x - agent.x))
            if aff > 0 and aff * closeness > best_f:
                friend, best_f = o, aff * closeness
            if aff < 0 and -aff * closeness > best_e:
                foe, best_e = o, -aff * closeness
        return friend, foe

    # ------------------------------------------------------------ chatter
    def maybe_chatter(self, rng: random.Random) -> Optional[str]:
        """Occasionally pick an in-character line (more often for sociable, less for shy)."""
        if self.chatter_cooldown > 0.0:
            return None
        self.chatter_cooldown = rng.uniform(6.0, 14.0) * (1.4 - self.traits.sociability * 0.6)
        if rng.random() > 0.35 + self.traits.sociability * 0.5 - self.traits.shyness * 0.3:
            return None
        pool: List[str] = list(self.lines)
        if self.mood in GENERIC_LINES:
            pool += list(GENERIC_LINES[self.mood])
        return rng.choice(pool) if pool else None

    def line_for(self, kind: str, rng: random.Random) -> Optional[str]:
        lines = GENERIC_LINES.get(kind)
        return rng.choice(lines) if lines else None


def pick_interaction(a: "CharacterAgent", b: "CharacterAgent", rng: random.Random) -> Tuple[Interaction, bool]:
    """Choose what two meeting characters do; returns (interaction, swapped)."""
    _, special, swapped = relationship(a.spec.id, b.spec.id)
    if special is not None and rng.random() < 0.75:
        return special, swapped
    sociab = (a.brain.traits.sociability + b.brain.traits.sociability) * 0.5
    play = (a.brain.traits.playfulness + b.brain.traits.playfulness) * 0.5
    weights = [
        ("greet", 0.3 + sociab * 0.3),
        ("cheer", 0.2 + play * 0.2),
        ("duet", 0.15 + play * 0.3),
        ("tag", 0.1 + play * 0.3),
    ]
    total = sum(w for _, w in weights)
    r = rng.uniform(0.0, total)
    acc = 0.0
    kind = "greet"
    for k, w in weights:
        acc += w
        if r <= acc:
            kind = k
            break
    generic = {
        "greet": Interaction("greet", "wave", "wave", "heart", duration=1.6),
        "cheer": Interaction("cheer", "jump", "jump", "sparkle", duration=1.1),
        "duet": Interaction("duet", "dance", "dance", "note", duration=2.4),
        "tag": Interaction("tag", "dash", "jump", "sparkle", duration=0.9, a_flee=True),
    }[kind]
    return generic, False
