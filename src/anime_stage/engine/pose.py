"""Continuous skeletal poses (joint angles in radians) and smooth blending between them.

Conventions (the figure faces screen-right; sprites are mirrored for the other direction):

* limb angles are measured from "hanging straight down", positive swinging toward +x
* ``arm = (shoulder, elbow)``: the elbow angle is added to the shoulder angle
* ``leg = (hip, knee)``: the knee angle is subtracted, so a positive knee folds the shin back
* ``n`` = the limb nearer the camera (screen-left shoulder/hip), ``f`` = the far one
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, fields, replace
from typing import Dict, Optional, Sequence, Tuple

Limb = Tuple[float, float]

D = math.pi / 180.0


@dataclass(frozen=True)
class Pose:
    turn: float = 0.38  # 0 = facing the camera, 1 = three-quarter profile
    dx: float = 0.0  # hip offset
    dy: float = 0.0
    lean: float = 0.0  # torso lean, + toward the facing direction
    breath: float = 0.0  # -1 exhale .. +1 inhale
    head_tilt: float = 0.0
    head_dx: float = 0.0
    head_dy: float = 0.0
    look: float = 0.0  # gaze shift, -1 .. 1
    arm_n: Limb = (-0.16, 0.22)
    arm_f: Limb = (0.18, 0.20)
    leg_n: Limb = (-0.07, 0.0)
    leg_f: Limb = (0.09, 0.0)
    arm_n_front: bool = True
    arm_f_front: bool = False
    sway: float = 0.0  # soft parts (hair, tails, cloth) trail by this much at their tips
    bounce: float = 0.0  # vertical follow-through of soft parts
    airborne: bool = False  # skip ground snapping (jumps, levitation)
    lift: float = 0.0  # extra height while airborne / floating
    squash: float = 0.0  # -1 squashed .. +1 stretched (whole figure)
    expression: Optional[str] = None
    prop_n: Optional[str] = None  # item held in the near hand
    prop_f: Optional[str] = None
    x: Dict[str, float] = field(default_factory=dict)  # character-specific channels

    def but(self, **changes: object) -> "Pose":
        return replace(self, **changes)  # type: ignore[arg-type]

    def ch(self, name: str, default: float = 0.0) -> float:
        return self.x.get(name, default)


REST = Pose()

_FLOATS = tuple(
    f.name for f in fields(Pose) if f.type == "float"
)
_LIMBS = ("arm_n", "arm_f", "leg_n", "leg_f")


def smooth(t: float) -> float:
    t = 0.0 if t < 0.0 else 1.0 if t > 1.0 else t
    return t * t * (3.0 - 2.0 * t)


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def mix(a: Pose, b: Pose, t: float) -> Pose:
    """Blend two poses; discrete fields snap at the midpoint."""
    if t <= 0.0:
        return a
    if t >= 1.0:
        return b
    data: Dict[str, object] = {name: lerp(getattr(a, name), getattr(b, name), t) for name in _FLOATS}
    for name in _LIMBS:
        la, lb = getattr(a, name), getattr(b, name)
        data[name] = (lerp(la[0], lb[0], t), lerp(la[1], lb[1], t))
    late = b if t >= 0.5 else a
    keys = set(a.x) | set(b.x)
    data["x"] = {k: lerp(a.x.get(k, 0.0), b.x.get(k, 0.0), t) for k in keys}
    for name in ("arm_n_front", "arm_f_front", "airborne", "expression", "prop_n", "prop_f"):
        data[name] = getattr(late, name)
    return Pose(**data)  # type: ignore[arg-type]


def keyed(p: float, keys: Sequence[Tuple[float, Pose]], loop: bool = False) -> Pose:
    """Sample eased keyframes at position p (0..1). With loop=True the last key eases to the first."""
    if not keys:
        return REST
    if loop:
        p %= 1.0
        keys = list(keys) + [(keys[0][0] + 1.0, keys[0][1])]
        if p < keys[0][0]:
            p += 1.0
    if p <= keys[0][0]:
        return keys[0][1]
    for (pa, a), (pb, b) in zip(keys, keys[1:]):
        if p <= pb:
            return mix(a, b, smooth((p - pa) / max(1e-6, pb - pa)))
    return keys[-1][1]


def wave(p: float, offset: float = 0.0) -> float:
    """sin over one cycle of phase p (0..1)."""
    return math.sin((p + offset) * 2.0 * math.pi)
