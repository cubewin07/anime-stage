"""Keyframed pose clips, clip sampling, and spring-driven secondary motion."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, Mapping, Optional, Sequence, Tuple


@dataclass(frozen=True)
class Key:
    """One bone's override inside one clip frame."""

    dx: int = 0
    dy: int = 0
    v: Optional[str] = None  # part variant name (resolved via the character's style)
    flip: Optional[bool] = None
    z: Optional[int] = None
    hide: bool = False


Frame = Mapping[str, Key]


def K(dx: int = 0, dy: int = 0, v: Optional[str] = None, flip: Optional[bool] = None,
      z: Optional[int] = None, hide: bool = False) -> Key:
    return Key(dx=dx, dy=dy, v=v, flip=flip, z=z, hide=hide)


@dataclass(frozen=True)
class Clip:
    """A sequence of frames.

    Looping clips are sampled by time at `fps`. Non-looping clips (`loop=False`) are sampled
    by action progress 0..1 so they stretch to the action's duration (jumps, slashes).
    `expression` is the default face while this clip plays (agents may override by mood).
    `base` names another clip whose frame (same index, modulo) is layered underneath.
    """

    name: str
    frames: Tuple[Dict[str, Key], ...]
    fps: float = 6.0
    loop: bool = True
    expression: Optional[str] = None
    hold_last: float = 0.0  # fraction of progress spent holding the final frame

    def index(self, t: float, progress: float) -> int:
        n = len(self.frames)
        if n <= 1:
            return 0
        if self.loop:
            return int(math.floor(t * self.fps)) % n
        p = max(0.0, min(0.9999, progress))
        span = max(1e-4, 1.0 - self.hold_last)
        return min(n - 1, int(p / span * n))

    def frame(self, t: float, progress: float) -> Dict[str, Key]:
        return self.frames[self.index(t, progress)]


def clip(name: str, frames: Sequence[Dict[str, Key]], fps: float = 6.0, loop: bool = True,
         expression: Optional[str] = None, hold_last: float = 0.0) -> Clip:
    return Clip(name, tuple(dict(f) for f in frames), fps, loop, expression, hold_last)


def merge_frames(*frames: Mapping[str, Key]) -> Dict[str, Key]:
    """Later frames override earlier ones per bone (variant/flip only when set)."""
    out: Dict[str, Key] = {}
    for fr in frames:
        for bone, key in fr.items():
            prev = out.get(bone)
            if prev is None:
                out[bone] = key
            else:
                out[bone] = Key(
                    dx=prev.dx + key.dx,
                    dy=prev.dy + key.dy,
                    v=key.v if key.v is not None else prev.v,
                    flip=key.flip if key.flip is not None else prev.flip,
                    z=key.z if key.z is not None else prev.z,
                    hide=key.hide or prev.hide,
                )
    return out


@dataclass
class Spring:
    """Critically-damped-ish 1D spring for hair, tails, capes and scarves."""

    value: float = 0.0
    velocity: float = 0.0
    stiffness: float = 55.0
    damping: float = 9.0

    def step(self, target: float, dt: float) -> float:
        if dt <= 0.0:
            return self.value
        # Sub-step for stability at low frame rates.
        steps = max(1, int(math.ceil(dt / (1.0 / 120.0))))
        h = dt / steps
        for _ in range(steps):
            accel = (target - self.value) * self.stiffness - self.velocity * self.damping
            self.velocity += accel * h
            self.value += self.velocity * h
        return self.value


@dataclass
class SecondaryMotion:
    """Per-agent spring state that turns body motion into integer sway for soft parts."""

    sway: Spring = field(default_factory=lambda: Spring(stiffness=38.0, damping=6.5))
    bounce: Spring = field(default_factory=lambda: Spring(stiffness=70.0, damping=8.0))

    def step(self, dt: float, vx: float, vy: float, t: float, wind: float = 0.0) -> None:
        # Hair trails opposite to horizontal motion; idle breeze keeps it alive.
        breeze = math.sin(t * 1.7) * 0.35 + math.sin(t * 0.63 + 1.3) * 0.25 + wind
        self.sway.step(-vx * 22.0 + breeze, dt)
        self.bounce.step(-vy * 3.5, dt)

    def sway_px(self) -> int:
        return int(max(-2, min(2, round(self.sway.value))))

    def bounce_px(self) -> int:
        return int(max(-2, min(2, round(self.bounce.value))))
