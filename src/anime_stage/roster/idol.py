"""Starlight Idol: spring-loaded ringlets, a stage dress full of frills, always mid-encore."""

from __future__ import annotations

import math
from typing import Dict, Sequence

from anime_stage.engine import motion as mo
from anime_stage.engine.figure import Anchor, Humanoid, Line, Rig, corner, lerp2
from anime_stage.engine.physics import Strand, fan
from anime_stage.engine.pose import REST, Pose, keyed, wave
from anime_stage.engine.raster import EDGE_INK, Canvas, Point
from anime_stage.roster import CharacterDef, M, Traits, register

SKIRT = 7


class Idol(Humanoid):
    lower = "skirt"
    sleeve = "none"
    eye_slant = -0.15
    default_expression = "happy"
    sh_w = 8.2
    chest_w = 7.0
    waist_w = 5.0
    leg_r = (4.9, 3.5, 2.6)
    fringe_pts = (
        (12.8, 1.0), (12.6, -6.0), (9.8, 3.0), (7.0, 0.8), (3.2, 5.0), (-1.2, 0.6), (-3.6, 2.2), (-7.2, -0.6),
        (-9.2, 2.8), (-12.6, -6.0), (-13.2, 1.0),
    )
    strands = {
        "curl_n": Strand(46, nodes=9, root=3.2, tip=1.5, damp=0.16, curl=0.55, drag=1.8),
        "curl_f": Strand(46, nodes=9, root=3.2, tip=1.5, damp=0.16, curl=-0.55, drag=1.8),
        "ahoge": Strand(9, nodes=5, root=5.0, tip=3.2, damp=0.14, curl=-1.5, hook=-0.6, wind=0.5),
        **fan("skirt", SKIRT, Strand(18, nodes=4, root=5.2, tip=2.5, damp=0.26, wind=0.4)),
        "bow_n": Strand(34, nodes=7, root=3.2, tip=1.2, damp=0.22, curl=0.3, drag=2.4, wind=1.2),
        "bow_f": Strand(30, nodes=7, root=3.2, tip=1.3, damp=0.22, drag=2.4, wind=1.2),
    }

    def anchors(self, rig: Rig) -> Dict[str, Anchor]:
        k = 0.7 + 0.3 * rig.far
        knot = rig.trunk(-4.0, 9.5)
        top = rig.head.pt(-1.0, 14.0)
        out: Dict[str, Anchor] = {
            "curl_n": self.hang_off_head(rig, -13.6, 7.0, -0.55, 0.45), "curl_f": self.hang_off_head(rig, 13.0 * k, 7.0, 0.55 * k, 0.45),
            "ahoge": (top[0], top[1], math.pi - 0.5 + rig.head.rot),
            "bow_n": (knot[0], knot[1], -0.75), "bow_f": (knot[0], knot[1], -0.35),
        }
        out.update(self.skirt_anchors(rig, "skirt", SKIRT, 8.4, 18.0, 0.92))
        return out

    # ------------------------------------------------------------ behind
    def back(self, cv: Canvas, rig: Rig) -> None:
        for name, w in (("bow_f", 3.4), ("bow_n", 4.0)):
            self.streamer(cv, rig, name, "ribbon", 1.6, w, tone=1 if name == "bow_f" else 2, cut=3.4)
        c = rig.trunk(-4.4, 10.0)
        lx, ly = rig.lag.get("body", (0.0, 0.0))
        self.bow(cv, (c[0] + lx * 0.4, c[1] + ly * 0.4), 11.0, "ribbon", rot=0.20 - rig.lean)

    def ringlet(self, cv: Canvas, rig: Rig, name: str, tone: int) -> None:
        """A corkscrew curl: a strand whose width pulses, with a crease in every turn."""
        line = rig.on_head(rig.soft[name])
        k = rig.head.k
        pts, radii = [], []
        n = len(line)
        for i in range(n - 1):
            a, b = line[i], line[i + 1]
            u = i / (n - 1)
            r = (5.2 + 1.6 * math.sin(min(1.0, u * 1.6) * math.pi * 0.5)) * (1.0 - 0.62 * u) * k
            pts += [(float(a[0]), float(a[1])), lerp2(a, b, 0.5)]
            radii += [r * 0.74, r * 1.08]
        pts.append((float(line[-1][0]), float(line[-1][1])))
        radii.append(0.0)
        radii[0] = 2.0 * k
        sid = cv.ribbon(pts, radii, self.m("hair"), tone, form=1.7, lit=0.8, cast=1.0)
        if cv.scale >= 0.4:
            for i in range(1, n - 1):
                a, b = line[i - 1], line[i]
                dx, dy = b[0] - a[0], b[1] - a[1]
                d = math.hypot(dx, dy) or 1.0
                nx, ny, r = -dy / d, dx / d, radii[2 * i] + 0.6
                cv.fold([(b[0] + nx * r - dx * 0.12, b[1] + ny * r - dy * 0.12), (b[0] - nx * r + dx * 0.30, b[1] - ny * r + dy * 0.30)], sid, -1)

    def hair_back(self, cv: Canvas, rig: Rig) -> None:
        self.ringlet(cv, rig, "curl_f", 1)
        self.ringlet(cv, rig, "curl_n", 2)
        self.hair_mass(cv, rig, drop=4.0)
        h = rig.head
        for s, k, t in ((1, rig.far, 1), (-1, 1.0, 2)):  # buns
            c = h.pt(s * 11.4 * k - 0.6 * rig.turn, 13.2)
            bun = cv.ellipse(c[0], c[1], 6.4 * h.k, 6.0 * h.k, self.m("hair"), t, form=2.0, lit=0.9, edge=EDGE_INK)
            if cv.scale * h.k >= 0.5:
                cv.fold([(c[0] - 3.4 * h.k, c[1] + 2.0 * h.k), (c[0] + 0.6 * h.k, c[1] + 1.0 * h.k), (c[0] + 2.0 * h.k, c[1] - 3.0 * h.k)], bun, -1)

    # ------------------------------------------------------------ outfit
    def leg_materials(self):
        return ("skin", "skin", "shoe")

    def leg_detail(self, cv: Canvas, rig: Rig, far: bool, leg: int, line: Line, radii: Sequence[float], tone: int) -> None:
        top = lerp2(line[2], line[3], 0.9)  # white knee boots, ribbon-laced
        boot = cv.ribbon([top, line[4], line[5]], (radii[3] + 0.6, radii[4] + 0.6, radii[5] + 0.8), self.m("shoe"), tone, form=1.7)
        self.cuff(cv, lerp2(line[2], line[3], 0.3), lerp2(top, line[4], 0.12), radii[3] + 1.4, radii[3] + 1.2, "frill", tone, form=1.0)
        if cv.scale >= 0.5:
            for k in (0.30, 0.52, 0.74):
                p = lerp2(top, line[5], k)
                cv.stroke([(p[0] - 1.8, p[1] + 1.0), (p[0] + 1.8, p[1] - 1.0)], self.m("ribbon"), tone, width=0.9, clip=boot)

    def shoe(self, cv: Canvas, rig: Rig, far: bool, mat: str, tone: int) -> int:
        f = self.foot_frame(rig, far)
        ln = 0.6 + 0.4 * rig.turn
        cv.poly(f.pts([(-3.4, -4.0), (-0.8, -4.0), (0.0, -2.4), (-3.4, -2.4)]), self.m("ribbon"), tone)
        cv.poly(f.pts([(1.4 * ln, -4.0), (7.4 * ln, -4.0), (7.4 * ln, -3.0), (0.6 * ln, -2.6)]), self.m("ribbon"), tone)
        return cv.shape(f.pts([corner(-3.2, -2.6), corner(1.0, -2.9), corner(7.2 * ln, -3.2), (6.2 * ln, -1.0), (2.8, 1.6), (-2.8, 1.6)]),
                        self.m(mat), tone, form=1.1)

    def lower_garment(self, cv: Canvas, rig: Rig, body: int) -> None:
        lines = self.lines(rig, "skirt", SKIRT)
        self.cloth(cv, lines, "frill", 2, form=1.6, scallop=1.8, cast=2.4)
        self.cloth(cv, [ln[:-1] for ln in lines], "bottom", 2, form=2.0, scallop=1.8, trim="frill", trim_w=1.4, cast=1.4)
        short = [[p for p in ln[:2]] + [lerp2(ln[1], ln[2], 0.15)] for ln in lines]
        self.cloth(cv, short, "ribbon", 2, form=1.4, scallop=1.6, folds=False, cast=1.2)

    def outfit(self, cv: Canvas, rig: Rig, body: int) -> None:
        cv.poly(rig.trunks([(-10, 22.6), (10, 22.6), (10, 30.0), (-10, 30.0)]), self.m("skin"), 2, clip=body)
        x = 0.4 + 1.6 * rig.turn
        cv.poly(rig.trunks([(x - 2.6, 23.0), (x + 2.6, 23.0), (x + 1.4, 8.0), (x - 1.4, 8.0)]), self.m("frill"), 2, clip=body)
        cv.stroke(rig.trunks([(-9.4, 22.2), (x, 20.6), (9.4, 22.4)]), self.m("frill"), 3, width=2.6, clip=body)
        lx, ly = rig.lag.get("body", (0.0, 0.0))
        c = rig.trunk(x, 20.6)
        self.bow(cv, (c[0] + lx * 0.3, c[1] + ly * 0.3), 4.4, "ribbon")
        self.sparkle(cv, c, 2.4, "gold", 3)
        neck = rig.trunk(0.6, 27.2)
        self.cuff(cv, (neck[0] - 3.2, neck[1]), (neck[0] + 3.2, neck[1] + 0.2), 0.9, 0.9, "ribbon", 2)

    def arm_detail(self, cv: Canvas, rig: Rig, far: bool, arm: int, line: Line, radii: Sequence[float], tone: int) -> None:
        sh, el = line[1], line[-3]
        c = lerp2(sh, el, 0.16)
        cv.ellipse(c[0], c[1], 5.0, 4.6, self.m("sleeve"), tone, form=1.6, cast=1.2)
        self.cuff(cv, lerp2(sh, el, 0.40), lerp2(sh, el, 0.56), 3.8, 4.0, "frill", tone, form=0.8)
        a, b = lerp2(line[-3], line[-1], 0.50), line[-1]
        cv.ribbon([a, b], (radii[-2] + 0.1, radii[-1] + 0.4), self.m("frill"), tone, form=1.0, on=arm)
        self.cuff(cv, lerp2(a, b, -0.15), lerp2(a, b, 0.12), radii[-2] + 1.0, radii[-2] + 0.9, "ribbon", tone)

    def hand(self, cv: Canvas, rig: Rig, far: bool, hand: Point, ang: float, tone: int) -> None:
        super().hand(cv, rig, far, hand, ang, tone)
        if rig.pose.ch("peace_f" if far else "peace_n") > 0.5:
            d = (math.sin(ang), -math.cos(ang))
            for a in (-0.35, 0.35):
                v = (d[0] * math.cos(a) - d[1] * math.sin(a), d[0] * math.sin(a) + d[1] * math.cos(a))
                cv.stroke([(hand[0] + d[0] * 2.0, hand[1] + d[1] * 2.0), (hand[0] + d[0] * 2.0 + v[0] * 5.0, hand[1] + d[1] * 2.0 + v[1] * 5.0)],
                          self.m("skin"), 3, width=1.3)

    # ------------------------------------------------------------ head
    def headwear(self, cv: Canvas, rig: Rig) -> None:
        h = rig.head
        self.strand(cv, rig, "ahoge", "hair", 1.2, belly=0.7, tone=3, form=0.6)
        for s, k in ((1, rig.far), (-1, 1.0)):
            c = h.pt(s * 11.6 * k - 0.6 * rig.turn, 8.0)
            self.bow(cv, c, 4.6 * h.k, "ribbon", rot=h.rot - s * 0.5, tone=2 if s < 0 else 1)
        self.sparkle(cv, h.pt(7.6 + rig.fx * 0.4, 7.4), 4.4 * h.k, "star", 2)
        ear = h.pt(-11.6, -1.0)  # headset
        if rig.pose.prop_f != "mic" and rig.pose.prop_n != "mic":
            cv.dot(ear[0], ear[1], 1.8 * h.k, self.m("gear"), 2)
            cv.stroke([ear, h.pt(-9.6, -7.0), h.pt(-4.6 + rig.fx * 0.5, -10.4)], self.m("gear"), 2, width=0.9)

    def held(self, cv: Canvas, rig: Rig, name: str, hand: Point, ang: float, far: bool) -> None:
        if name != "mic":
            return
        a = rig.pose.ch("mic", 0.1)
        tip, butt = self.rod(cv, hand, a, 5.4, 5.4, "gear", r=1.2, tone=2)
        cv.dot(tip[0], tip[1], 2.8, self.m("gear"), 3, form=0.9, cast=1.0)
        self.sparkle(cv, butt, 3.4, "star", 2)

    def front(self, cv: Canvas, rig: Rig) -> None:
        k = rig.pose.ch("sticks")
        if k > 0.5:  # hearts in the air at the high point
            c = rig.head.pt(rig.fx + 17.0, 9.0)
            m = self.m("ribbon")
            for s in (-1, 1):
                cv.dot(c[0] + s * 1.9, c[1] + 1.4, 2.4, m, 3)
            cv.poly([(c[0] - 4.0, c[1] + 0.8), (c[0] + 4.0, c[1] + 0.8), (c[0], c[1] - 4.4)], m, 3)


STANCE = REST.but(
    turn=0.30, dx=-1.0, lean=-0.03, bend=-0.05, twist=0.4, head_tilt=0.11, arm_n=(-0.66, 1.62), arm_f=(0.95, 2.05), arm_f_front=True,
    leg_n=(-0.06, 0.0), leg_f=(0.24, 0.42), foot_f=-0.24, x={"peace_f": 1.0},
)
WALK = mo.Gait(stride=21.0, period=0.78, knee=9.0, bob=2.2, sway=1.0, swing=0.55, elbow=0.95, twist=1.2, lean=0.0, head=0.06)


_HIGH = REST.but(
    turn=0.22, dx=-2.4, lean=0.02, bend=-0.16, twist=0.9, head_tilt=-0.12, shrug=0.4, arm_n=(0.52, 2.10), prop_n="mic", arm_f=(2.62, 0.10),
    arm_f_front=True, leg_n=(-0.08, 0.0), leg_f=(0.50, 0.95), foot_f=-0.5, x={"mic": -0.35, "sticks": 1.0, "peace_f": 1.0},
)
_LOW = REST.but(
    turn=0.34, dx=2.6, crouch=4.0, lean=0.08, bend=0.08, twist=-0.8, head_tilt=0.14, arm_n=(0.52, 2.05), prop_n="mic", arm_f=(1.75, -0.35),
    arm_f_front=True, leg_n=(-0.44, 0.10), leg_f=(0.16, 0.06), x={"mic": -0.30, "sticks": 0.0},
)


@mo.motion(period=1.9, steps=40, expression="sing")
def signature(p: float) -> Pose:
    return keyed(p, [(0.0, _HIGH, mo.snap), (0.24, _HIGH.but(dy=-0.8)), (0.5, _LOW, mo.snap), (0.74, _LOW.but(dy=-0.8))], loop=True)


_POSES = (
    REST.but(turn=0.24, dx=-2.0, bend=-0.06, twist=0.6, head_tilt=0.14, arm_n=(-0.68, 1.66), arm_f=(1.30, 2.10), arm_f_front=True, leg_n=(-0.06, 0.0),
             leg_f=(0.34, 0.80), foot_f=-0.4, expression="wink", x={"peace_f": 1.0}),
    REST.but(turn=0.30, dx=2.0, bend=0.06, twist=-0.6, head_tilt=-0.14, arm_n=(-1.30, -2.10), arm_f=(0.68, -1.66), arm_f_front=True, leg_n=(-0.34, -0.80),
             leg_f=(0.06, 0.0), foot_n=-0.4, expression="joy", x={"peace_n": 1.0}),
)


@mo.motion(period=2.4, steps=48, expression="wink")
def quirk(p: float) -> Pose:
    a, b = _POSES
    return keyed(p, [(0.0, a, mo.snap), (0.34, a.but(dy=-0.5)), (0.5, b, mo.snap), (0.84, b.but(dy=-0.5))], loop=True)


_STEPS = (
    _HIGH.but(x={"mic": -0.35, "peace_f": 1.0}),
    REST.but(turn=0.20, crouch=5.0, bend=0.06, head_dy=-1.0, arm_n=(0.52, 2.05), prop_n="mic", arm_f=(1.10, 1.70), arm_f_front=True,
             leg_n=(-0.26, 0.05), leg_f=(0.28, 0.05), x={"mic": -0.3}),
    REST.but(turn=0.24, dx=3.0, bend=0.14, twist=-0.9, head_tilt=0.14, arm_n=(0.52, 2.10), prop_n="mic", arm_f=(0.70, -1.50), arm_f_front=True,
             leg_n=(-0.40, -0.75), leg_f=(0.14, 0.0), foot_n=-0.4, x={"mic": -0.3}),
    REST.but(turn=0.20, crouch=5.0, bend=0.06, head_dy=-1.0, arm_n=(0.52, 2.05), prop_n="mic", arm_f=(2.10, 0.90), arm_f_front=True,
             leg_n=(-0.26, 0.05), leg_f=(0.28, 0.05), x={"mic": -0.3}),
)


register(
    CharacterDef(
        id="idol",
        name="Starlight Idol",
        tagline="Twin-bun pop idol with a star mic who turns every stage into an encore",
        home_scene="festival",
        figure=Idol,
        materials=[
            M("hair", (255, 212, 92)),
            M("iris", (54, 150, 255)),
            M("top", (255, 116, 178)),
            M("sleeve", (255, 116, 178)),
            M("bottom", (255, 132, 190)),
            M("frill", (255, 246, 252), value_span=0.2),
            M("ribbon", (240, 44, 124)),
            M("legwear", (255, 246, 250), value_span=0.18),
            M("shoe", (252, 244, 255), value_span=0.24),
            M("gold", (255, 208, 84)),
            M("gear", (70, 58, 108)),
            M("star", (255, 232, 120), emissive=True),
        ],
        motions=mo.repertoire(
            STANCE, WALK,
            idle=mo.idle_from(STANCE, period=5.6, sway=1.3, glance=0.9),
            dance=mo.dance_from(_STEPS, period=1.8),
            signature=signature,
            quirk=quirk,
        ),
        traits=Traits(energy=0.85, sociability=0.95, playfulness=0.8, focus=0.5, shyness=0.05),
        accent=(255, 128, 206),
        vfx="spotlight",
        quirk="practises idol poses and waves to the crowd",
        signature="Spotlight Encore",
        chatter=("Thank you all~!", "Encore! Encore!", "Wave your glowsticks!", "Love & sparkle~!", "Ready, set, sing!"),
    )
)
