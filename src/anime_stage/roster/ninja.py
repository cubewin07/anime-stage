"""Shadow Ninja: silver hair, half a face, and a scarf that arrives a second later."""

from __future__ import annotations

import math
from typing import Dict, Sequence

from anime_stage.engine import motion as mo
from anime_stage.engine.figure import Anchor, Frame, Humanoid, Line, Rig, corner, lerp2
from anime_stage.engine.physics import Strand, fan
from anime_stage.engine.pose import REST, Pose, keyed, wave
from anime_stage.engine.raster import EDGE_INK, EDGE_NONE, Canvas, Point
from anime_stage.roster import CharacterDef, M, Traits, register


class Ninja(Humanoid):
    lower = "pants"
    eye_slant = 0.9
    eye_h = 6.4
    default_expression = "focused"
    sh_w = 9.2
    waist_w = 5.4
    arm_r = (3.3, 2.8, 2.3)
    leg_r = (5.2, 3.9, 2.9)
    fringe_pts = (
        (12.8, 2.0), (15.8, -4.0), (10.6, 3.4), (9.6, -3.2), (5.4, 4.4), (4.4, -3.0), (0.0, 4.8), (-4.0, -0.8),
        (-6.4, 4.0), (-12.8, -3.4), (-11.6, 3.4), (-15.6, -4.8), (-13.2, 2.0),
    )
    strands = {
        "scarf_n": Strand(76, nodes=12, root=2.6, tip=0.62, damp=0.15, curl=-0.35, drag=3.6, wind=3.0),
        "scarf_f": Strand(62, nodes=11, root=2.8, tip=0.70, damp=0.15, curl=-0.20, drag=3.6, wind=2.8),
        "tie_n": Strand(20, nodes=6, root=3.4, tip=1.4, damp=0.18, drag=2.2, wind=1.8),
        "tie_f": Strand(17, nodes=6, root=3.4, tip=1.5, damp=0.18, drag=2.2, wind=1.8),
        **fan("tab", 2, Strand(17, nodes=4, root=4.6, tip=2.2, damp=0.24, drag=1.6)),
    }

    def anchors(self, rig: Rig) -> Dict[str, Anchor]:
        nape = rig.trunk(-3.6, 25.6)
        knot = rig.head.pt(-12.6, 5.0)
        a, b = rig.trunk(-2.8, 5.0), rig.trunk(3.4, 5.0)
        return {
            "scarf_n": (nape[0], nape[1], -1.10), "scarf_f": (nape[0] + 1.0, nape[1] + 1.0, -0.92),
            "tie_n": (knot[0], knot[1], -1.15), "tie_f": (knot[0], knot[1], -0.80),
            "tab0": (a[0], a[1], -0.10 - rig.lean * 0.4), "tab1": (b[0], b[1], 0.12 - rig.lean * 0.4),
        }

    # ------------------------------------------------------------ behind
    def hair_back(self, cv: Canvas, rig: Rig) -> None:
        self.streamer(cv, rig, "scarf_f", "scarf", 1.8, 3.6, tone=1, cut=4.0)
        self.streamer(cv, rig, "scarf_n", "scarf", 2.0, 4.4, tone=2, cut=5.0)
        # A straight ninjato across the back.
        c = rig.trunk(-1.0, 18.0)
        a = 0.78 - rig.lean_up
        at = lambda k: (c[0] + math.sin(a) * k, c[1] + math.cos(a) * k)  # noqa: E731
        cv.ribbon([at(-22.0), at(0.0), at(12.0)], (1.5, 1.6, 1.6), self.m("guard"), 2, form=0.8)
        if rig.pose.ch("sword", 1.0) > 0.5:
            self.cuff(cv, at(12.0), at(13.4), 3.0, 3.0, "steel", 2)
            cv.ribbon([at(13.4), at(22.0)], (1.3, 1.3), self.m("trim"), 2, form=0.8)
        for name in ("tie_f", "tie_n"):
            self.streamer(cv, rig, name, "mask", 0.9, 1.7, head=True)
        self.hair_mass(cv, rig, drop=3.0)
        self.spikes(cv, rig, ((52, 5.0), (74, 7.0), (98, 7.5), (120, 9.0), (142, 9.5), (164, 9.0), (188, 8.0), (212, 6.0)), tone=1)

    # ------------------------------------------------------------ outfit
    def leg_materials(self):
        return ("bottom", "legwear", "shoe")

    def leg_radii(self):
        return (5.4, 5.6, 5.4, 4.0, 3.8, 2.9)

    def leg_detail(self, cv: Canvas, rig: Rig, far: bool, leg: int, line: Line, radii: Sequence[float], tone: int) -> None:
        if cv.scale >= 0.5:
            for k in (0.18, 0.48, 0.78):
                p = lerp2(line[3], line[5], k)
                cv.fold([(p[0] - 5, p[1] - 1.4), (p[0] + 5, p[1] + 1.4)], leg, -1)
        if not far:  # kunai pouch on the thigh
            a, b = lerp2(line[1], line[2], 0.05), lerp2(line[1], line[2], 0.35)
            self.cuff(cv, a, b, 7.0, 7.0, "trim", tone, clip=leg)
            p = lerp2(a, b, 1.6)
            cv.shape([corner(p[0] - 3.2, p[1] + 5.0), corner(p[0] + 2.0, p[1] + 5.0), (p[0] + 2.2, p[1]), (p[0] - 3.4, p[1])], self.m("guard"), 3,
                     form=1.0, cast=1.0)

    def shoe(self, cv: Canvas, rig: Rig, far: bool, mat: str, tone: int) -> int:
        f = self.foot_frame(rig, far)
        ln = 0.6 + 0.4 * rig.turn
        foot = cv.shape(f.pts([corner(-3.2, -4.0), corner(7.2 * ln, -4.0), (7.0 * ln, -2.0), (3.0, 1.8), (-2.9, 1.8)]), self.m(mat), tone, form=1.1)
        cv.fold(f.pts([(4.8 * ln, -1.0), (4.4 * ln, -4.4)]), foot, -1)
        return foot

    def lower_garment(self, cv: Canvas, rig: Rig, body: int) -> None:
        super().lower_garment(cv, rig, body)
        a, b = rig.soft["tab0"], rig.soft["tab1"]
        self.cloth(cv, [a, b], "top", 2, form=1.4, scallop=-1.4, folds=False, trim="scarf", trim_w=1.4, cast=1.8)

    def outfit(self, cv: Canvas, rig: Rig, body: int) -> None:
        self.collar(cv, rig, body, "trim", depth=12.0, width=2.0, spread=3.8, skin=False)
        self.band(cv, rig, 4.4, 8.6, "scarf", body, tone=1)
        x = 0.6 + rig.turn
        self.cuff(cv, rig.trunk(x - 2.0, 6.5), rig.trunk(x + 2.0, 6.5), 1.6, 1.6, "steel", 2)
        cv.shape(rig.trunks([(-7.0, 24.0), (-6.6, 28.6), (0.0, 30.2), (7.2, 28.8), (7.4, 25.0), (2.6, 21.6), (-3.0, 21.4)]), self.m("scarf"), 2, form=1.8,
                 cast=2.4, edge=EDGE_INK)
        cv.stroke(rig.trunks([(-6.6, 26.2), (0.0, 24.2), (7.0, 27.0)]), self.m("scarf"), 0, width=0.8)

    def arm_detail(self, cv: Canvas, rig: Rig, far: bool, arm: int, line: Line, radii: Sequence[float], tone: int) -> None:
        a, b = lerp2(line[-3], line[-1], 0.12), lerp2(line[-3], line[-1], 1.0)
        self.cuff(cv, a, b, radii[-3] + 1.1, radii[-1] + 0.8, "guard", tone, form=1.4, on=arm)
        plate = self.cuff(cv, lerp2(a, b, 0.12), lerp2(a, b, 0.84), 1.7, 1.3, "steel", tone)
        cv.fold([lerp2(a, b, 0.5), lerp2(a, b, 0.56)], plate, -1)

    # ------------------------------------------------------------ head
    def face(self, cv: Canvas, rig: Rig, head: int) -> None:
        """A cloth mask covers everything below the eyes."""
        t = rig.turn
        x = rig.fx
        cv.shape(rig.head.pts([corner(-13.0, -4.6), (-4.0 + x, -5.4), (1.0 + x * 1.1, -4.4), (6.0 + x, -5.6), corner(13.0, -4.8), (10.0, -14.0), (0.0, -17.0),
                               (-10.0, -14.0)]), self.m("mask"), 2, form=2.0, clip=head)
        if cv.scale * rig.head.k >= 0.7:
            cv.fold(rig.head.pts([(-9.0, -7.0), (-2.0 + x, -9.4), (2.0 + x + t, -9.0)]), head, -1)

    def hair_front(self, cv: Canvas, rig: Rig, head: int) -> None:
        self.fringe(cv, rig)

    def headwear(self, cv: Canvas, rig: Rig) -> None:
        h, x = rig.head, rig.fx * 0.6
        band = [h.pt(u, v) for u, v in ((-13.8, 5.0), (-8.6, 7.2), (0.0, 8.4), (8.6, 7.4), (13.4, 5.2))]
        cv.ribbon(band, [1.9 * h.k] * 5, self.m("mask"), 2, form=0.9, cast=1.2, edge=EDGE_INK)
        plate = cv.poly(h.pts([(x - 5.6, 5.8), (x + 5.6, 5.8), (x + 5.2, 11.0), (x - 5.2, 11.0)]), self.m("steel"), 2, form=1.0, lit=0.7, edge=EDGE_INK)
        cv.stroke(h.pts([(x - 1.8, 7.2), (x + 0.4, 9.6), (x + 1.8, 7.6)]), self.m("guard"), 1, width=1.0, clip=plate)

    # ------------------------------------------------------------ props
    def held(self, cv: Canvas, rig: Rig, name: str, hand: Point, ang: float, far: bool) -> None:
        if name == "kunai":
            self.kunai(cv, hand, rig.pose.ch("kunai_f" if far else "kunai_n", 1.6))
        elif name == "bomb":
            cv.dot(hand[0] + 1.0, hand[1] + 2.6, 3.0, self.m("guard"), 2, form=1.0, lit=0.7)

    def kunai(self, cv: Canvas, c: Point, a: float) -> None:
        f = Frame(c, -a)
        cv.ribbon([f.pt(0.0, -3.4), f.pt(0.0, 3.4)], (0.9, 0.9), self.m("scarf"), 1)
        cv.dot(*f.pt(0.0, -4.8), 1.4, self.m("steel"), 1)
        cv.poly(f.pts([(-1.0, 3.0), (-2.3, 6.4), (0.0, 15.0), (0.0, 3.0)]), self.m("steel"), 3)
        cv.poly(f.pts([(1.0, 3.0), (2.3, 6.4), (0.0, 15.0), (0.0, 3.0)]), self.m("steel"), 1, edge=EDGE_NONE)

    def front(self, cv: Canvas, rig: Rig) -> None:
        k = rig.pose.ch("cut")
        if k <= 0.05:
            return
        o = rig.trunk(6.0, 16.0)  # two crossing slashes
        for s in (-1.0, 1.0):
            a, b = (o[0] + 6.0, o[1] + s * 22.0 * k), (o[0] + 34.0 * k, o[1] - s * 16.0 * k)
            m = (o[0] + 30.0 * k, o[1] + s * 8.0)
            cv.ribbon([a, lerp2(a, m, 0.6), lerp2(m, b, 0.4), b], (0.2, 1.7, 1.9, 0.2), self.m("flash"), 3, edge=EDGE_NONE)


# Low and ready: he never quite stands still.
STANCE = REST.but(
    turn=0.58, dx=-1.4, crouch=5.0, lean=0.12, bend=0.10, twist=-0.8, head_tilt=-0.06, head_dy=-0.4, arm_n=(-0.62, 0.95), arm_f=(0.55, 1.45),
    arm_f_front=False, prop_n="kunai", leg_n=(-0.34, 0.20), leg_f=(0.40, 0.44), x={"kunai_n": -1.35},
)
WALK = mo.Gait(stride=25.0, period=0.86, knee=5.0, height=33.8, bob=0.7, swing=0.30, elbow=0.75, twist=0.6, lean=0.16, bend=0.08, head=0.0)
RUN = mo.Gait(stride=42.0, period=0.40, contact=0.32, knee=12.0, height=31.0, bob=1.2, lean=0.62, bend=0.06, turn=1.0, twist=0.3, head=0.0,
              trailing=True)

_BOMB = REST.but(
    turn=0.45, dx=-1.0, crouch=4.0, lean=-0.02, twist=-1.2, arm_f=(2.55, 0.50), arm_f_front=True, prop_f="bomb", prop_n="kunai", arm_n=(-0.80, 0.90),
    leg_n=(-0.34, 0.20), leg_f=(0.36, 0.40), x={"kunai_n": -1.2},
)
_DROP = REST.but(
    turn=0.60, crouch=11.0, lean=0.30, bend=0.16, twist=1.0, arm_f=(0.55, 0.20), arm_f_front=True, prop_n="kunai", arm_n=(-1.35, -0.30),
    leg_n=(-0.44, 0.40), leg_f=(0.62, 0.90), x={"kunai_n": -1.9},
)
_CROSS_IN = REST.but(
    turn=0.75, dx=-4.0, crouch=8.0, lean=0.22, bend=0.12, twist=-1.4, prop_n="kunai", prop_f="kunai", arm_n=(0.55, 1.75), arm_f=(-0.20, 1.60), arm_f_front=True,
    leg_n=(-0.40, 0.30), leg_f=(0.52, 0.70), x={"kunai_n": 0.6, "kunai_f": -0.5},
)
_CROSS_OUT = REST.but(
    turn=0.85, dx=6.0, crouch=6.0, lean=0.26, bend=0.02, twist=1.2, prop_n="kunai", prop_f="kunai", arm_n=(-1.55, -0.20), arm_f=(1.75, 0.15), arm_f_front=True,
    leg_n=(-0.76, 0.10), leg_f=(0.50, 0.70), x={"kunai_n": -2.0, "kunai_f": 1.5, "cut": 1.0},
)


@mo.motion(period=1.9, steps=44, expression="focused")
def signature(p: float) -> Pose:
    return keyed(p, [
        (0.0, _BOMB, mo.snap), (0.14, _BOMB.but(crouch=3.0)), (0.24, _DROP, mo.rush), (0.40, _DROP.but(crouch=12.0)), (0.52, _CROSS_IN, mo.snap),
        (0.60, _CROSS_OUT, mo.rush), (0.74, _CROSS_OUT.but(dx=7.0, x={"kunai_n": -2.0, "kunai_f": 1.5, "cut": 0.3})),
        (0.82, _CROSS_OUT.but(dx=5.0, x={"kunai_n": -1.8, "kunai_f": 1.2, "cut": 0.0})),
    ], loop=True)


@mo.motion(period=2.8, steps=48, expression="focused")
def quirk(p: float) -> Pose:
    """Hand signs, then a crouch as if to vanish on the spot."""
    s = wave(p * 6.0) * mo.plateau(p, 0.06, 0.58, 0.05)
    sign = REST.but(turn=0.30, crouch=1.0, head_tilt=0.04, arm_n=(0.12 + 0.10 * s, 1.62), arm_f=(0.05 - 0.10 * s, 1.40), arm_f_front=True, leg_n=(-0.18, 0.04),
                    leg_f=(0.22, 0.08), expression="calm")
    down = REST.but(turn=0.50, crouch=15.0, lean=0.30, bend=0.22, head_tilt=-0.10, head_dy=-1.0, arm_n=(-0.20, 0.60), arm_f=(0.60, 0.70), arm_f_front=True,
                    leg_n=(-0.30, 0.60), leg_f=(0.70, 1.20))
    return keyed(p, [(0.0, sign), (0.58, sign), (0.70, down, mo.snap), (0.88, down.but(look=-0.9))], loop=True)


register(
    CharacterDef(
        id="ninja",
        name="Shadow Ninja",
        tagline="Silent scarf shinobi who vanishes in smoke and strikes with twin kunai",
        home_scene="bamboo",
        figure=Ninja,
        materials=[
            M("hair", (214, 224, 248), value_span=0.34),
            M("iris", (40, 226, 206)),
            M("top", (56, 58, 104)),
            M("sleeve", (56, 58, 104)),
            M("trim", (104, 108, 160)),
            M("bottom", (48, 50, 92)),
            M("legwear", (118, 122, 168)),
            M("shoe", (38, 38, 66)),
            M("mask", (44, 46, 86)),
            M("guard", (40, 42, 72)),
            M("scarf", (24, 214, 196)),
            M("steel", (204, 216, 236), value_span=0.34),
            M("flash", (150, 255, 236), emissive=True),
        ],
        motions=mo.repertoire(
            STANCE, WALK, RUN,
            idle=mo.idle_from(STANCE, period=6.0, sway=0.5, glance=1.0),
            signature=signature,
            quirk=quirk,
        ),
        traits=Traits(energy=0.75, sociability=0.25, playfulness=0.4, focus=0.9, shyness=0.45),
        accent=(86, 226, 212),
        vfx="smoke",
        quirk="vanishes in a puff of smoke and peeks out",
        signature="Smoke-Bomb Kunai Blitz",
        chatter=("...", "*poof*", "Behind you.", "Shadow style.", "Mission awaits."),
    )
)
