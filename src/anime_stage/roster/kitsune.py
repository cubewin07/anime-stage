"""Sakura Kitsune: shrine fox maiden with knee-long sakura hair and an enormous brush tail."""

from __future__ import annotations

import math
from typing import Dict, Sequence

from anime_stage.engine import motion as mo
from anime_stage.engine.figure import Anchor, Humanoid, Line, Rig, corner, lerp2
from anime_stage.engine.physics import Strand, fan
from anime_stage.engine.pose import REST, Pose, keyed, wave
from anime_stage.engine.raster import EDGE_NONE, Canvas, Point
from anime_stage.roster import M, CharacterDef, Traits, register

HAIR = 5
SKIRT = 6


class Kitsune(Humanoid):
    lower = "skirt"
    sleeve = "none"
    eye_slant = 0.3
    default_expression = "happy"
    leg_r = (5.0, 3.6, 2.6)
    fringe_pts = (
        (12.8, 1.0), (12.0, -5.0), (9.6, 3.4), (6.6, 0.6), (3.4, 4.6), (-1.6, -2.4), (-3.0, 3.8), (-7.6, 0.0),
        (-9.0, 3.0), (-12.0, -5.0), (-13.2, 0.0),
    )
    strands = {
        **fan("hair", HAIR, Strand(48, nodes=8, root=3.4, tip=0.9, damp=0.26, drag=3.4, wind=1.1)),
        "lock_n": Strand(25, nodes=6, root=4.2, tip=1.7, damp=0.26, hook=0.5),
        "lock_f": Strand(23, nodes=6, root=4.2, tip=1.7, damp=0.26, hook=-0.4),
        "tail": Strand(60, nodes=9, root=2.8, tip=1.25, damp=0.24, curl=-2.7, hook=1.5, drag=0.7, wind=0.5),
        **fan("skirt", SKIRT, Strand(17, nodes=4, root=5.5, tip=2.6, damp=0.30, wind=0.5)),
        "obi_n": Strand(24, nodes=6, root=3.8, tip=1.5, damp=0.24, drag=1.4),
        "obi_f": Strand(20, nodes=6, root=4.0, tip=1.6, damp=0.24, drag=1.4),
    }

    def anchors(self, rig: Rig) -> Dict[str, Anchor]:
        out: Dict[str, Anchor] = {}
        for i in range(HAIR):
            k = i / (HAIR - 1)
            out[f"hair{i}"] = self.hang_off_head(rig, -10.0 + 18.0 * k - 1.5 * rig.turn, -1.0, -0.17 + 0.26 * k)
        out["lock_n"] = self.hang_off_head(rig, -11.4, 0.5, -0.02, 0.4)
        out["lock_f"] = self.hang_off_head(rig, 11.8, 0.5, 0.05, 0.4)
        wag = rig.pose.ch("wag")
        hip = rig.trunk(-1.0, 1.0)
        out["tail"] = (hip[0], hip[1], -0.95 - 0.35 * wag - rig.lean)
        out.update(self.skirt_anchors(rig, "skirt", SKIRT, 9.0, 17.0, 0.62))
        knot = rig.trunk(-3.4, 9.0)
        out["obi_n"] = (knot[0], knot[1], -0.55)
        out["obi_f"] = (knot[0], knot[1], -0.15)
        return out

    def back(self, cv: Canvas, rig: Rig) -> None:
        line = rig.soft["tail"]
        radii = (2.0, 4.0, 6.4, 8.6, 9.8, 9.8, 8.2, 5.0, 0.0)
        self.fur(cv, line.tolist(), radii, "fur", 2, tufts=2.0, tip="cream", tip_at=0.62)

    def hair_back(self, cv: Canvas, rig: Rig) -> None:
        for i in (0, 4, 1, 3, 2):
            self.strand(cv, rig, f"hair{i}", "hair", 4.2, belly=1.6, tone=1, form=1.8)
        self.hair_mass(cv, rig, drop=8.0)
        for name in ("obi_f", "obi_n"):
            self.streamer(cv, rig, name, "trim", 1.3, 2.8)

    def leg_materials(self):
        return ("skin", "legwear", "shoe")

    def leg_detail(self, cv: Canvas, rig: Rig, far: bool, leg: int, line: Line, radii: Sequence[float], tone: int) -> None:
        a, b = line[1], line[2]  # stockings end above the knee with a red ribbon
        cv.ribbon([lerp2(a, b, 0.35), b, line[3]], (radii[1] + 0.2, radii[2] + 0.3, radii[3] + 0.2), self.m("legwear"),
                  tone, form=1.9, on=leg)
        self.cuff(cv, lerp2(a, b, 0.28), lerp2(a, b, 0.62), radii[1] + 0.7, radii[1] + 0.5, "trim", tone, form=1.6, on=leg)

    def shoe(self, cv: Canvas, rig: Rig, far: bool, mat: str, tone: int) -> int:
        f = self.foot_frame(rig, far)
        ln = 0.6 + 0.4 * rig.turn
        cv.poly(f.pts([(-3.2, -4.0), (6.6 * ln + 0.6, -4.0), (6.6 * ln + 0.6, -2.4), (-3.2, -2.4)]), self.m("sole"), tone)
        foot = cv.shape(f.pts([corner(-2.8, -2.6), corner(6.2 * ln + 0.6, -2.6), (5.0 * ln + 0.6, -0.9), (2.4, 1.4),
                               (-2.6, 1.4)]), self.m("legwear"), tone, form=1.0)
        cv.fold(f.pts([(1.2, 1.2), (4.6 * ln, -2.6)]), foot, -2)
        return foot

    def lower_garment(self, cv: Canvas, rig: Rig, body: int) -> None:
        lines = self.lines(rig, "skirt", SKIRT)
        self.cloth(cv, lines, "bottom", 2, form=2.4, scallop=1.3, trim="top", trim_w=1.5, cast=2.4)
        self.band(cv, rig, 7.0, 11.8, "trim", body)

    def outfit(self, cv: Canvas, rig: Rig, body: int) -> None:
        self.collar(cv, rig, body, "trim", depth=9.0, width=2.0)
        knot = rig.trunk(-4.6, 9.4)
        self.bow(cv, knot, 5.0, "trim", rot=0.25)
        if rig.pose.turn < 0.9:
            self.bell(cv, rig.trunk(0.4 + rig.turn, 23.4), 2.0)

    def bell(self, cv: Canvas, c: Point, r: float) -> None:
        cv.dot(c[0], c[1], r, self.m("gold"), 2, form=0.8, cast=0.8)

    def arm_detail(self, cv: Canvas, rig: Rig, far: bool, arm: int, line: Line, radii: Sequence[float], tone: int) -> None:
        # Detached sleeves: bare shoulders, red ribbon above the elbow, a wide white bell below.
        self.bell_sleeve(cv, rig, far, line, "top", tone, flare=6.6, drop=9.0, start=-0.30, trim="trim", inner="sleeve",
                         grow=1.2)
        el, sh = line[-3], line[-4]
        self.cuff(cv, lerp2(sh, el, -0.10), lerp2(sh, el, 0.45), radii[2] + 0.9, radii[2] + 1.2, "trim", tone, form=1.0)

    def hair_front(self, cv: Canvas, rig: Rig, head: int) -> None:
        self.strand(cv, rig, "lock_f", "hair", 2.3, belly=0.8)
        self.strand(cv, rig, "lock_n", "hair", 2.7, belly=1.0)
        self.fringe(cv, rig)

    def headwear(self, cv: Canvas, rig: Rig) -> None:
        self.ears(cv, rig, "fur", "cream", height=14.0, width=10.0, spread=9.4, splay=0.26, twitch=rig.pose.ch("ear"),
                  base=7.4)
        h = rig.head  # ribbon with a bell at the temple
        c = h.pt(-11.4, 6.4)
        self.bow(cv, c, 3.6 * h.k, "trim", rot=h.rot + 0.5)
        self.bell(cv, h.pt(-11.2, 4.4), 1.4 * h.k)

    def held(self, cv: Canvas, rig: Rig, name: str, hand: Point, ang: float, far: bool) -> None:
        if name == "fan":
            a0 = rig.pose.ch("fan")
            span, r = 1.15, 14.0
            rim = [(hand[0] + math.sin(a0 + span * (i / 4 - 1)) * r, hand[1] + math.cos(a0 + span * (i / 4 - 1)) * r)
                   for i in range(9)]
            leaf = cv.shape([corner(*hand), corner(*rim[0])] + rim[1:-1] + [corner(*rim[-1])], self.m("top"), 2, form=1.6,
                            cast=1.6)
            cv.stroke(rim, self.m("trim"), 2, width=2.4, clip=leaf)
            sun = (hand[0] + math.sin(a0) * r * 0.66, hand[1] + math.cos(a0) * r * 0.66)
            cv.ellipse(sun[0], sun[1], 2.9, 2.9, self.m("trim"), 3, clip=leaf)
            for i in (2, 4, 6):
                cv.fold([hand, rim[i]], leaf, -1)
        elif name == "foxfire":
            self.flame(cv, hand[0], hand[1] + 6.5, 1.0, rig.pose.ch("flick"))

    def flame(self, cv: Canvas, x: float, y: float, k: float, flick: float) -> None:
        m = self.m("flame")
        cv.shape([(x - 3.0 * k, y - 0.6 * k), (x - 1.9 * k, y + 3.0 * k), corner(x + 1.6 * flick, y + 8.6 * k),
                  (x + 2.3 * k, y + 2.8 * k), (x + 3.0 * k, y - 0.8 * k), (x, y - 3.4 * k)], m, 1, edge=EDGE_NONE)
        cv.shape([(x - 1.5 * k, y - 0.8 * k), corner(x + 0.6 * flick, y + 3.6 * k), (x + 1.5 * k, y - 0.8 * k),
                  (x, y - 2.2 * k)], m, 4, edge=EDGE_NONE)


# Weight on one hip, one paw raised in a greeting.
STANCE = REST.but(
    turn=0.38, dx=-1.4, lean=-0.05, bend=0.02, head_tilt=0.09, twist=0.3, arm_n=(-0.62, 1.42), arm_f=(0.55, 1.15),
    leg_n=(-0.09, 0.0), leg_f=(0.26, 0.34), foot_f=-0.16,
)
WALK = mo.Gait(stride=22.0, period=0.86, knee=8.0, bob=1.7, sway=1.0, swing=0.55, elbow=0.55, twist=1.0, lean=0.03)
RUN = mo.Gait(stride=36.0, period=0.44, contact=0.34, knee=14.0, height=33.4, bob=2.2, lean=0.36, bend=0.06, turn=0.95,
              twist=0.6, trailing=True)


def _idle(pose: Pose, p: float) -> Pose:
    return pose.plus(ear=mo.pulse(p, 0.62, 0.03) + mo.pulse(p, 0.67, 0.03), wag=0.9 * wave(p * 2.0, 0.1))


def _walk(pose: Pose, p: float) -> Pose:
    return pose.plus(wag=wave(p, 0.1))


_FAN_HIGH = REST.but(
    turn=0.22, dx=-2.6, lean=0.02, bend=-0.16, twist=0.8, head_tilt=-0.12, arm_f=(2.35, 0.45), arm_f_front=True,
    prop_f="fan", arm_n=(-1.30, -0.55), prop_n="foxfire", leg_n=(-0.12, 0.0), leg_f=(0.46, 0.70), foot_f=-0.4,
    x={"fan": 0.15, "wag": 1.2, "flick": -1.0},
)
_FAN_LOW = REST.but(
    turn=0.50, dx=2.4, crouch=4.0, lean=0.10, bend=0.10, twist=-0.8, head_tilt=0.14, arm_f=(1.05, 0.50), arm_f_front=True,
    prop_f="fan", arm_n=(-2.35, -0.40), prop_n="foxfire", leg_n=(-0.42, 0.30), leg_f=(0.18, 0.0),
    x={"fan": 1.25, "wag": -1.2, "flick": 1.0},
)


@mo.motion(period=1.7, steps=34, expression="wink")
def signature(p: float) -> Pose:
    return keyed(p, [(0.0, _FAN_HIGH, mo.snap), (0.18, _FAN_HIGH.but(dy=-0.6)), (0.5, _FAN_LOW, mo.snap),
                     (0.68, _FAN_LOW.but(dy=-0.6))], loop=True)


@mo.motion(period=1.5, steps=30, expression="joy")
def quirk(p: float) -> Pose:
    """Turns to brush the tail."""
    s = wave(p)
    return REST.but(
        turn=0.55, dx=1.6, lean=-0.10, bend=-0.10, twist=-1.1, head_tilt=-0.16 + 0.04 * s, head_dx=-1.6, look=-0.8,
        arm_n=(-1.15 + 0.18 * s, -0.55 + 0.1 * s), arm_f=(-0.62 - 0.16 * s, -1.10), arm_f_front=True,
        leg_n=(-0.16, 0.04), leg_f=(0.20, 0.10), x={"wag": 1.4 + 0.4 * s, "ear": mo.pulse(p, 0.5, 0.10)},
    )


def _dance(pose: Pose, p: float) -> Pose:
    return pose.but(prop_f="fan").plus(fan=0.6 * wave(p, 0.2), wag=1.2 * wave(p))


register(
    CharacterDef(
        id="kitsune",
        name="Sakura Kitsune",
        tagline="Mischievous shrine fox maiden with a fluffy tail, paper fan & foxfire",
        home_scene="sakura",
        figure=Kitsune,
        materials=[
            M("hair", (255, 164, 200)),
            M("iris", (255, 160, 40)),
            M("fur", (255, 140, 104)),
            M("cream", (255, 243, 230), value_span=0.2),
            M("top", (252, 249, 255), value_span=0.18),
            M("sleeve", (214, 70, 100)),
            M("trim", (226, 44, 74)),
            M("bottom", (214, 36, 66)),
            M("legwear", (250, 247, 255), value_span=0.18),
            M("sole", (92, 46, 56)),
            M("shoe", (196, 60, 76)),
            M("gold", (255, 206, 84)),
            M("flame", (110, 232, 255), emissive=True),
        ],
        motions=mo.repertoire(
            STANCE, WALK, RUN,
            idle=mo.extend(mo.idle_from(STANCE), _idle),
            dance=mo.extend(mo.dance_from(), _dance),
            signature=signature,
            quirk=quirk,
        ),
        traits=Traits(energy=0.65, sociability=0.7, playfulness=0.9, focus=0.35, shyness=0.1),
        accent=(255, 165, 210),
        vfx="foxfire",
        quirk="grooms her tail, ears twitching",
        signature="Foxfire Fan Dance",
        chatter=("Kon kon~!", "Tail floof check!", "Fox magic time!", "Hehe, gotcha~", "Shrine snacks?"),
    )
)
