"""One character per repository, whose mood shows how that repository is doing.

Health shifts what a character feels and likes to do; reactions to live events from the work
companion still play on top. The rule for the texts: nudge, don't guilt-trip.
"""

from __future__ import annotations

import random
import time
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np

from anime_stage.buddy_ui import INACTIVE, NAME_COLOR, PANEL_BG, TEXT_COLOR, CellBox, CellGrid, text_plate
from anime_stage.cells import clip, text_width
from anime_stage.characters import CharacterAgent, CharacterRegistry, CharacterSpec
from anime_stage.particles import ParticleSystem
from anime_stage.repo_watch import (
    BUSY, DAY, DUSTY, PAUSED, STEADY, THRIVING, UNPUSHED, UNREADABLE,
    RepoHealth, RepoWatch, assign_characters,
)
from anime_stage.terminal import Overlay

RGB = Tuple[int, int, int]
SPARKLE_EVERY = 7.0
DUST_EVERY = 2.5
SAY_FOR = 6.0  # seconds


@dataclass(frozen=True)
class Behaviour:
    word: str
    color: RGB
    mood: Optional[str] = None
    strength: float = 1.0
    # What it does by itself: actions with weights. None leaves that to the character.
    habits: Tuple[Tuple[str, float], ...] = ()
    alone: bool = False  # does not meet others


BEHAVIOURS: Dict[str, Behaviour] = {
    THRIVING: Behaviour("thriving", (140, 230, 150), "excited", 0.9),
    BUSY: Behaviour("at work", (130, 200, 255), "focused", 1.6, (("idle", 3), ("quirk", 2), ("walk", 1)), alone=True),
    UNPUSHED: Behaviour("to push", (255, 205, 110), "focused", 0.5, (("idle", 2), ("wave", 2), ("walk", 1))),
    STEADY: Behaviour("steady", (200, 205, 225), "happy", 0.5),
    DUSTY: Behaviour("quiet", (190, 175, 215), "sleepy", 1.6, (("idle", 3), ("sleep", 3), ("stretch", 1))),
    PAUSED: Behaviour("paused", (180, 165, 235), "happy", 1.6, (("sleep", 1),), alone=True),
    UNREADABLE: Behaviour("can't read it", INACTIVE, None, 0.0, (("idle", 1),), alone=True),
}

LINES: Dict[str, Tuple[str, ...]] = {
    "commit": ("Saved!", "Nice commit!"),
    "push": ("Off it goes!", "Shipped!"),
    UNPUSHED: ("Shall we push?", "These are ready to go!"),
    DUSTY: ("Resting a little.", "I'm here when you are."),
    THRIVING: ("Good flow!",),
}


def ago(seconds: float) -> str:
    if seconds < 3600:
        return f"{max(0, int(seconds // 60))}m"
    if seconds < DAY:
        return f"{int(seconds // 3600)}h"
    return f"{int(seconds // DAY)}d"


def printable(text: str) -> str:
    """Folder and branch names go to the terminal, so no control characters."""
    return "".join(ch if ch.isprintable() else "?" for ch in text)


def strip_parts(item: RepoHealth, now: float) -> List[str]:
    """The details under a name, the most telling first."""
    s = item.signals
    if s is None:
        return []
    parts = []
    if s.unpushed:
        parts.append(f"↑{s.unpushed}")
    if s.changed:
        parts.append(f"{s.changed} changed")
    if s.behind:
        parts.append(f"↓{s.behind}")
    if s.last_commit is not None:
        parts.append(ago(now - s.last_commit))
    if s.branch and s.branch not in ("main", "master"):
        parts.append(printable(s.branch))
    return parts


class RepoStage:
    """Directs the cast of a RepoWatch. Use it as a context manager around the stage."""

    def __init__(
        self,
        watch: RepoWatch,
        registry: CharacterRegistry,
        hidden: int = 0,
        rng: Optional[random.Random] = None,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.watch = watch
        self.hidden = hidden
        ids = assign_characters(watch.repos, [s.id for s in registry.all()])
        self.specs: List[CharacterSpec] = [spec for spec in map(registry.get, ids) if spec is not None]
        self._rng = rng or random.Random()
        self._clock = clock
        n = len(self.specs)
        self._seen: List[Optional[RepoHealth]] = [None] * n
        self._said: List[Tuple[str, float]] = [("", 0.0)] * n  # text, seconds left
        self._effect_in = [self._rng.uniform(0.5, SPARKLE_EVERY) for _ in range(n)]

    def __enter__(self) -> "RepoStage":
        self.watch.__enter__()
        return self

    def __exit__(self, *exc: object) -> None:
        self.watch.__exit__(*exc)

    @property
    def status(self) -> str:
        more = f", {self.hidden} more not shown" if self.hidden else ""
        return f"{len(self.specs)}{more}"

    # ------------------------------------------------------------ behaviour
    def update(self, agents: Sequence[CharacterAgent], particles: Sequence[ParticleSystem], dt: float) -> None:
        """Let the agents (one per repository) feel how it is doing. Call once per frame."""
        for i, (agent, system, item) in enumerate(zip(agents, particles, self.watch.latest)):
            text, left = self._said[i]
            self._said[i] = (text, left - dt) if left > dt else ("", 0.0)
            if item is None:
                continue
            how = BEHAVIOURS[item.state]
            before = self._seen[i]
            self._seen[i] = item
            agent.habits = how.habits
            if before is not None and before.state != item.state:
                agent.brain.nudges.pop(BEHAVIOURS[before.state].mood or "", None)  # the old mood is over
            if how.mood is not None:
                agent.brain.nudge(how.mood, how.strength)
            if how.alone:
                agent.emote_cooldown = max(agent.emote_cooldown, 1.0)
                agent.brain.target_x = None
            if before is not None and before is not item:
                self._news(i, agent, system, before, item)
            elif not agent.repo_ready:  # new on stage, also after a change of layout
                self._settle(agent)
            self._effects(i, agent, system, item.state, dt)

    def _settle(self, agent: CharacterAgent) -> None:
        """Soon move on to what suits the new state."""
        agent.repo_ready = True
        agent.state_timer = min(agent.state_timer, self._rng.uniform(0.0, 0.8))

    def _news(
        self, i: int, agent: CharacterAgent, system: ParticleSystem, before: RepoHealth, item: RepoHealth
    ) -> None:
        if item.pushes > before.pushes or item.commits > before.commits:
            what = "push" if item.pushes > before.pushes else "commit"
            if item.state != PAUSED:
                agent.set_action("jump", duration=1.4, rng=self._rng, particles=system)
                agent.face_override, agent.face_timer = "joy", 2.0
                system.emit_social_burst(agent.x, agent.ground_y_norm, "sparkle")
                self._say(i, what)
        elif item.state != before.state:
            self._settle(agent)
            self._say(i, item.state)

    def _say(self, i: int, what: str) -> None:
        lines = LINES.get(what)
        if lines:
            self._said[i] = (self._rng.choice(lines), SAY_FOR)

    def _effects(self, i: int, agent: CharacterAgent, system: ParticleSystem, state: str, dt: float) -> None:
        if state not in (THRIVING, DUSTY):
            return
        self._effect_in[i] -= dt
        if self._effect_in[i] > 0.0:
            return
        if state == THRIVING:
            self._effect_in[i] = SPARKLE_EVERY * self._rng.uniform(0.7, 1.3)
            system.emit_social_burst(agent.x, agent.ground_y_norm - agent.y_offset, "sparkle")
        else:
            self._effect_in[i] = DUST_EVERY * self._rng.uniform(0.7, 1.3)
            system.emit_dust(agent.x, agent.ground_y_norm, count=2)

    # ------------------------------------------------------------ text
    def overlays(
        self, frame: np.ndarray, agents: Sequence[CharacterAgent], cols: int, rows: int, grid: bool
    ) -> List[Overlay]:
        """Nameplates, details and short remarks, for a frame in which the agents were just drawn."""
        px_h, px_w = frame.shape[:2]
        cells = CellGrid(cols, rows, px_w, px_h)
        out: List[Overlay] = []
        taken: List[CellBox] = []
        now = self._clock()

        def plate(text: str, center: int, row: int, region: CellBox, fg: RGB, attrs: str = "", up: bool = False) -> None:
            text = clip(f" {text} ", region.width)
            width = text_width(text)
            col = max(region.left, min(region.right - width + 1, center - width // 2))
            while True:  # on the stage, neighbours move apart instead of covering each other
                box = CellBox(col, row, col + width - 1, row)
                if not any(box.overlaps(other) for other in taken):
                    break
                row -= 1
                if row < region.top:
                    return
            taken.append(box)
            out.append(text_plate(frame, cols, rows, row, col, text, fg, PANEL_BG, attrs))

        order = sorted(range(min(len(agents), len(self.specs))), key=lambda i: agents[i].x) if not grid else range(
            min(len(agents), len(self.specs)))
        for i in order:
            agent = agents[i]
            if agent.region_box is None or agent.sprite_box is None:
                continue
            region, sprite = cells.box_to_cells(agent.region_box), cells.box_to_cells(agent.sprite_box)
            item = self.watch.latest[i]
            center = (region.left + region.right + 1) // 2 if grid else (sprite.left + sprite.right + 1) // 2
            bottom = region.bottom
            how = BEHAVIOURS[item.state] if item is not None else None
            name = printable(self.watch.repos[i].label)
            if grid and region.height >= 5:
                if item is None:
                    plate("looking…", center, bottom, region, INACTIVE)
                else:
                    parts = [how.word] + strip_parts(item, now)
                    while len(parts) > 1 and text_width(" · ".join(parts)) + 2 > region.width:
                        parts.pop()
                    plate(" · ".join(parts), center, bottom, region, how.color)
                bottom -= 1
                plate(name, center, bottom, region, TEXT_COLOR if item is not None else NAME_COLOR, "1")
            else:
                row = bottom if grid else min(region.bottom, sprite.bottom + 1)
                plate(name, center, row, region, how.color if how is not None else NAME_COLOR, "1")
            text, left = self._said[i]
            if left > 0.0 and region.height >= 8:
                plate(text, center, max(region.top, sprite.top - 1), region, TEXT_COLOR, "3")
        return out
