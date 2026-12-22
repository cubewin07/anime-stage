"""Action motions: continuous pose functions sampled on a fixed number of steps.

Each motion is a function ``phase -> Pose``.  Looping motions run on wall-clock time over
``period`` seconds; one-shot motions follow the action's 0..1 progress.  Sampling snaps to
``steps`` positions per cycle: that keeps the hand-animated "on twos" cadence of pixel art
and makes every frame of a loop reusable from the sprite cache.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Callable, Dict, Optional, Tuple

from anime_stage.engine.pose import REST, Pose, keyed, wave

PoseFn = Callable[[float], Pose]


@dataclass(frozen=True)
class Motion:
    fn: PoseFn
    period: float = 1.0  # seconds per loop (looping motions)
    steps: int = 12
    loop: bool = True
    expression: Optional[str] = None

    def index(self, t: float, progress: float) -> int:
        if self.loop:
            return int(math.floor(t / self.period * self.steps)) % self.steps
        p = 0.0 if progress < 0.0 else 0.9999 if progress > 0.9999 else progress
        return min(self.steps - 1, int(p * self.steps))

    def phase(self, index: int) -> float:
        if self.loop:
            return index / self.steps
        return index / max(1, self.steps - 1)

    def sample(self, t: float, progress: float) -> Tuple[int, Pose]:
        i = self.index(t, progress)
        return i, self.fn(self.phase(i))


def motion(period: float = 1.0, steps: int = 12, loop: bool = True,
           expression: Optional[str] = None) -> Callable[[PoseFn], Motion]:
    def wrap(fn: PoseFn) -> Motion:
        return Motion(fn, period, steps, loop, expression)

    return wrap


def extend(base: Motion, fn: Callable[[Pose, float], Pose], **changes: object) -> Motion:
    """A variant of `base` whose poses are post-processed by fn(pose, phase)."""
    src = base.fn
    data = {"period": base.period, "steps": base.steps, "loop": base.loop, "expression": base.expression}
    data.update(changes)
    return Motion(lambda p: fn(src(p), p), **data)  # type: ignore[arg-type]


def pulse(p: float, at: float, width: float = 0.08) -> float:
    """A smooth 0..1..0 bump centred on phase `at` (wraps around the loop)."""
    d = abs(((p - at + 0.5) % 1.0) - 0.5)
    return 0.0 if d >= width else 0.5 + 0.5 * math.cos(math.pi * d / width)


# --------------------------------------------------------------------------- shared motions
@motion(period=3.4, steps=16)
def idle(p: float) -> Pose:
    """Relaxed stand: slow breathing, a little weight shift, hair drifting."""
    b = wave(p)
    return REST.but(
        breath=b,
        head_dy=0.3 * b,
        head_tilt=0.025 * wave(p, 0.2),
        lean=0.012 * wave(p, 0.15),
        arm_n=(-0.16 - 0.025 * b, 0.22 + 0.03 * b),
        arm_f=(0.18 + 0.025 * b, 0.20 + 0.03 * b),
        sway=0.7 * wave(p, 0.12),
    )


@motion(period=0.92, steps=12)
def walk(p: float) -> Pose:
    s, c = wave(p), wave(p, 0.25)
    return REST.but(
        turn=0.72,
        lean=0.075,
        leg_n=(0.50 * s, 0.10 + 0.80 * max(0.0, c)),
        leg_f=(-0.50 * s, 0.10 + 0.80 * max(0.0, -c)),
        arm_n=(-0.50 * s - 0.04, 0.30 + 0.22 * max(0.0, -s)),
        arm_f=(0.50 * s + 0.06, 0.30 + 0.22 * max(0.0, s)),
        head_dy=0.35 * wave(p * 2.0, 0.1),
        head_tilt=0.02 * s,
        sway=-1.6 + 0.6 * wave(p * 2.0, 0.3),
        bounce=0.7 * wave(p * 2.0, 0.2),
    )


@motion(period=0.44, steps=8, expression="focused")
def dash(p: float) -> Pose:
    s, c = wave(p), wave(p, 0.25)
    return REST.but(
        turn=0.9,
        lean=0.40,
        head_tilt=-0.16,
        leg_n=(0.20 + 0.95 * s, 0.25 + 1.15 * max(0.0, c)),
        leg_f=(0.20 - 0.95 * s, 0.25 + 1.15 * max(0.0, -c)),
        arm_n=(-1.05 - 0.12 * s, -0.30),
        arm_f=(-0.85 + 0.12 * s, -0.35),
        arm_f_front=False,
        sway=-4.2 + 0.5 * c,
        bounce=0.6 * c,
    )


_AIR_UP = REST.but(
    turn=0.45, airborne=True, lean=0.04, head_tilt=-0.10,
    leg_n=(-0.10, 0.28), leg_f=(0.24, 0.50),
    arm_n=(-2.55, -0.25), arm_f=(2.60, 0.30), arm_f_front=True,
    sway=-0.6, bounce=-2.2, squash=0.5, expression="joy",
)
_AIR_TUCK = REST.but(
    turn=0.45, airborne=True, lean=0.10,
    leg_n=(0.55, 1.30), leg_f=(0.95, 1.55),
    arm_n=(-1.90, -0.30), arm_f=(1.95, 0.35), arm_f_front=True,
    bounce=0.4, expression="joy",
)
_AIR_DOWN = REST.but(
    turn=0.45, airborne=True, lean=-0.03, head_tilt=0.05,
    leg_n=(-0.16, 0.22), leg_f=(0.30, 0.42),
    arm_n=(-2.10, -0.40), arm_f=(2.15, 0.45), arm_f_front=True,
    sway=0.4, bounce=2.6, squash=0.35, expression="joy",
)
_CROUCH = REST.but(
    turn=0.45, lean=0.20, head_dy=-0.6,
    leg_n=(0.62, 1.25), leg_f=(0.80, 1.40),
    arm_n=(-0.75, 0.30), arm_f=(-0.45, 0.35),
    bounce=-1.0, squash=-0.6,
)
_CHEER = REST.but(
    turn=0.2, head_tilt=-0.06,
    arm_n=(-2.50, -0.35), arm_f=(2.55, 0.40), arm_f_front=True,
    expression="joy",
)


@motion(steps=12, loop=False, expression="joy")
def jump(p: float) -> Pose:
    """Fallback arc when no physics state is supplied (previews, grid tiles)."""
    return keyed(p, [(0.0, _CROUCH), (0.22, _AIR_UP), (0.50, _AIR_TUCK), (0.78, _AIR_DOWN), (1.0, _CROUCH)])


def airborne(air: float) -> Pose:
    """Pose from vertical velocity: +1 rising fast, 0 apex, -1 falling fast."""
    if air >= 0.0:
        return keyed(1.0 - air, [(0.0, _AIR_UP), (1.0, _AIR_TUCK)])
    return keyed(-air, [(0.0, _AIR_TUCK), (1.0, _AIR_DOWN)])


def landed(p: float) -> Pose:
    """After touching down mid-action: absorb the landing, then cheer."""
    return keyed(p, [(0.0, _CROUCH), (0.35, _CHEER), (1.0, _CHEER.but(head_tilt=0.04))])


_DANCE_A = REST.but(
    turn=0.12, dx=-2.2, lean=-0.07, head_tilt=-0.13,
    arm_n=(-2.45, -0.55), arm_f=(0.95, 1.25), arm_f_front=True,
    leg_n=(-0.10, 0.0), leg_f=(0.34, 0.62),
    sway=1.6,
)
_DANCE_B = REST.but(
    turn=0.12, lean=0.0, head_dy=-0.8,
    arm_n=(-1.30, -0.75), arm_f=(1.30, 0.75), arm_f_front=True,
    leg_n=(-0.30, 0.50), leg_f=(0.34, 0.55),
    bounce=-1.4,
)
_DANCE_C = REST.but(
    turn=0.12, dx=2.2, lean=0.07, head_tilt=0.13,
    arm_n=(-0.95, -1.25), arm_f=(2.45, 0.55), arm_f_front=True,
    leg_n=(-0.34, 0.62), leg_f=(0.12, 0.0),
    sway=-1.6,
)


@motion(period=1.5, steps=16, expression="sing")
def dance(p: float) -> Pose:
    return keyed(p, [(0.0, _DANCE_A), (0.25, _DANCE_B), (0.5, _DANCE_C), (0.75, _DANCE_B)], loop=True)


@motion(period=0.8, steps=8, expression="joy")
def wave_hello(p: float) -> Pose:
    s = wave(p)
    return REST.but(
        turn=0.14, head_tilt=0.07 + 0.03 * s, lean=-0.02,
        arm_f=(2.20 + 0.10 * s, 0.55 + 0.45 * s), arm_f_front=True,
        arm_n=(-0.50, 1.20),
        sway=0.5 * s,
    )


@motion(period=4.2, steps=14, expression="asleep")
def sleep(p: float) -> Pose:
    b = wave(p)
    return REST.but(
        turn=0.55, lean=0.30 + 0.015 * b, breath=b,
        head_tilt=0.30 + 0.02 * b, head_dy=-1.2 - 0.3 * b, head_dx=1.5,
        leg_n=(1.72, 2.30), leg_f=(1.86, 2.42),
        arm_n=(0.95, 0.75), arm_f=(1.05, 0.70), arm_f_front=False,
        sway=0.3 * b,
    )


@motion(period=2.8, steps=12, expression="sad")
def slump(p: float) -> Pose:
    """Shoulders and head hanging after bad news, with a slow sigh."""
    b = wave(p)
    return REST.but(
        turn=0.30, lean=0.20 + 0.02 * b, breath=b,
        head_tilt=0.20 + 0.02 * b, head_dy=-1.6 - 0.4 * b, head_dx=1.0,
        arm_n=(0.16, 0.10), arm_f=(0.24, 0.10),
        leg_n=(0.06, 0.24), leg_f=(0.18, 0.28),
        bounce=-0.8, sway=0.3 * b, squash=-0.35,
    )


@motion(period=3.0, steps=16, expression="calm")
def stretch(p: float) -> Pose:
    """Arms up and wide, leaning slowly from side to side."""
    s = wave(p)
    return REST.but(
        turn=0.10, lean=0.09 * s, head_tilt=0.10 * s,
        arm_n=(-2.30 + 0.15 * s, -0.20), arm_f=(2.35 + 0.15 * s, 0.20), arm_f_front=True,
        sway=-0.8 * s, bounce=0.6, squash=0.45,
    )


@motion(steps=10, loop=False, expression="joy")
def high_five(p: float) -> Pose:
    """Wind up, clap a raised hand forward, hold it."""
    ready = REST.but(turn=0.55, lean=-0.08, arm_f=(-0.40, 0.90), arm_n=(-0.40, 0.50))
    clap = REST.but(turn=0.55, lean=0.12, arm_f=(2.05, 0.15), arm_f_front=True, arm_n=(-0.55, 0.60), bounce=1.0)
    return keyed(p, [(0.0, ready), (0.30, clap), (0.75, clap), (1.0, ready)])


@motion(period=0.6, steps=8, expression="excited")
def signature(p: float) -> Pose:
    s = wave(p)
    return REST.but(
        turn=0.3, lean=-0.04, head_tilt=-0.05,
        arm_f=(2.35 + 0.10 * s, 0.25), arm_f_front=True,
        arm_n=(-1.25, -0.40),
        leg_n=(-0.22, 0.05), leg_f=(0.26, 0.12),
        sway=0.6 * s, bounce=0.5 * s,
    )


@motion(period=0.5, steps=8, expression="excited")
def special(p: float) -> Pose:
    s = wave(p)
    return REST.but(
        turn=0.15, airborne=True, lift=1.0 + 0.8 * s, head_tilt=-0.08,
        arm_n=(-2.40 - 0.10 * s, -0.30), arm_f=(2.45 + 0.10 * s, 0.30), arm_f_front=True,
        leg_n=(-0.26, 0.30), leg_f=(0.34, 0.45),
        sway=0.8 * s, bounce=-1.5 + 0.8 * s, squash=0.3,
    )


@motion(period=2.4, steps=12, expression="smug")
def quirk(p: float) -> Pose:
    s = wave(p)
    return REST.but(
        turn=0.25, head_tilt=0.10 * s, lean=0.02 * s,
        arm_n=(-0.55, 1.25), arm_f=(0.55, -1.25),
        sway=0.6 * s,
    )


BASE_MOTIONS: Dict[str, Motion] = {
    "idle": idle,
    "walk": walk,
    "dash": dash,
    "jump": jump,
    "dance": dance,
    "wave": wave_hello,
    "sleep": sleep,
    "slump": slump,
    "stretch": stretch,
    "high_five": high_five,
    "signature": signature,
    "special": special,
    "quirk": quirk,
}
