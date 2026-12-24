"""Body motions: continuous pose functions sampled on a number of steps.

Each motion is a function ``phase -> Pose``.  Looping motions run over ``period`` seconds;
one-shot motions follow the action's 0..1 progress.  Walks and runs additionally know how
far one cycle carries the figure (``travel``), so feet can be planted on the ground instead
of sliding over it.

Motions only move the body, in broad anticipation / action / settle arcs.  The overlap that
sells them (hair, cloth and tails catching up) comes from the physics.

Characters do not share poses: :func:`repertoire` builds all everyday motions around a
character's own stance and way of moving.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import Callable, Dict, Optional, Sequence, Tuple

from anime_stage.engine.pose import REST, Limb, Pose, keyed, lerp, rush, smooth, snap, wave

PoseFn = Callable[[float], Pose]

LEG = 18.6  # thigh and shin of the standard figure
FOOT = 4.0


@dataclass(frozen=True)
class Motion:
    fn: PoseFn
    period: float = 1.0  # seconds per loop (looping motions) or nominal length (one-shots)
    steps: int = 12  # frames kept per cycle once everything has settled
    loop: bool = True
    expression: Optional[str] = None
    travel: float = 0.0  # design units covered per cycle

    @property
    def speed(self) -> float:
        """Design units per second at which the feet do not slide."""
        return self.travel / self.period

    def index(self, t: float, progress: float) -> int:
        if self.loop:
            return int(math.floor(t / self.period * self.steps + 1e-6)) % self.steps
        p = 0.0 if progress < 0.0 else 0.9999 if progress > 0.9999 else progress
        return min(self.steps - 1, int(p * self.steps))

    def phase(self, index: int) -> float:
        if self.loop:
            return index / self.steps
        return index / max(1, self.steps - 1)

    def sample(self, t: float, progress: float) -> Tuple[int, Pose]:
        i = self.index(t, progress)
        return i, self.fn(self.phase(i))


def motion(period: float = 1.0, steps: int = 12, loop: bool = True, expression: Optional[str] = None,
           travel: float = 0.0) -> Callable[[PoseFn], Motion]:
    def wrap(fn: PoseFn) -> Motion:
        return Motion(fn, period, steps, loop, expression, travel)

    return wrap


def extend(base: Motion, fn: Callable[[Pose, float], Pose], **changes: object) -> Motion:
    """A variant of `base` whose poses are post-processed by fn(pose, phase)."""
    src = base.fn
    return replace(base, fn=lambda p: fn(src(p), p), **changes)  # type: ignore[arg-type]


def pulse(p: float, at: float, width: float = 0.08) -> float:
    """A smooth 0..1..0 bump centred on phase `at` (wraps around the loop)."""
    d = abs(((p - at + 0.5) % 1.0) - 0.5)
    return 0.0 if d >= width else 0.5 + 0.5 * math.cos(math.pi * d / width)


def plateau(p: float, start: float, end: float, ease: float = 0.05) -> float:
    """0 outside start..end, 1 inside, with soft shoulders."""
    return smooth((p - start) / ease) * smooth((end - p) / ease)


# ---------------------------------------------------------------------------- legs
def leg_to(x: float, y: float, bend: float = 1.0) -> Limb:
    """(hip, knee) angles that put the ankle at (x, y) relative to the hip joint."""
    d = max(1.0, min(2.0 * LEG * 0.9995, math.hypot(x, y)))
    knee = 2.0 * math.acos(min(1.0, d / (2.0 * LEG)))
    aim = math.atan2(x, -y)
    return (aim + 0.5 * knee * bend, knee * bend)


@dataclass(frozen=True)
class Gait:
    """A way of walking or running."""

    stride: float = 24.0  # length of a step on the ground
    period: float = 0.95  # seconds per two steps
    contact: float = 0.58  # share of the cycle a foot is down; below 0.5 both feet leave the ground
    knee: float = 7.0  # how high the feet are carried
    height: float = 35.6  # hips above the ankles
    bob: float = 1.3
    lean: float = 0.06
    bend: float = 0.02
    turn: float = 0.80
    swing: float = 0.52  # how far the arms swing
    elbow: float = 0.45
    sway: float = 0.0  # hips from side to side
    twist: float = 0.8
    head: float = 0.03
    trailing: bool = False  # arms thrown back instead of swinging (ninja run)

    @property
    def travel(self) -> float:
        return self.stride / self.contact

    def foot(self, u: float) -> Tuple[float, float, float]:
        """(x, height, pitch) of a foot at phase u, relative to the point below the hips."""
        u %= 1.0
        s = self.stride
        if u < self.contact:
            k = u / self.contact
            off = max(0.0, (k - 0.70) / 0.30)  # the heel comes up while the toes still push
            strike = max(0.0, 1.0 - k / 0.18)
            return s * (0.5 - k), 3.6 * off * off + 0.5 * strike, 0.38 * strike - 0.62 * off
        k = (u - self.contact) / (1.0 - self.contact)
        up = math.sin(math.pi * k ** 0.8)
        pitch = lerp(-0.95, 0.38, smooth(k * 1.15))
        return s * (-0.5 + smooth(k)), 3.6 * (1.0 - k) ** 2 + self.knee * up + 0.5 * k, pitch

    def pose(self, p: float, base: Pose = REST) -> Pose:
        # Hips are lowest just after a foot lands and highest over the standing leg.
        hop = self.contact < 0.5
        beat = math.cos((p - (0.5 * self.contact)) * 4.0 * math.pi)
        hips = self.height + self.bob * (-beat if hop else beat)
        air = self.bob * 1.5 * max(0.0, -beat) if hop else 0.0
        xn, yn, pn = self.foot(p)
        xf, yf, pf = self.foot(p + 0.5)
        s = math.cos((p - 0.02) * 2.0 * math.pi)  # +1 when the near foot is in front
        late = math.cos((p - 0.07) * 2.0 * math.pi)
        if self.trailing:
            arm_n: Limb = (-1.12 - 0.08 * s, -0.22)
            arm_f: Limb = (-0.92 + 0.08 * s, -0.26)
        else:
            sw, el = self.swing, self.elbow
            arm_n = (-sw * s - 0.05, el + 0.45 * sw * max(0.0, -late))
            arm_f = (sw * s + 0.05, el + 0.45 * sw * max(0.0, late))
        return base.but(
            turn=self.turn, dx=self.sway * math.sin(p * 2.0 * math.pi), lift=0.0, dy=air, crouch=0.0,
            lean=self.lean + 0.015 * beat, bend=self.bend, twist=-self.twist * s,
            leg_n=leg_to(xn, yn - hips), leg_f=leg_to(xf, yf - hips), foot_n=pn, foot_f=pf,
            arm_n=arm_n, arm_f=arm_f, arm_n_front=True, arm_f_front=False,
            head_tilt=base.head_tilt * 0.4 - self.lean * 0.4 + self.head * math.cos((p - 0.12) * 4.0 * math.pi),
            head_dy=-0.4 * beat,
        )

    def motion(self, base: Pose = REST, fps: float = 24.0, expression: Optional[str] = None) -> Motion:
        return Motion(lambda p: self.pose(p, base), self.period, max(8, int(round(self.period * fps))), True,
                      expression, self.travel)


WALK = Gait()
RUN = Gait(stride=34.0, period=0.46, contact=0.36, knee=13.0, height=33.6, bob=1.8, lean=0.34, bend=0.08,
           turn=0.95, swing=1.05, elbow=1.25, twist=1.3, head=0.02)


# ---------------------------------------------------------------------------- everyday motions
def idle_from(stance: Pose, period: float = 6.4, sway: float = 0.9, glance: float = 0.7, fps: float = 10.0) -> Motion:
    """Alive at rest: breathing, weight drifting between the feet, a glance around."""

    def fn(p: float) -> Pose:
        b = wave(2.0 * p)
        drift = wave(p, 0.1)
        g = plateau(p, 0.56, 0.80, 0.06)
        a, f = stance.arm_n, stance.arm_f
        return stance.but(
            breath=b, dx=stance.dx + sway * drift, lean=stance.lean - 0.010 * drift, bend=stance.bend - 0.012 * b,
            twist=stance.twist + 0.15 * drift, shrug=stance.shrug + 0.12 * b, turn=stance.turn - 0.16 * glance * g,
            head_tilt=stance.head_tilt + 0.018 * wave(2.0 * p, -0.12) - 0.05 * glance * g + 0.02 * drift,
            head_dy=stance.head_dy + 0.25 * wave(2.0 * p, -0.08), look=stance.look - glance * g,
            arm_n=(a[0] - 0.022 * wave(2.0 * p, -0.10), a[1] + 0.035 * wave(2.0 * p, -0.16)),
            arm_f=(f[0] + 0.022 * wave(2.0 * p, -0.10), f[1] + 0.035 * wave(2.0 * p, -0.16)),
        )

    return Motion(fn, period, int(round(period * fps)), True)


_COIL = REST.but(
    turn=0.55, crouch=9.0, lean=0.30, bend=0.18, head_tilt=-0.10, arm_n=(-0.95, 0.35), arm_f=(-0.70, 0.40),
    leg_n=(-0.12, 0.10), leg_f=(0.20, 0.10),
)
_RISE = REST.but(
    turn=0.50, airborne=True, lean=0.06, bend=-0.12, head_tilt=-0.14, arm_n=(-2.55, -0.20), arm_f=(2.65, 0.25),
    arm_f_front=True, leg_n=(-0.16, 0.22), leg_f=(0.42, 0.95), foot_n=-0.35, foot_f=-0.35, squash=0.55,
    expression="joy",
)
_APEX = REST.but(
    turn=0.50, airborne=True, lean=0.12, bend=0.08, arm_n=(-1.90, -0.45), arm_f=(2.00, 0.50), arm_f_front=True,
    leg_n=(0.55, 1.45), leg_f=(1.05, 1.60), foot_n=-0.25, foot_f=-0.25, expression="joy",
)
_FALL = REST.but(
    turn=0.50, airborne=True, lean=0.02, bend=0.10, head_tilt=0.10, arm_n=(-2.20, -0.55), arm_f=(2.25, 0.60),
    arm_f_front=True, leg_n=(-0.10, 0.35), leg_f=(0.36, 0.55), foot_n=0.30, foot_f=0.20, squash=0.35,
    expression="joy",
)
_CHEER = REST.but(
    turn=0.25, dx=-0.6, lean=-0.05, bend=-0.08, head_tilt=-0.08, arm_n=(-2.45, -0.45), arm_f=(2.55, 0.45),
    arm_f_front=True, leg_n=(-0.20, 0.04), leg_f=(0.26, 0.06), shrug=0.5, expression="joy",
)


@motion(period=1.15, steps=26, loop=False, expression="joy")
def jump(p: float) -> Pose:
    """A whole hop in one go, for previews and tiles that have no physics of their own."""
    return keyed(p, [
        (0.0, REST), (0.14, _COIL), (0.24, _RISE, snap), (0.44, _APEX), (0.62, _FALL, rush),
        (0.70, _COIL.but(crouch=11.5), snap), (0.77, _COIL.but(crouch=12.5, bend=0.24)), (0.92, _CHEER, snap), (1.0, _CHEER),
    ])


_GROOVE = (
    # Hips lead, arms follow, one accent on every beat.
    REST.but(turn=0.16, dx=-3.6, lean=0.07, bend=-0.13, twist=0.8, head_tilt=-0.14, crouch=1.2, arm_n=(-2.35, -0.70),
             arm_f=(0.70, 1.45), arm_f_front=True, leg_n=(-0.18, 0.02), leg_f=(0.34, 0.55), foot_f=-0.35),
    REST.but(turn=0.16, dx=-0.4, lean=0.0, bend=0.05, head_dy=-0.8, crouch=5.0, arm_n=(-1.15, -1.25),
             arm_f=(1.15, 1.25), arm_f_front=True, leg_n=(-0.22, 0.02), leg_f=(0.24, 0.02), shrug=0.6),
    REST.but(turn=0.16, dx=3.6, lean=-0.07, bend=0.13, twist=-0.8, head_tilt=0.14, crouch=1.2, arm_n=(-0.70, -1.45),
             arm_f=(2.35, 0.70), arm_f_front=True, leg_n=(-0.34, -0.55), leg_f=(0.18, 0.02), foot_n=-0.35),
    REST.but(turn=0.16, dx=0.4, lean=0.0, bend=0.05, head_dy=-0.8, crouch=5.0, arm_n=(-1.55, -0.35),
             arm_f=(1.55, 0.35), arm_f_front=True, leg_n=(-0.22, 0.02), leg_f=(0.24, 0.02), shrug=0.6),
)


def dance_from(keys: Sequence[Pose] = _GROOVE, period: float = 1.9, expression: str = "sing") -> Motion:
    n = len(keys)
    marks = []
    for i, k in enumerate(keys):  # hit the pose, hold it for a moment, move on
        marks += [(i / n, k, snap), ((i + 0.42) / n, k.but(head_tilt=k.head_tilt * 0.8, dy=k.dy - 0.4))]
    return Motion(lambda p: keyed(p, marks, loop=True), period, int(round(period * 20)), True, expression)


def wave_from(stance: Pose, period: float = 1.5) -> Motion:
    def fn(p: float) -> Pose:
        s, late = wave(2.0 * p), wave(2.0 * p, -0.10)
        return stance.but(
            turn=0.22, dx=stance.dx - 1.0 + 0.5 * wave(p), lean=-0.05, bend=0.07 + 0.03 * s, twist=-0.4,
            head_tilt=0.13 + 0.05 * late, shrug=0.4, arm_f=(2.35 + 0.10 * s, 0.30 + 0.62 * late), arm_f_front=True,
            arm_n=(-0.42, 1.15), leg_n=stance.leg_n, leg_f=(0.24, 0.30), foot_f=-0.12, prop_f=None,
        )

    return Motion(fn, period, int(round(period * 20)), True, "joy")


@motion(period=5.2, steps=40, expression="asleep")
def sleep(p: float) -> Pose:
    """Sitting on the floor, nodding off: the head sinks, catches itself, sinks again."""
    b = wave(p)
    nod = smooth(p / 0.80) * (1.0 - snap((p - 0.86) / 0.10)) if p > 0 else 0.0
    return REST.but(
        turn=0.62, lean=0.10 + 0.015 * b, bend=0.24 + 0.05 * nod, breath=b, head_tilt=0.14 + 0.26 * nod,
        head_dx=0.8 * nod, head_dy=-1.0 - 0.8 * nod, leg_n=(1.95, 1.62), leg_f=(2.12, 1.86), foot_n=0.0, foot_f=0.0,
        arm_n=(0.62, 0.38 - 0.05 * nod), arm_f=(0.86, 0.16), arm_n_front=True, arm_f_front=False,
    )


@motion(period=3.4, steps=34, expression="sad")
def slump(p: float) -> Pose:
    """Everything hanging after bad news, with a long sigh."""
    b = wave(p)
    sigh = pulse(p, 0.45, 0.22)
    return REST.but(
        turn=0.36, crouch=2.6 + 0.8 * sigh, lean=0.10, bend=0.30 + 0.05 * sigh, breath=b, shrug=-0.5 + 0.9 * pulse(p, 0.22, 0.15),
        head_tilt=0.22 + 0.07 * sigh, head_dy=-1.2 - 0.6 * sigh, head_dx=1.6, look=0.3,
        arm_n=(0.10 + 0.05 * b, 0.10), arm_f=(0.30 - 0.05 * b, 0.12), leg_n=(-0.06, 0.16), leg_f=(0.18, 0.18), squash=-0.15,
    )


@motion(period=3.6, steps=43, expression="calm")
def stretch(p: float) -> Pose:
    """Hands high, up on the toes, then a slow lean to each side."""
    s = wave(p)
    up = 0.5 + 0.5 * abs(s)
    return REST.but(
        turn=0.16, dx=-2.4 * s, dy=1.0 * up, lean=0.10 * s, bend=0.20 * s, head_tilt=0.12 * s, shrug=0.8, breath=up,
        arm_n=(-2.82 + 0.22 * s, -0.30), arm_f=(2.82 + 0.22 * s, 0.30), arm_f_front=True, arm_n_front=True,
        leg_n=(-0.14, 0.0), leg_f=(0.16, 0.0), squash=0.25 + 0.2 * up,
    )


@motion(period=1.0, steps=22, loop=False, expression="joy")
def high_five(p: float) -> Pose:
    """Wind up, clap a raised hand forward, let it rebound."""
    ready = REST.but(turn=0.62, crouch=2.0, lean=-0.10, bend=-0.10, twist=-1.0, arm_f=(-0.55, 1.10), arm_n=(-0.55, 0.80))
    clap = REST.but(turn=0.62, dx=2.2, lean=0.12, bend=0.10, twist=1.0, arm_f=(2.15, 0.12), arm_f_front=True,
                    arm_n=(-0.75, 0.70), leg_n=(-0.34, 0.10), leg_f=(0.24, 0.24), foot_n=-0.3)
    back = clap.but(arm_f=(1.95, 0.42), dx=1.2)
    return keyed(p, [(0.0, REST), (0.22, ready), (0.36, clap, rush), (0.52, back, snap), (0.76, clap.but(dx=1.4)),
                     (1.0, REST)])


@motion(period=0.9, steps=18, expression="excited")
def signature(p: float) -> Pose:
    s = wave(p)
    return REST.but(
        turn=0.34, dx=-1.0, lean=-0.06, bend=-0.10, head_tilt=-0.08, arm_f=(2.45 + 0.10 * s, 0.20), arm_f_front=True,
        arm_n=(-0.75, 1.35), leg_n=(-0.26, 0.05), leg_f=(0.36, 0.20), crouch=1.0 + 0.8 * s, shrug=0.3,
    )


@motion(period=0.9, steps=18, expression="excited")
def special(p: float) -> Pose:
    s, c = wave(p), wave(p, 0.25)
    return REST.but(
        turn=0.22, airborne=True, lift=2.0 + 1.6 * s, lean=-0.04, bend=-0.16 + 0.04 * s, head_tilt=-0.14,
        arm_n=(-2.05 - 0.16 * c, -0.45), arm_f=(2.10 + 0.16 * c, 0.45), arm_f_front=True,
        leg_n=(-0.24, 0.45 + 0.12 * c), leg_f=(0.42, 1.10 + 0.12 * c), foot_n=-0.5, foot_f=-0.5, squash=0.3,
    )


@motion(period=2.8, steps=34, expression="smug")
def quirk(p: float) -> Pose:
    s = wave(p)
    return REST.but(
        turn=0.30, dx=-1.6 + 0.6 * s, bend=0.05, head_tilt=0.12 * s, arm_n=(-0.62, 1.60), arm_f=(0.62, -1.60),
        arm_f_front=True, leg_n=(-0.12, 0.02), leg_f=(0.30, 0.24),
    )


def repertoire(stance: Pose = REST, gait: Gait = WALK, sprint: Gait = RUN, idle: Optional[Motion] = None,
               dance: Optional[Motion] = None, **own: Motion) -> Dict[str, Motion]:
    """All motions of a character, built around the way it stands and moves."""
    base = stance.but(prop_n=stance.prop_n, prop_f=stance.prop_f)
    return {
        "idle": idle or idle_from(stance),
        "walk": gait.motion(base),
        "dash": sprint.motion(base, expression="focused"),
        "jump": jump,
        "dance": dance or dance_from(),
        "wave": wave_from(stance),
        "sleep": sleep,
        "slump": slump,
        "stretch": stretch,
        "high_five": high_five,
        "signature": signature,
        "special": special,
        "quirk": quirk,
        **own,
    }


BASE_MOTIONS: Dict[str, Motion] = repertoire()
walk = BASE_MOTIONS["walk"]
dash = BASE_MOTIONS["dash"]
idle = BASE_MOTIONS["idle"]
dance = BASE_MOTIONS["dance"]
