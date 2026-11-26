"""Character specifications, runtime agents, and registry (built-in + custom clips)."""

from __future__ import annotations

import json
import os
import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np

from anime_stage.sprites import render_builtin_sprite, scale_rgba_to_height


def get_config_dir() -> Path:
    """Return config directory, respecting ANIME_STAGE_CONFIG_DIR override."""
    override = os.environ.get("ANIME_STAGE_CONFIG_DIR")
    if override:
        return Path(override).expanduser()
    return Path("~/.config/anime-stage").expanduser()


def get_custom_dir() -> Path:
    """Return directory storing custom imported anime characters."""
    return get_config_dir() / "custom"


@dataclass
class CharacterSpec:
    """Definition of an animated built-in or custom imported character."""

    id: str
    name: str
    tagline: str
    default_scene: str = "sakura"
    kind: str = "builtin"
    frames_path: Optional[Path] = None
    _cached_frames: Optional[np.ndarray] = field(default=None, repr=False, compare=False)
    _cached_durations: Optional[np.ndarray] = field(default=None, repr=False, compare=False)

    def load_custom_frames(self) -> Tuple[np.ndarray, np.ndarray]:
        """Lazily load and cache RGBA frames and frame durations from frames.npz."""
        if self._cached_frames is not None and self._cached_durations is not None:
            return self._cached_frames, self._cached_durations
        if self.frames_path is None or not self.frames_path.exists():
            raise FileNotFoundError(f"Missing custom frames archive for {self.id}")
        with np.load(self.frames_path) as data:
            frames = data["frames"].astype(np.uint8)
            durations = data["durations"].astype(np.float32)
        self._cached_frames = frames
        self._cached_durations = durations
        return frames, durations

    def sample_custom_frame(self, t: float) -> np.ndarray:
        """Select the custom RGBA frame corresponding to elapsed time t."""
        frames, durations = self.load_custom_frames()
        if len(frames) == 1:
            return frames[0]
        total = float(np.sum(durations))
        if total <= 1e-4:
            idx = int(t * 12.0) % len(frames)
            return frames[idx]
        pos = t % total
        acc = 0.0
        for idx, dur in enumerate(durations):
            acc += float(dur)
            if pos < acc:
                return frames[idx]
        return frames[-1]

    def render_sprite(
        self,
        target_h: int,
        t: float,
        walking: bool = False,
        special: float = 0.0,
        facing: int = 1,
    ) -> np.ndarray:
        """Render character as an RGBA sprite scaled to target_h."""
        if self.kind == "builtin":
            return render_builtin_sprite(
                self.id,
                target_h=target_h,
                t=t,
                walking=walking,
                special=special,
                facing=facing,
            )
        frame = self.sample_custom_frame(t)
        return scale_rgba_to_height(frame, target_h=target_h, flip_x=(facing < 0))


BUILTIN_SPECS: List[CharacterSpec] = [
    CharacterSpec(
        id="kitsune",
        name="Sakura Kitsune",
        tagline="Shrine fox maiden with swaying tail & spirit orbs",
        default_scene="sakura",
    ),
    CharacterSpec(
        id="neko",
        name="Neko Hacker",
        tagline="Cyberpunk catgirl vibing with holographic glyphs",
        default_scene="cyber",
    ),
    CharacterSpec(
        id="ronin",
        name="Storm Ronin",
        tagline="Lightning katana swordsman with flowing crimson scarf",
        default_scene="rooftop",
    ),
    CharacterSpec(
        id="witch",
        name="Starlight Witch",
        tagline="Floating magical girl casting pastel starlight",
        default_scene="rooftop",
    ),
    CharacterSpec(
        id="mecha",
        name="Chibi Mecha",
        tagline="Armored guardian with scanning visor & thrusters",
        default_scene="cyber",
    ),
    CharacterSpec(
        id="slime",
        name="Slime & Kodama",
        tagline="Bouncy isekai slime paired with a forest spirit",
        default_scene="shrine",
    ),
]


class CharacterRegistry:
    """Registry of built-in anime characters plus user-imported custom clips."""

    def __init__(self) -> None:
        self._specs: Dict[str, CharacterSpec] = {}
        self.reload()

    def reload(self) -> None:
        """Reload built-in and custom characters from disk."""
        self._specs = {spec.id: spec for spec in BUILTIN_SPECS}
        custom_root = get_custom_dir()
        if custom_root.is_dir():
            for manifest in sorted(custom_root.glob("*/manifest.json")):
                try:
                    meta = json.loads(manifest.read_text(encoding="utf-8"))
                    cid = str(meta["id"])
                    frames_path = manifest.parent / "frames.npz"
                    if not frames_path.exists():
                        continue
                    self._specs[cid] = CharacterSpec(
                        id=cid,
                        name=str(meta.get("name", cid)),
                        tagline=str(meta.get("tagline", "Custom animated clip")),
                        default_scene=str(meta.get("default_scene", "sakura")),
                        kind="custom",
                        frames_path=frames_path,
                    )
                except (OSError, ValueError, KeyError, json.JSONDecodeError):
                    continue

    def all(self) -> List[CharacterSpec]:
        return list(self._specs.values())

    def get(self, char_id: str) -> Optional[CharacterSpec]:
        return self._specs.get(char_id)

    def ids(self) -> List[str]:
        return list(self._specs.keys())

    def resolve_selection(self, ids: List[str]) -> List[CharacterSpec]:
        """Resolve requested character IDs, ignoring unknown IDs while preserving order."""
        out: List[CharacterSpec] = []
        seen: set[str] = set()
        for cid in ids:
            spec = self._specs.get(cid.strip())
            if spec is not None and spec.id not in seen:
                out.append(spec)
                seen.add(spec.id)
        return out


@dataclass
class CharacterAgent:
    """Live animated state for one character roaming on StageLayout."""

    spec: CharacterSpec
    x: float
    depth: float
    facing: int = 1
    vx: float = 0.0
    walking: bool = False
    state_timer: float = 2.0
    phase: float = 0.0
    special_timer: float = 0.0
    emote: Optional[str] = None
    emote_timer: float = 0.0
    emote_cooldown: float = 0.0

    @classmethod
    def create_group(
        cls, specs: List[CharacterSpec], rng: Optional[random.Random] = None
    ) -> List["CharacterAgent"]:
        """Spawn evenly spread agents with staggered animation phases."""
        rng = rng or random.Random(42)
        n = max(1, len(specs))
        agents: List[CharacterAgent] = []
        for idx, spec in enumerate(specs):
            base_x = (idx + 0.5) / n
            depth = 0.35 + ((idx % 3) * 0.25)
            facing = 1 if idx % 2 == 0 else -1
            agents.append(
                cls(
                    spec=spec,
                    x=max(0.10, min(0.90, base_x)),
                    depth=depth,
                    facing=facing,
                    vx=facing * rng.uniform(0.035, 0.065),
                    walking=(idx % 2 == 0),
                    state_timer=rng.uniform(1.4, 3.8),
                    phase=idx * 0.85,
                )
            )
        return agents

    def trigger_special(self, duration: float = 1.6) -> None:
        self.special_timer = duration

    def step(self, dt: float, rng: random.Random) -> None:
        """Advance autonomous walk/idle state machine and timers."""
        if dt <= 0.0:
            return
        self.special_timer = max(0.0, self.special_timer - dt)
        self.emote_timer = max(0.0, self.emote_timer - dt)
        if self.emote_timer <= 0.0:
            self.emote = None
        self.emote_cooldown = max(0.0, self.emote_cooldown - dt)

        self.state_timer -= dt
        if self.state_timer <= 0.0:
            self.walking = not self.walking
            if self.walking:
                if self.x < 0.16:
                    self.facing = 1
                elif self.x > 0.84:
                    self.facing = -1
                elif rng.random() < 0.45:
                    self.facing *= -1
                self.vx = self.facing * rng.uniform(0.038, 0.072)
                self.state_timer = rng.uniform(1.8, 3.8)
            else:
                self.vx = 0.0
                self.state_timer = rng.uniform(1.1, 2.6)

        if self.walking:
            self.x += self.vx * dt
            if self.x <= 0.08:
                self.x = 0.08
                self.facing = 1
                self.vx = abs(self.vx)
            elif self.x >= 0.92:
                self.x = 0.92
                self.facing = -1
                self.vx = -abs(self.vx)


def update_agent_interactions(agents: List[CharacterAgent], dt: float, rng: random.Random) -> None:
    """Update all agents and trigger cute emotes when two characters meet."""
    for agent in agents:
        agent.step(dt, rng)

    if len(agents) < 2:
        return
    emotes = ("heart", "note", "sparkle")
    for i in range(len(agents)):
        for j in range(i + 1, len(agents)):
            a, b = agents[i], agents[j]
            if abs(a.x - b.x) < 0.09 and a.emote_cooldown <= 0.0 and b.emote_cooldown <= 0.0:
                chosen = rng.choice(emotes)
                a.emote = chosen
                b.emote = chosen
                a.emote_timer = 1.6
                b.emote_timer = 1.6
                a.emote_cooldown = 5.0
                b.emote_cooldown = 5.0
