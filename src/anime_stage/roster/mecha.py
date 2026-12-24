"""Chibi Mecha: a pocket super-robot built like the big ones. V-fin, pauldrons, boosters."""

from __future__ import annotations

import math
from typing import Dict, List

from anime_stage.engine import motion as mo
from anime_stage.engine.figure import Anchor, Frame, Humanoid, Rig, corner, lerp2
from anime_stage.engine.physics import Strand
from anime_stage.engine.pose import REST, Pose, keyed, wave
from anime_stage.engine.raster import EDGE_INK, EDGE_NONE, Canvas, Point
from anime_stage.roster import M, CharacterDef, Traits, register

EYES = {  # LED patterns behind the visor, for the near eye (the nose is on the right)
    "open": (".###.", ".###.", ".###.", ".###."),
    "happy": ("..#..", ".#.#.", "#...#"),
    "closed": (".....", ".....", "#####"),
    "asleep": (".....", ".....", "#####"),
    "half": (".....", ".###.", ".###."),
    "sleepy": (".....", ".....", ".###."),
    "focused": ("##...", ".###.", "..###"),
    "angry": ("##...", "####.", ".####"),
    "star": ("..#..", ".###.", "#####", ".###.", "..#.."),
    "wide": ("#####", "#...#", "#...#", "#####"),
    "teary": (".....", ".####", "####.", ".#..."),
}


class Mecha(Humanoid):
    aspect = 1.5
    default_expression = "neutral"
    lower = "none"
    sh_w = 13.0
    hip_w = 8.4
    foot_h = 5.4
    shin = 18.0
    thigh = 16.4
    torso_len = 27.0
    arm_u = 12.6
    arm_l = 12.4
    neck_len = 1.0
    head_r = 11.0
    strands = {
        "jet_n": Strand(26, nodes=5, root=5.0, tip=2.2, damp=0.30, drag=1.6, wind=0.3),
        "jet_f": Strand(26, nodes=5, root=5.0, tip=2.2, damp=0.30, drag=1.6, wind=0.3),
    }

    def anchors(self, rig: Rig) -> Dict[str, Anchor]:
        a, b = rig.trunk(-10.5, 13.0), rig.trunk(4.0, 13.0)
        return {"jet_n": (a[0], a[1], -0.25 - rig.lean_up), "jet_f": (b[0], b[1], -0.05 - rig.lean_up)}

    # ------------------------------------------------------------ boosters
    def back(self, cv: Canvas, rig: Rig) -> None:
        burn = rig.pose.ch("burn", 0.18)
        for name, u in (("jet_f", 4.0), ("jet_n", -10.5)):
            line = rig.soft[name]
            n = 2 + int(round(2 * min(1.0, burn + 0.2)))
            flame = [(p[0], p[1]) for p in line[: n + 1]]
            wide = 1.6 + 1.9 * burn
            cv.ribbon(flame, [wide * (1.0 - i / n) + (0.55 * wide * math.sin(i / n * math.pi)) for i in range(n + 1)],
                      self.m("flame"), 1, edge=EDGE_NONE)
            core = flame[: max(2, n)]
            cv.ribbon(core, [wide * 0.55 * (1.0 - i / (len(core) - 1)) for i in range(len(core))], self.m("flame"), 4,
                      edge=EDGE_NONE)
            t = 2 if u < 0 else 1
            cv.poly(rig.trunks([(u - 3.4, 12.0), (u + 3.4, 12.0), (u + 2.6, 16.5), (u - 2.6, 16.5)]), self.m("joint"), t)
            cv.shape(rig.trunks([corner(u - 4.6, 15.6), corner(u + 4.6, 15.6), (u + 5.0, 26.0), (u, 30.0), (u - 5.0, 26.0)]),
                     self.m("armor"), t, form=2.0)
        # Swept wing binders.
        lift = rig.pose.ch("wing")
        for s, k, t in ((1, rig.far, 1), (-1, 1.0, 2)):
            c = rig.trunk(s * 8.0, 22.0)
            f = Frame(c, s * (0.55 - 0.75 * lift) - rig.lean_up)
            wing = cv.shape(f.pts([corner(0, -3.0), corner(0, 4.4), (s * 12.0 * k, 8.0), corner(s * 30.0 * k, 13.0),
                                   corner(s * 21.0 * k, 2.0), corner(s * 24.0 * k, -3.6), corner(s * 10.0 * k, -2.6)]),
                            self.m("blue"), t, form=1.8)
            cv.poly(f.pts([(s * 15.0 * k, 14.0), (s * 32.0 * k, 14.0), (s * 32.0 * k, 8.4), (s * 15.0 * k, 4.6)]), self.m("red"), t,
                    clip=wing)

    def hair_back(self, cv: Canvas, rig: Rig) -> None:
        pass

    # ------------------------------------------------------------ limbs
    def leg(self, cv: Canvas, rig: Rig, far: bool) -> int:
        a, b, c = (rig.hip_f, rig.knee_f, rig.ank_f) if far else (rig.hip_n, rig.knee_n, rig.ank_n)
        t = 1 if far else 2
        f = self.foot_frame(rig, far)
        ln = 0.62 + 0.38 * rig.turn
        cv.poly(f.pts([(-6.0, -5.4), (10.4 * ln, -5.4), (10.4 * ln, -3.8), (-6.0, -3.8)]), self.m("gear"), t)
        cv.shape(f.pts([corner(-5.8, -4.0), corner(10.0 * ln, -4.0), (9.2 * ln, -1.0), corner(5.0 * ln, 2.0), corner(-4.8, 2.0)]),
                 self.m("red"), t, form=1.6)
        thigh = cv.ribbon([a, lerp2(a, b, 0.5), b], (4.0, 3.8, 3.2), self.m("joint"), t, form=1.6, cast=1.2 if not far else 0.0)
        self.cuff(cv, lerp2(a, b, 0.05), lerp2(a, b, 0.66), 5.2, 4.6, "armor", t, form=2.0)
        ang = math.atan2(c[0] - b[0], b[1] - c[1])
        s = Frame(b, ang)
        shin = cv.shape(s.pts([corner(-4.2, 1.5), corner(4.4, 1.5), (5.4, -6.0), corner(7.4, -self.shin + 0.6), corner(-7.0, -self.shin + 0.6),
                               (-6.2, -7.0)]), self.m("armor"), t, form=2.4, cast=1.6 if not far else 0.0)
        cv.poly(s.pts([(-9, -self.shin + 4.2), (9, -self.shin + 4.2), (9, -self.shin), (-9, -self.shin)]), self.m("blue"), t, clip=shin)
        if cv.scale >= 0.5:
            cv.fold(s.pts([(1.0, -4.0), (2.0, -self.shin + 5.0)]), shin, -1)
        cv.shape(s.pts([corner(-3.8, -1.6), corner(0.6, -4.6), corner(4.8, -1.6), (4.4, 3.4), (0.4, 5.2), (-3.6, 3.4)]), self.m("blue"), t,
                 form=1.4, cast=1.2)
        return thigh

    def arm(self, cv: Canvas, rig: Rig, far: bool) -> None:
        sh, el, hand = (rig.sh_f, rig.el_f, rig.hand_f) if far else (rig.sh_n, rig.el_n, rig.hand_n)
        ang = rig.arm_f_ang if far else rig.arm_n_ang
        front = rig.pose.arm_f_front if far else rig.pose.arm_n_front
        t = 2 if front else 1
        prop = rig.pose.prop_f if far else rig.pose.prop_n
        if prop:
            self.held(cv, rig, prop, hand, ang, far)
        cv.ribbon([sh, lerp2(sh, el, 0.5), el], (3.2, 3.0, 2.8), self.m("joint"), t, form=1.4, cast=1.2)
        f = Frame(el, ang)
        ln = self.arm_l
        cv.shape(f.pts([(-2.8, -ln + 1.0), (2.8, -ln + 1.0), (3.4, -ln - 3.0), (1.8, -ln - 5.4), (-2.0, -ln - 5.2), (-3.4, -ln - 2.4)]),
                 self.m("gear"), t, form=1.0)
        arm = cv.shape(f.pts([corner(-3.0, 2.0), corner(3.0, 2.0), (4.6, -3.0), corner(5.4, -ln + 1.0), corner(-5.4, -ln + 1.0),
                              (-4.6, -3.0)]), self.m("armor"), t, form=2.0, cast=1.8 if front else 0.0)
        cv.poly(f.pts([(-7, -ln + 4.2), (7, -ln + 4.2), (7, -ln + 0.4), (-7, -ln + 0.4)]), self.m("red"), t, clip=arm)
        s = Frame(sh, (rig.pose.arm_f if far else rig.pose.arm_n)[0] * 0.55)
        side = 1.0 if far else -1.0
        pad = cv.shape(s.pts([corner(-side * 4.6, 4.2), (0.0, 7.2), (side * 6.2, 5.0), corner(side * 8.6, -3.4), corner(-side * 4.4, -5.0)]),
                       self.m("armor"), t, form=2.2, cast=2.0 if front else 0.0)
        cv.poly(s.pts([(side * 12, -1.0), (-side * 9, -2.8), (-side * 9, -6.6), (side * 12, -5.4)]), self.m("blue"), t, clip=pad)

    # ------------------------------------------------------------ body
    def neck(self, cv: Canvas, rig: Rig) -> None:
        cv.ribbon([rig.trunk(0.4, 22.0), rig.head.pt(0.0, -6.0)], (3.4, 3.4), self.m("joint"), 1)

    def torso(self, cv: Canvas, rig: Rig) -> int:
        cv.poly(rig.trunks([(-5.4, 2.0), (5.4, 2.0), (6.0, 14.0), (-6.0, 14.0)]), self.m("joint"), 1)
        for u in (-1.0, 1.0):  # hip armour hangs in plates
            k = rig.pose.ch("plate") * 0.6
            cv.shape(rig.trunks([corner(u * 1.2, 5.0), corner(u * 8.6, 5.4), (u * (10.0 + k), 0.0), corner(u * (8.8 + k), -5.4),
                                 corner(u * 2.0, -4.0)]), self.m("armor"), 2, form=1.8, cast=1.4)
        cv.poly(rig.trunks([(-3.0, 6.0), (3.4, 6.0), (2.2, -4.6), (-1.6, -4.6)]), self.m("red"), 2, form=1.2)
        self.cuff(cv, rig.trunk(-7.4, 6.4), rig.trunk(7.6, 6.4), 1.5, 1.5, "gold", 2)
        chest = cv.shape(rig.trunks([corner(-6.0, 10.4), (-10.2, 13.0), (-13.0, 20.0), corner(-11.4, 26.4), corner(11.4, 26.4), (13.0, 20.0),
                                     (10.2, 13.0), corner(6.4, 10.4)]), self.m("blue"), 2, form=2.8, cast=2.0)
        x = 1.6 * rig.turn
        cv.poly(rig.trunks([(x - 3.6, 27.0), (x + 4.4, 27.0), (x + 2.8, 10.0), (x - 2.0, 10.0)]), self.m("armor"), 2, clip=chest)
        for u in (-1.0, 1.0):  # vents
            for j in range(2):
                y = 21.8 - j * 3.0
                cv.stroke(rig.trunks([(x + u * 5.0, y), (x + u * 9.6, y + 0.8)]), self.m("gold"), 2 - j, width=1.6, clip=chest)
        c = rig.trunk(x + 0.4, 18.6)
        cv.dot(c[0], c[1], 2.4, self.m("visor"), 2 + int(rig.pose.ch("core") > 0.4))
        return chest

    def lower_garment(self, cv: Canvas, rig: Rig, body: int) -> None:
        pass

    # ------------------------------------------------------------ head
    def head(self, cv: Canvas, rig: Rig) -> int:
        h, t = rig.head, rig.turn
        x = rig.fx * 0.5
        cv.poly(h.pts([(-9.4 - t, 4.0), (-13.4 - t, 6.0), (-13.4 - t, -5.0), (-9.4 - t, -7.0)]), self.m("blue"), 2, form=1.2)
        cv.poly(h.pts([(9.4, 4.0), (12.2 - t, 5.6), (12.2 - t, -5.0), (9.4, -7.0)]), self.m("blue"), 1)
        helm = cv.shape(h.pts([(-10.6, 0.0), (-10.4, 7.4), (-5.4, 12.4), (1.0, 13.4), (6.8, 11.8), (10.6, 7.0), (10.8, 0.0),
                               corner(9.8 + 0.4 * x, -7.6), corner(4.6 + x, -12.4), corner(-3.2 + x, -12.4), corner(-9.6 + 0.6 * x, -7.6)]),
                        self.m("armor"), 2, form=2.4, cast=2.4, edge=EDGE_INK)
        cv.poly(h.pts([(-12.0, 3.2), (13.0, 3.2), (13.0, -5.8), (6.4 + x, -7.4), (-3.4 + x, -7.4), (-12.0, -5.8)]), self.m("gear"), 1, clip=helm)
        cv.poly(h.pts([(-2.0 + x, -8.2), (4.6 + x, -8.2), (3.4 + x, -13.0), (-0.8 + x, -13.0)]), self.m("red"), 2, clip=helm)
        cv.poly(h.pts([(-1.8 + x * 0.6, 14.0), (3.4 + x * 0.6, 14.0), (3.0 + x * 0.8, 5.0), (-1.0 + x * 0.8, 5.0)]), self.m("red"), 2, clip=helm)
        return helm

    def face(self, cv: Canvas, rig: Rig, head: int) -> None:
        pass

    def brows(self, cv: Canvas, rig: Rig) -> None:
        pass

    def hair_front(self, cv: Canvas, rig: Rig, head: int) -> None:
        pass

    def eyes(self, cv: Canvas, rig: Rig, head: int) -> None:
        """Two LED eyes behind the visor; they show moods like a display."""
        state = rig.expr.eyes
        if rig.blink and rig.expr.blinks:
            state = "closed" if rig.blink == "closed" else "half"
        u = cv.scale * rig.head.k
        legend = {"#": (self.m("visor"), 2)}
        for side in (-1, 1):
            st = {"wink": "happy" if side < 0 else "open"}.get(state, state)
            rows = EYES.get(st, EYES["open"])
            if side > 0:
                rows = tuple(r[::-1] for r in rows)
            col, row = cv.pixel(*rig.head.pt(rig.fx * 0.72 + side * 5.0, -1.2))
            if u < 0.62:  # tiny: a bright dash per eye
                dash = {"happy": ("##",), "closed": ("##",), "asleep": ("##",)}.get(st, ("##", "##"))
                cv.stamp(col - 1, row - 1, dash, legend, on=head)
                continue
            k = max(1, int(round(u * 0.9)))
            big: List[str] = []
            for r in rows:
                big += ["".join(ch * k for ch in r)] * k
            cv.stamp(col - len(big[0]) // 2, row - len(big) // 2, big, legend, on=head)

    def headwear(self, cv: Canvas, rig: Rig) -> None:
        h, x = rig.head, rig.fx * 0.7
        for s, k in ((1, 0.55 + 0.45 * rig.far), (-1, 1.0)):
            cv.poly(h.pts([(x + s * 1.0, 6.0), (x + s * 2.4, 9.4), (x + s * 15.4 * k, 20.0), (x + s * 8.0 * k, 8.4)]), self.m("gold"),
                    3 if s < 0 else 2, edge=EDGE_INK, cast=1.4)
        cv.poly(h.pts([(x - 2.4, 9.8), (x + 2.6, 9.8), (x + 1.8, 5.4), (x + 0.1, 3.6), (x - 1.6, 5.4)]), self.m("red"), 2)

    def held(self, cv: Canvas, rig: Rig, name: str, hand: Point, ang: float, far: bool) -> None:
        if name != "saber":
            return
        d = rig.pose.ch("blade")
        s, c = math.sin(d), math.cos(d)
        ln = 40.0 * rig.pose.ch("lit", 1.0)
        cv.ribbon([(hand[0] - s * 5.0, hand[1] - c * 5.0), (hand[0] + s * 4.0, hand[1] + c * 4.0)], (1.6, 1.6), self.m("gear"), 3)
        if ln > 3.0:
            a, b = (hand[0] + s * 4.0, hand[1] + c * 4.0), (hand[0] + s * (4.0 + ln), hand[1] + c * (4.0 + ln))
            cv.ribbon([a, lerp2(a, b, 0.5), b], (2.2, 2.3, 1.0), self.m("beam"), 1, edge=EDGE_NONE)
            cv.ribbon([a, lerp2(a, b, 0.5), lerp2(a, b, 0.96)], (0.9, 1.0, 0.4), self.m("beam"), 4, edge=EDGE_NONE)


STANCE = REST.but(
    turn=0.46, crouch=0.5, lean=-0.03, bend=0.0, twist=0.2, head_tilt=0.0, head_dy=0.2, arm_n=(-0.52, 0.80), arm_f=(0.50, 0.62),
    leg_n=(-0.30, 0.02), leg_f=(0.30, 0.10),
)
WALK = mo.Gait(stride=22.0, period=1.02, contact=0.63, knee=8.0, height=33.4, bob=1.6, lean=0.03, bend=0.0, swing=0.42, elbow=0.70,
               twist=1.0, head=0.0)


def _hum(pose: Pose, p: float) -> Pose:
    return pose.plus(burn=0.14 + 0.08 * wave(p * 8.0), core=max(0.0, wave(p * 4.0)), wing=0.06 * wave(p * 2.0))


def _dash(p: float) -> Pose:
    """Skims over the floor on its boosters."""
    s = wave(p)
    return REST.but(
        turn=0.95, airborne=True, lift=2.0 + 0.8 * s, lean=0.52, bend=-0.06, head_tilt=-0.34, arm_n=(-1.05, -0.20 + 0.04 * s),
        arm_f=(1.30, 0.30), arm_f_front=True, leg_n=(-0.62, 0.30 + 0.05 * s), leg_f=(-0.10, 0.90), foot_n=-0.4, foot_f=-0.4,
        x={"burn": 1.0 + 0.15 * wave(p * 3.0), "wing": 1.0, "core": 1.0},
    )


_READY = REST.but(
    turn=0.50, crouch=3.0, lean=-0.10, bend=-0.10, twist=-1.0, arm_f=(2.60, 0.35), arm_f_front=True, prop_f="saber", arm_n=(-0.80, 1.10),
    leg_n=(-0.40, 0.10), leg_f=(0.36, 0.30), x={"blade": -0.72, "burn": 0.3, "wing": 0.6, "lit": 1.0, "core": 1.0},
)
_SLASH = REST.but(
    turn=0.75, dx=5.0, crouch=6.0, lean=0.26, bend=0.12, twist=1.4, arm_f=(1.05, 0.10), arm_f_front=True, prop_f="saber", arm_n=(-1.30, 0.40),
    leg_n=(-0.66, 0.05), leg_f=(0.46, 0.66), x={"blade": 2.05, "burn": 1.1, "wing": 1.0, "lit": 1.0, "core": 1.0},
)
_POINT = REST.but(
    turn=0.60, dx=1.0, crouch=1.5, lean=0.0, twist=0.6, arm_f=(1.62, 0.02), arm_f_front=True, prop_f="saber", arm_n=(-0.70, 1.30),
    leg_n=(-0.36, 0.05), leg_f=(0.34, 0.16), x={"blade": 1.35, "burn": 0.4, "wing": 0.4, "lit": 1.0, "core": 0.0},
)


@mo.motion(period=1.8, steps=38, expression="fierce")
def signature(p: float) -> Pose:
    return keyed(p, [(0.0, _READY, mo.snap), (0.22, _READY.but(crouch=4.0, dx=-2.0)), (0.32, _SLASH, mo.rush), (0.46, _SLASH.but(dx=6.0)),
                     (0.62, _POINT, mo.snap), (0.82, _POINT)], loop=True)


@mo.motion(period=3.0, steps=36, expression="focused")
def quirk(p: float) -> Pose:
    """Diagnostics: turns the wrists, checks each side, all lights blinking."""
    s = wave(p)
    return REST.but(
        turn=0.40 + 0.20 * s, lean=-0.02, head_tilt=0.05 * s, look=s, arm_n=(-0.40, 1.55 + 0.25 * wave(p * 2.0)),
        arm_f=(0.55, 1.35 - 0.25 * wave(p * 2.0)), arm_f_front=True, leg_n=(-0.28, 0.02), leg_f=(0.28, 0.06),
        x={"core": max(0.0, wave(p * 6.0)), "wing": 0.7 * max(0.0, wave(p * 2.0)), "burn": 0.15 + 0.4 * mo.pulse(p, 0.5, 0.1)},
    )


@mo.motion(period=1.2, steps=26, expression="excited")
def special(p: float) -> Pose:
    s = wave(p)
    return REST.but(
        turn=0.40, airborne=True, lift=4.0 + 2.0 * s, lean=0.02, bend=-0.14, head_tilt=-0.08, arm_n=(-1.25, 1.00), arm_f=(2.85, 0.05),
        arm_f_front=True, leg_n=(-0.16, 0.30), leg_f=(0.40, 1.15), foot_n=-0.5, foot_f=-0.4,
        x={"burn": 1.2 + 0.2 * wave(p * 4.0), "wing": 1.0, "core": 1.0},
    )


def _air(pose: Pose, p: float) -> Pose:
    return pose.plus(burn=1.1 * mo.plateau(p, 0.16, 0.66, 0.06) + 0.15, wing=mo.plateau(p, 0.16, 0.74, 0.08), core=0.0)


def _still(pose: Pose, p: float) -> Pose:
    return pose.plus(burn=0.0, wing=-0.3, core=float(p < 0.5))


_ROBOT = (
    REST.but(turn=0.2, crouch=1.0, arm_n=(-1.55, 1.55), arm_f=(1.55, 1.55), arm_f_front=True, head_tilt=-0.10, leg_n=(-0.28, 0.0),
             leg_f=(0.28, 0.0)),
    REST.but(turn=0.2, crouch=5.0, twist=1.2, arm_n=(-1.55, -1.55), arm_f=(1.55, -1.55), arm_f_front=True, head_tilt=0.10, leg_n=(-0.34, 0.05),
             leg_f=(0.34, 0.05)),
    REST.but(turn=0.2, crouch=1.0, arm_n=(-1.55, -1.55), arm_f=(1.55, 1.55), arm_f_front=True, dx=-2.0, leg_n=(-0.28, 0.0), leg_f=(0.32, 0.4)),
    REST.but(turn=0.2, crouch=5.0, twist=-1.2, arm_n=(-1.55, 1.55), arm_f=(1.55, -1.55), arm_f_front=True, dx=2.0, leg_n=(-0.34, 0.05),
             leg_f=(0.34, 0.05)),
)


register(
    CharacterDef(
        id="mecha",
        name="Chibi Mecha",
        tagline="Pocket super-robot with a jet pack, LED visor and beam saber",
        home_scene="cyber",
        figure=Mecha,
        materials=[
            M("skin", (236, 240, 250), value_span=0.24),
            M("armor", (242, 245, 254), value_span=0.30),
            M("blue", (44, 100, 226)),
            M("red", (234, 48, 66)),
            M("gold", (255, 206, 70)),
            M("joint", (104, 112, 148)),
            M("gear", (36, 40, 70)),
            M("top", (44, 100, 226)),
            M("sleeve", (242, 245, 254), value_span=0.30),
            M("visor", (90, 255, 200), emissive=True),
            M("beam", (255, 96, 186), emissive=True),
            M("flame", (110, 214, 255), emissive=True),
        ],
        motions=mo.repertoire(
            STANCE, WALK,
            idle=mo.extend(mo.idle_from(STANCE, period=5.0, sway=0.4, glance=0.9), _hum),
            dance=mo.extend(mo.dance_from(_ROBOT, period=2.0, expression="joy"), _hum),
            dash=mo.Motion(_dash, 0.5, 12, True, "focused", travel=100.0),
            jump=mo.extend(mo.jump, _air),
            sleep=mo.extend(mo.sleep, _still),
            signature=signature,
            quirk=quirk,
            special=special,
        ),
        traits=Traits(energy=0.75, sociability=0.55, playfulness=0.5, focus=0.7, shyness=0.15),
        accent=(90, 210, 255),
        vfx="thrusters",
        quirk="runs a diagnostics scan",
        signature="Jet Boost Saber",
        chatter=("BEEP BOOP.", "Systems: OK!", "Target locked.", "Boost ready!", "01101000 01101001"),
    )
)
