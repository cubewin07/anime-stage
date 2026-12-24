"""Continuous skeletal poses (joint angles in radians) and smooth blending between them.

Conventions (the figure faces screen-right; sprites are mirrored for the other direction):

* limb angles are measured from "hanging straight down", positive swinging toward +x
* ``arm = (shoulder, elbow)``: the elbow angle is added to the shoulder angle
* ``leg = (hip, knee)``: the knee angle is subtracted, so a positive knee folds the shin back
* ``n`` = the limb nearer the camera (screen-left shoulder/hip), ``f`` = the far one

Poses only describe the body.  Hair, tails and cloth are never posed: they are simulated
(:mod:`anime_stage.engine.physics`) from how the body moves.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, fields, replace
from typing import Dict, List, Optional, Sequence, Tuple

Limb = Tuple[float, float]


@dataclass(frozen=True)
class Pose:
    turn: float = 0.42  # 0 = facing the camera, 1 = three-quarter profile
    dx: float = 0.0  # hips shifted sideways over planted feet
    dy: float = 0.0
    crouch: float = 0.0  # hips lowered over planted feet, bending the knees
    lean: float = 0.0  # whole torso, + toward the facing direction
    bend: float = 0.0  # additional curve of the upper back
    twist: float = 0.0  # shoulders rotated against the hips, + brings the near one forward
    shrug: float = 0.0  # both shoulders raised
    breath: float = 0.0  # -1 exhale .. +1 inhale
    head_tilt: float = 0.0
    head_dx: float = 0.0
    head_dy: float = 0.0
    look: float = 0.0  # gaze shift, -1 .. 1
    arm_n: Limb = (-0.20, 0.30)
    arm_f: Limb = (0.16, 0.26)
    leg_n: Limb = (-0.12, 0.04)
    leg_f: Limb = (0.16, 0.06)
    foot_n: float = 0.0  # extra pitch, + lifts the toes
    foot_f: float = 0.0
    arm_n_front: bool = True
    arm_f_front: bool = False
    airborne: bool = False  # not held by the ground (jumps, levitation)
    lift: float = 0.0  # extra height while airborne / floating
    squash: float = 0.0  # -1 squashed .. +1 stretched (whole figure)
    expression: Optional[str] = None
    prop_n: Optional[str] = None  # item held in the near hand
    prop_f: Optional[str] = None
    x: Dict[str, float] = field(default_factory=dict)  # character-specific channels

    def but(self, **changes: object) -> "Pose":
        return replace(self, **changes)  # type: ignore[arg-type]

    def plus(self, **channels: float) -> "Pose":
        """The same pose with some character-specific channels added."""
        return replace(self, x={**self.x, **channels})

    def ch(self, name: str, default: float = 0.0) -> float:
        return self.x.get(name, default)


REST = Pose()

FLOATS: Tuple[str, ...] = tuple(f.name for f in fields(Pose) if f.type == "float")
LIMBS: Tuple[str, ...] = ("arm_n", "arm_f", "leg_n", "leg_f")
DISCRETE: Tuple[str, ...] = ("arm_n_front", "arm_f_front", "airborne", "expression", "prop_n", "prop_f")


def smooth(t: float) -> float:
    t = 0.0 if t < 0.0 else 1.0 if t > 1.0 else t
    return t * t * (3.0 - 2.0 * t)


def snap(t: float) -> float:
    """Ease that leaves fast and settles slowly: strikes, claps, landings."""
    t = 0.0 if t < 0.0 else 1.0 if t > 1.0 else t
    return 1.0 - (1.0 - t) ** 3


def rush(t: float) -> float:
    """Ease that starts slowly and arrives at full speed: wind-ups, falls."""
    t = 0.0 if t < 0.0 else 1.0 if t > 1.0 else t
    return t * t * t


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def mix(a: Pose, b: Pose, t: float) -> Pose:
    """Blend two poses; discrete fields snap at the midpoint."""
    if t <= 0.0:
        return a
    if t >= 1.0:
        return b
    data: Dict[str, object] = {name: lerp(getattr(a, name), getattr(b, name), t) for name in FLOATS}
    for name in LIMBS:
        la, lb = getattr(a, name), getattr(b, name)
        data[name] = (lerp(la[0], lb[0], t), lerp(la[1], lb[1], t))
    late = b if t >= 0.5 else a
    keys = set(a.x) | set(b.x)
    data["x"] = {k: lerp(a.x.get(k, 0.0), b.x.get(k, 0.0), t) for k in keys}
    for name in DISCRETE:
        data[name] = getattr(late, name)
    return Pose(**data)  # type: ignore[arg-type]


Key = Tuple  # (phase, pose) or (phase, pose, ease into it)


def keyed(p: float, keys: Sequence[Key], loop: bool = False) -> Pose:
    """Sample eased keyframes at position p (0..1). With loop=True the last key eases to the first.

    A key may carry its own ease function, which shapes the move *into* that key.
    """
    if not keys:
        return REST
    if loop:
        p %= 1.0
        first = keys[0]
        keys = list(keys) + [(first[0] + 1.0, *first[1:])]
        if p < keys[0][0]:
            p += 1.0
    if p <= keys[0][0]:
        return keys[0][1]
    for ka, kb in zip(keys, keys[1:]):
        if p <= kb[0]:
            ease = kb[2] if len(kb) > 2 else smooth
            return mix(ka[1], kb[1], ease((p - ka[0]) / max(1e-6, kb[0] - ka[0])))
    return keys[-1][1]


def wave(p: float, offset: float = 0.0) -> float:
    """sin over one cycle of phase p (0..1)."""
    return math.sin((p + offset) * 2.0 * math.pi)


# ------------------------------------------------------------------------- pose arithmetic
def values(pose: Pose) -> List[float]:
    """The continuous part of a pose as a flat list (without character channels)."""
    out = [getattr(pose, name) for name in FLOATS]
    for name in LIMBS:
        out.extend(getattr(pose, name))
    return out


def offset(pose: Pose, delta: Sequence[float], channels: Dict[str, float]) -> Pose:
    """`pose` with a flat list from :func:`values` and channel offsets added."""
    n = len(FLOATS)
    data: Dict[str, object] = {name: getattr(pose, name) + d for name, d in zip(FLOATS, delta)}
    for i, name in enumerate(LIMBS):
        a = getattr(pose, name)
        data[name] = (a[0] + delta[n + 2 * i], a[1] + delta[n + 2 * i + 1])
    if channels:
        data["x"] = {k: pose.x.get(k, 0.0) + channels.get(k, 0.0) for k in set(pose.x) | set(channels)}
    return replace(pose, **data)  # type: ignore[arg-type]
