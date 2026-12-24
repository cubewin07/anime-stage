"""Character specifications, multi-action AI agents, physics, and social interactions."""

from __future__ import annotations

import json
import math
import os
import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Dict, List, Optional, Tuple

import numpy as np

from anime_stage.brain import Brain, pick_interaction
from anime_stage.engine.palette import NEUTRAL_LIGHT, Light
from anime_stage.engine.performer import MAX_STEP, Cue, Performer
from anime_stage.particles import ParticleSystem
from anime_stage.sprites import blink_seed, render_builtin_sprite, scale_rgba_to_height

if TYPE_CHECKING:
    from anime_stage.roster import CharacterDef

AFTERIMAGE_TINTS: Dict[str, Tuple[int, int, int]] = {
    "kitsune": (255, 165, 210),
    "neko": (0, 238, 255),
    "ronin": (125, 230, 255),
    "witch": (200, 155, 255),
    "mecha": (76, 255, 198),
    "slime": (96, 232, 255),
    "oni": (255, 110, 72),
    "idol": (255, 128, 206),
    "yurei": (120, 242, 224),
    "tengu": (126, 214, 152),
    "ninja": (86, 226, 212),
    "dragon": (86, 230, 152),
}

_AUTONOMOUS_ACTIONS: Tuple[Tuple[str, float], ...] = (
    ("signature", 0.24),
    ("walk", 0.20),
    ("jump", 0.16),
    ("dance", 0.14),
    ("dash", 0.12),
    ("idle", 0.08),
    ("sleep", 0.06),
)


def get_config_dir() -> Path:
    """Return config directory, respecting ANIME_STAGE_CONFIG_DIR override."""
    override = os.environ.get("ANIME_STAGE_CONFIG_DIR")
    if override:
        return Path(override).expanduser()
    return Path("~/.config/anime-stage").expanduser()


def get_custom_dir() -> Path:
    """Return directory storing custom imported anime characters."""
    return get_config_dir() / "custom"


def emit_character_vfx(
    char_id: str,
    x: float,
    y: float,
    facing: int,
    particles: Optional[ParticleSystem],
    burst: bool = False,
) -> None:
    """Emit character-themed particles at normalized (x, y)."""
    if particles is None:
        return
    if char_id == "kitsune":
        particles.emit_foxfire(x, y, burst=burst)
    elif char_id == "neko":
        particles.emit_neon_beat(x, y, burst=burst)
    elif char_id == "ronin":
        particles.emit_lightning_slash(x, y, facing=facing, burst=burst)
    elif char_id == "witch":
        particles.emit_star_spell(x, y, burst=burst)
    elif char_id == "mecha":
        particles.emit_thruster(x, y, facing=facing, burst=burst)
    elif char_id == "slime":
        particles.emit_slime_splash(x, y, burst=burst)
    elif char_id == "oni":
        particles.emit_taiko_rings(x, y, burst=burst)
    elif char_id == "idol":
        particles.emit_idol_spotlight(x, y, burst=burst)
    elif char_id == "yurei":
        particles.emit_hitodama_wisps(x, y, burst=burst)
    elif char_id == "tengu":
        particles.emit_tengu_feathers(x, y, facing=facing, burst=burst)
    elif char_id == "ninja":
        particles.emit_ninja_smoke(x, y, burst=burst)
    elif char_id == "dragon":
        particles.emit_bubble_fire(x, y, facing=facing, burst=burst)
    else:
        particles.emit_social_burst(x, y, "sparkle")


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
        action: str = "idle",
        action_progress: float = 0.0,
        squash_x: float = 1.0,
        squash_y: float = 1.0,
        expression: Optional[str] = None,
        light: Optional[Light] = None,
        air: Optional[float] = None,
        landed: bool = False,
        talk: bool = False,
        live: Optional[Performer] = None,
    ) -> np.ndarray:
        """Render character as an RGBA sprite `target_h` pixels tall.

        `live` is the performer that has been following an agent; without one the sprite
        shows the given moment of the action by itself.
        """
        if live is not None:
            return live.render(target_h, t, expression, talk, (squash_x, squash_y), light or NEUTRAL_LIGHT)
        if self.kind == "builtin":
            return render_builtin_sprite(
                self.id,
                target_h=target_h,
                t=t,
                walking=walking,
                special=special,
                facing=facing,
                action=action,
                action_progress=action_progress,
                squash_x=squash_x,
                squash_y=squash_y,
                expression=expression,
                light=light or NEUTRAL_LIGHT,
                air=air,
                landed=landed,
                talk=talk,
            )
        frame = self.sample_custom_frame(t)
        return scale_rgba_to_height(
            frame,
            target_h=target_h,
            flip_x=(facing < 0),
            squash_x=squash_x,
            squash_y=squash_y,
        )


def roster_def(char_id: str) -> Optional["CharacterDef"]:
    from anime_stage import roster

    return roster.get(char_id)


def _builtin_specs() -> List[CharacterSpec]:
    from anime_stage import roster

    return [
        CharacterSpec(id=d.id, name=d.name, tagline=d.tagline, default_scene=d.home_scene)
        for d in roster.all_defs()
    ]


BUILTIN_SPECS: List[CharacterSpec] = _builtin_specs()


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


CALM_TICK = 0.5  # buddies count time in half seconds: bubbles, petting, hatching

# Movement. Speeds are in widths/heights of the stage per second.
WIND_UP = 0.12  # seconds of crouching before the feet leave the ground
GRAVITY_UP, GRAVITY_TOP, GRAVITY_DOWN = 2.0, 1.25, 3.1  # slow over the top, heavy on the way down
HANG_SPEED = 0.17  # what counts as "over the top"
WALK_ACCEL, DASH_ACCEL, BRAKE, AIR_ACCEL = 0.8, 3.6, 1.6, 0.4
ELBOW_ROOM = 38.0  # units of the figure between its middle and the edge of the stage
SPRING_W, SPRING_D = 2.0 * math.pi * 3.4, 0.30  # squash and stretch: stiffness, damping
LEVITATORS = ("witch", "mecha", "tengu", "yurei")
_ONE_SHOT = ("jump", "high_five")


@dataclass
class CharacterAgent:
    """Live animated state, physics, and multi-action AI for a character."""

    spec: CharacterSpec
    x: float
    depth: float
    facing: int = 1
    vx: float = 0.0  # where the character wants to go
    vel: float = 0.0  # how fast it really moves: it has to get going and to brake
    walking: bool = False
    state_timer: float = 2.0
    phase: float = 0.0
    special_timer: float = 0.0
    emote: Optional[str] = None
    emote_timer: float = 0.0
    emote_cooldown: float = 0.0
    action: str = "idle"
    action_time: float = 0.0
    action_duration: float = 2.0
    y_offset: float = 0.0
    vy: float = 0.0
    squash_x: float = 1.0
    squash_y: float = 1.0
    launch: Optional[float] = None  # speed a jump will take off with, while winding up
    landed: Optional[float] = None  # seconds since a jump touched down
    # (x, height, facing, alpha, what it looked like)
    afterimages: List[Tuple[float, float, int, float, Optional[np.ndarray]]] = field(default_factory=list)
    emit_accum: float = 0.0
    ground_y_norm: float = 0.85
    brain: Optional[Brain] = None
    chatter: Optional[str] = None
    chatter_timer: float = 0.0
    face_override: Optional[str] = None
    face_timer: float = 0.0
    others: List["CharacterAgent"] = field(default_factory=list, repr=False, compare=False)
    bubble_px: Optional[Tuple[int, int]] = None
    standing_action: Optional[str] = None  # repeated instead of choosing an action (companion mode)
    muted: bool = False  # no idle chatter
    home_depth: Optional[float] = None  # where to return after standing at the front
    calm: bool = False  # buddy feel: stays in place and mostly rests
    talking: bool = False  # lips move for a speech bubble that is shown elsewhere
    egg: Optional[float] = None  # hatching progress 0..1 while still in the egg
    # Where the character and its panel are on the canvas (x0, y0, x1, y1), set when drawn.
    sprite_box: Optional[Tuple[int, int, int, int]] = None
    region_box: Optional[Tuple[int, int, int, int]] = None
    # Width and height of the stage measured in the figure's own units (it is ~100 tall).
    span: float = 300.0
    rise: float = 180.0
    last_sprite: Optional[np.ndarray] = field(default=None, repr=False, compare=False)

    def __post_init__(self) -> None:
        if self.brain is None:
            self.brain = Brain.for_character(self.spec.id)
        self._take = 0  # counts actions, so that the performer notices a new one
        self._due = 0.0  # time the performer has not caught up with yet
        self._squash_v = [0.0, 0.0]
        self._ghost_accum = 0.0
        self._lips = 0.0  # seconds the lips still move for the current line
        self._climb = 0.0  # real vertical speed
        self._performer: Optional[Performer] = None

    @property
    def face(self) -> Optional[str]:
        """Expression to render: interaction face > mood face (only for neutral actions)."""
        if self.face_override and self.face_timer > 0.0:
            return self.face_override
        if self.action in ("idle", "walk") and self.brain is not None:
            return self.brain.face
        return None

    @property
    def air(self) -> Optional[float]:
        """Vertical velocity in -1..1 while off the ground (drives jump poses), else None."""
        if self.y_offset <= 0.004:
            return None
        return max(-1.0, min(1.0, self.vy / 0.62))

    @property
    def lips(self) -> bool:
        """Whether the character is talking right now."""
        return self.talking or (self.chatter is not None and self._lips > 0.0)

    # ------------------------------------------------------------ the body on screen
    @property
    def performer(self) -> Optional[Performer]:
        """The simulated body of a built-in character (imported clips have none)."""
        if self._performer is None and self.spec.kind == "builtin":
            defn = roster_def(self.spec.id)
            if defn is not None:
                self._performer = Performer(defn.character(), blink_seed(defn.id))
        return self._performer

    def fit_stage(self, span: float, rise: float) -> None:
        """Tell the character how large the stage is, in its own units. Keeps its pace."""
        k = self.span / max(1.0, span)
        if abs(k - 1.0) > 0.01:
            self.vx *= k
            self.vel *= k
        self.span, self.rise = max(1.0, span), max(1.0, rise)

    def perform(self) -> Optional[Performer]:
        """Let the body catch up with everything that happened since it was last drawn."""
        body = self.performer
        if body is None:
            return None
        jumping = self.action == "jump"
        wind_up = 0.14 * min(1.0, self.action_time / WIND_UP) if self.launch is not None else self.action_progress
        cue = Cue(
            action=self.action, start=float(self._take), progress=wind_up, facing=self.facing, vx=self.vel * self.span,
            vy=self._climb * self.rise, air=self.air if jumping else None, landed=self.landed if jumping else None,
        )
        due, self._due = self._due, 0.0
        if due > 4.0 * MAX_STEP:
            body.advance(due, cue)
        else:
            n = max(1, math.ceil(due / MAX_STEP - 1e-6))
            for _ in range(n):
                body.advance(due / n, cue)
        return body

    def pace(self, action: str) -> float:
        """The speed at which the feet of a walk or run do not slide, in stage widths per second."""
        body = self.performer
        m = body.character.motions.get(action) if body is not None else None
        return (m.speed if m is not None and m.speed > 0.0 else 45.0 if action == "walk" else 190.0) / self.span

    def say(self, text: str, duration: float = 2.2) -> None:
        self.chatter = text
        self.chatter_timer = duration
        self._lips = min(duration, 0.5 + 0.06 * len(text))

    @classmethod
    def create_group(
        cls,
        specs: List[CharacterSpec],
        rng: Optional[random.Random] = None,
        confined: bool = False,
        calm: bool = False,
    ) -> List["CharacterAgent"]:
        """Spawn evenly spread agents with varied initial actions & staggered phases.

        Calm agents are buddies: they face the middle, rest, and stay where they are.
        """
        rng = rng or random.Random(42)
        n = max(1, len(specs))
        if calm:
            buddies = []
            for idx, spec in enumerate(specs):
                x = 0.5 if confined else max(0.10, min(0.90, (idx + 0.5) / n))
                buddy = cls(
                    spec=spec, x=x, depth=0.5 if confined else 0.35 + (idx % 3) * 0.25,
                    facing=1 if x < 0.5 else -1, phase=idx * 0.85, calm=True,
                )
                buddy.set_action("idle", duration=rng.uniform(4.0, 12.0), rng=rng)
                buddies.append(buddy)
            return buddies
        span = min(0.84, 0.28 * (n - 1))
        starter_actions = ("signature", "dance", "walk", "jump", "wave", "idle")
        agents: List[CharacterAgent] = []
        for idx, spec in enumerate(specs):
            base_x = 0.5 if (confined or n == 1) else (0.5 - span * 0.5 + span * (idx / (n - 1)))
            depth = 0.5 if confined else (0.38 if idx % 2 == 0 else 0.80)
            facing = 1 if idx % 2 == 0 else -1
            agent = cls(
                spec=spec,
                x=max(0.08, min(0.92, base_x)),
                depth=depth,
                facing=facing,
                phase=idx * 0.85,
            )
            init_act = starter_actions[idx % len(starter_actions)]
            agent.set_action(init_act, duration=rng.uniform(1.6, 2.8), rng=rng)
            agents.append(agent)
        return agents

    @property
    def action_progress(self) -> float:
        return min(1.0, max(0.0, self.action_time / max(0.01, self.action_duration)))

    def _ground_y_for_vfx(self) -> float:
        return self.ground_y_norm - self.y_offset

    def set_action(
        self,
        action: str,
        duration: float = 2.0,
        rng: Optional[random.Random] = None,
        particles: Optional[ParticleSystem] = None,
        heading: Optional[int] = None,
    ) -> None:
        """Transition into an action with appropriate velocity, squash, and initial VFX.

        `heading` (1 or -1) is where to walk or dash; by default the character decides.
        """
        rng = rng or random.Random()
        if action != self.action or action in _ONE_SHOT:
            self._take += 1
        self.action = action
        self.launch = self.landed = None
        self.action_time = 0.0
        self.action_duration = max(0.5, duration)
        self.state_timer = self.action_duration
        self.emit_accum = 0.0
        self.walking = action == "walk"

        if heading is not None:
            self.facing = heading
        if action == "walk":
            if heading is not None:
                pass
            elif self.x < 0.18:
                self.facing = 1
            elif self.x > 0.82:
                self.facing = -1
            elif rng.random() < 0.45:
                self.facing *= -1
            speed = self.brain.speed if self.brain is not None else 1.0
            self.vx = self.facing * min(0.30, self.pace("walk") * rng.uniform(0.80, 1.05) * speed)
        elif action == "jump":
            if self.y_offset <= 0.01:
                self.launch = rng.uniform(0.66, 0.78)
                if particles is not None:
                    particles.emit_dust(self.x, self.ground_y_norm, count=5)
            self.vx = self.facing * rng.uniform(0.04, 0.09)
        elif action == "dash":
            if heading is not None:
                pass
            elif self.x < 0.25:
                self.facing = 1
            elif self.x > 0.75:
                self.facing = -1
            self.vx = self.facing * min(0.62, self.pace("dash") * rng.uniform(0.72, 0.88))
            if particles is not None:
                particles.emit_dust(self.x, self.ground_y_norm, count=6)
        elif action == "signature":
            if self.spec.id in ("ronin", "ninja"):
                self.vx = self.facing * 0.10
            elif self.spec.id in LEVITATORS:
                self.vy = 0.38
                self.vx = self.facing * 0.03
            else:
                self.vx = 0.0
            emit_character_vfx(self.spec.id, self.x, self._ground_y_for_vfx(), self.facing, particles, burst=True)
        elif action == "special":
            self.special_timer = max(self.special_timer, duration)
            self.vy = max(self.vy, 0.44)
            self.vx = 0.0
            emit_character_vfx(self.spec.id, self.x, self._ground_y_for_vfx(), self.facing, particles, burst=True)
        elif action == "dance":
            self.vx = 0.0
            if particles is not None:
                particles.emit_social_burst(self.x, self._ground_y_for_vfx(), "note")
        else:
            # idle, wave, sleep
            self.vx = 0.0
        if self.calm:
            self.vx = 0.0

    def trigger_special(
        self, duration: float = 1.6, particles: Optional[ParticleSystem] = None
    ) -> None:
        self.special_timer = duration
        self.set_action("special", duration=duration, particles=particles)

    def _pick_next_action(self, rng: random.Random) -> Tuple[str, float]:
        assert self.brain is not None
        if self.standing_action is not None:
            return self.standing_action, 3.0
        if self.calm:
            if self.brain.mood == "sleepy" and self.action != "sleep" and rng.random() < 0.4:
                return "sleep", rng.uniform(10.0, 25.0)
            if self.action == "idle" and rng.random() < 0.6:
                return "quirk", rng.uniform(1.8, 3.0)
            return "idle", rng.uniform(5.0, 14.0)
        return self.brain.choose(self, self.others, rng)

    def step(
        self,
        dt: float,
        rng: random.Random,
        particles: Optional[ParticleSystem] = None,
        min_x: float = 0.08,
        max_x: float = 0.92,
    ) -> None:
        """Advance multi-action AI, jump/dash physics, afterimages, and particle emitters."""
        if dt <= 0.0:
            return

        self.special_timer = max(0.0, self.special_timer - dt)
        self.emote_timer = max(0.0, self.emote_timer - dt)
        if self.emote_timer <= 0.0:
            self.emote = None
        self.emote_cooldown = max(0.0, self.emote_cooldown - dt)
        self.face_timer = max(0.0, self.face_timer - dt)
        self.chatter_timer = max(0.0, self.chatter_timer - dt)
        self._lips = max(0.0, self._lips - dt)
        if self.chatter_timer <= 0.0:
            self.chatter = None
        if self.brain is not None:
            if self.calm:
                self.brain.settle(dt)
            else:
                self.brain.tick(dt, self.action)
            if self.calm:
                pass  # what buddies say is up to the BuddySession
            elif self.chatter is None and self.action not in ("sleep",) and not self.muted:
                line = self.brain.maybe_chatter(rng)
                if line:
                    self.say(line)
            # Arrive at a friend we were walking toward.
            tx = self.brain.target_x
            if tx is not None and self.action == "walk" and abs(self.x - tx) < 0.09:
                self.brain.target_x = None
                self.set_action("idle", duration=rng.uniform(1.0, 1.8), rng=rng)

        self._spring_back(dt)
        self.afterimages = [(gx, gy, gf, ga - dt * 1.9, look) for gx, gy, gf, ga, look in self.afterimages if ga - dt * 1.9 > 0.05]

        self._due += dt
        self.action_time += dt
        self.state_timer -= dt
        if self.state_timer <= 0.0 and self.y_offset <= 0.02:
            next_act, next_dur = self._pick_next_action(rng)
            heading = self.brain.heading if self.brain is not None and self.standing_action is None else None
            self.set_action(next_act, duration=next_dur, rng=rng, particles=particles, heading=heading)

        self._move(dt, min_x, max_x)
        self._fly(dt, particles)

        # Record afterimages & emit periodic action VFX.
        self.emit_accum += dt
        should_trail = (
            self.action == "dash"
            or self.action == "special"
            or (self.action == "signature" and self.spec.id in ("ronin", "mecha", "ninja", "tengu"))
        )
        self._ghost_accum += dt
        if should_trail and self._ghost_accum >= 0.055:
            self._ghost_accum = 0.0
            self.afterimages.append((self.x, self.y_offset, self.facing, 0.42, self.last_sprite))
            if len(self.afterimages) > 4:
                self.afterimages.pop(0)

        if particles is not None:
            ps = self.brain.particle_interval_scale if self.brain is not None else 1.0
            if self.action in ("signature", "special") and self.emit_accum >= 0.16 * ps:
                self.emit_accum = 0.0
                emit_character_vfx(self.spec.id, self.x, self._ground_y_for_vfx(), self.facing, particles, burst=False)
            elif self.action == "dance" and self.emit_accum >= 0.34 * ps:
                self.emit_accum = 0.0
                particles.emit_social_burst(self.x, self._ground_y_for_vfx(), "note")
            elif self.action == "sleep" and self.emit_accum >= 0.65 * ps:
                self.emit_accum = 0.0
                particles.emit_zzz(self.x, self._ground_y_for_vfx())
            elif should_trail and self.emit_accum >= 0.12 * ps:
                self.emit_accum = 0.0
                if self.spec.id == "mecha":
                    particles.emit_thruster(self.x, self._ground_y_for_vfx(), self.facing, burst=False)
                else:
                    particles.emit_dust(self.x, self.ground_y_norm, count=2)
            elif abs(self.vel) > 0.12 and abs(self.vx) < 0.05 and self.y_offset <= 0.0 and self.emit_accum >= 0.07:
                self.emit_accum = 0.0  # skidding to a halt
                particles.emit_dust(self.x, self.ground_y_norm, count=2)

    # ------------------------------------------------------------ physics
    def _spring_back(self, dt: float) -> None:
        """Squash and stretch swing back to normal, overshooting a little."""
        n = max(1, math.ceil(dt / 0.012))
        h = dt / n
        x, y = self.squash_x - 1.0, self.squash_y - 1.0
        vx, vy = self._squash_v
        for _ in range(n):
            vx += (-SPRING_W * SPRING_W * x - 2.0 * SPRING_D * SPRING_W * vx) * h
            vy += (-SPRING_W * SPRING_W * y - 2.0 * SPRING_D * SPRING_W * vy) * h
            x += vx * h
            y += vy * h
        self.squash_x, self.squash_y = 1.0 + x, 1.0 + y
        self._squash_v = [vx, vy]

    def squash(self, x: float, y: float) -> None:
        """Press the figure flat or pull it long; it springs back by itself."""
        self.squash_x, self.squash_y = x, y
        self._squash_v = [0.0, 0.0]

    def _move(self, dt: float, min_x: float, max_x: float) -> None:
        """Run up, brake, and turn around in time before the edge of the stage."""
        if abs(self.vx) < 1e-4 and abs(self.vel) < 1e-4:
            self.vel = 0.0
            return
        brake = self.vel * abs(self.vel) / (2.0 * BRAKE)  # how far it would still slide
        room = min(0.16, ELBOW_ROOM / self.span)  # large figures turn around earlier
        if self.vx > 0.0 and self.x + brake >= min(max_x, 1.0 - room):
            self.facing, self.vx = -1, -self.vx
        elif self.vx < 0.0 and self.x + brake <= max(min_x, room):
            self.facing, self.vx = 1, -self.vx
        if self.y_offset > 0.0:
            rate = AIR_ACCEL
        elif self.vel * self.vx < 0.0 or abs(self.vx) < abs(self.vel):
            rate = BRAKE
        else:
            rate = DASH_ACCEL if self.action in ("dash", "signature") else WALK_ACCEL
        self.vel += max(-rate * dt, min(rate * dt, self.vx - self.vel))
        self.x += self.vel * dt
        if not min_x <= self.x <= max_x:
            self.x = max(min_x, min(max_x, self.x))
            self.vel = 0.0

    def _fly(self, dt: float, particles: Optional[ParticleSystem]) -> None:
        """Take off, hang over the top for a moment, come down fast, land heavily."""
        before = self.y_offset
        if self.landed is not None:
            self.landed += dt
        if self.launch is not None and self.action_time >= WIND_UP:
            self.vy, self.launch = self.launch, None
            self.vel = self.vx  # the push of the legs also carries it forward
            self.squash(0.93, 1.08)
        levitating = (
            self.spec.id in LEVITATORS
            and self.action in ("signature", "special")
            and self.action_time < self.action_duration * 0.8
        )
        if levitating:
            target_h = 0.12 + math.sin(self.action_time * 4.5) * 0.02
            self.y_offset += (target_h - self.y_offset) * min(1.0, dt * 5.0)
            self.vy = 0.0
        elif self.y_offset > 0.0 or self.vy > 0.0:
            n = max(1, math.ceil(dt / 0.02))
            h = dt / n
            for _ in range(n):
                g = GRAVITY_TOP if abs(self.vy) < HANG_SPEED else GRAVITY_UP if self.vy > 0.0 else GRAVITY_DOWN
                self.vy -= g * h
                self.y_offset += self.vy * h
                if self.y_offset <= 0.0:
                    self._touch_down(particles)
                    break
        self._climb = (self.y_offset - before) / dt

    def _touch_down(self, particles: Optional[ParticleSystem]) -> None:
        hard = min(1.0, -self.vy / 0.8)
        self.y_offset = self.vy = 0.0
        self.landed = 0.0
        self.squash(1.0 + 0.12 * hard, 1.0 - 0.12 * hard)
        if particles is not None:
            particles.emit_dust(self.x, self.ground_y_norm, count=3 + int(5 * hard))


def update_agent_interactions(
    agents: List[CharacterAgent],
    dt: float,
    rng: random.Random,
    particles: Optional[ParticleSystem] = None,
    min_x: float = 0.08,
    max_x: float = 0.92,
) -> None:
    """Update all agents and trigger paired social interactions when characters meet."""
    for agent in agents:
        agent.others = agents
        agent.step(dt, rng, particles=particles, min_x=min_x, max_x=max_x)

    if len(agents) < 2:
        return

    for i in range(len(agents)):
        for j in range(i + 1, len(agents)):
            a, b = agents[i], agents[j]
            if (
                abs(a.x - b.x) < 0.10
                and a.emote_cooldown <= 0.0
                and b.emote_cooldown <= 0.0
                and a.special_timer <= 0.0
                and b.special_timer <= 0.0
                and a.y_offset <= 0.02
                and b.y_offset <= 0.02
            ):
                # Face each other for a moment of interaction.
                a.facing = 1 if b.x >= a.x else -1
                b.facing = -a.facing
                inter, swapped = pick_interaction(a, b, rng)
                first, second = (b, a) if swapped else (a, b)
                emote = inter.emote
                for who, act, flee, chase, face, lines in (
                    (first, inter.a_action, inter.a_flee, inter.a_chase, inter.a_face, inter.a_line),
                    (second, inter.b_action, inter.b_flee, False, inter.b_face, inter.b_line),
                ):
                    other = second if who is first else first
                    toward = 1 if other.x >= who.x else -1
                    who.facing = -toward if flee else toward
                    if flee and act == "walk":
                        who.set_action("dash", duration=inter.duration * 0.6, rng=rng, particles=particles)
                    else:
                        who.set_action(act, duration=inter.duration, rng=rng, particles=particles)
                    if chase:
                        who.facing = toward
                        who.vx = abs(who.vx) * toward
                    if face:
                        who.face_override = face
                        who.face_timer = inter.duration
                    line = rng.choice(lines) if lines else who.brain.line_for(inter.kind, rng) if who.brain else None
                    if line and rng.random() < 0.8:
                        who.say(line, duration=min(2.6, inter.duration + 0.6))
                    if who.brain is not None:
                        who.brain.needs.social = max(0.0, who.brain.needs.social - 0.35)

                a.emote = emote
                b.emote = emote
                a.emote_timer = 1.6
                b.emote_timer = 1.6
                a.emote_cooldown = 5.5
                b.emote_cooldown = 5.5
                if particles is not None:
                    mid_x = (a.x + b.x) * 0.5
                    particles.emit_social_burst(mid_x, a.ground_y_norm, emote)
