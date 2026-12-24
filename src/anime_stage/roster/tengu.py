"""Crow Tengu: lord of the mountain wind, with wings wider than she is tall."""

from __future__ import annotations

import math
from typing import Dict, List, Sequence

from anime_stage.engine import motion as mo
from anime_stage.engine.figure import Anchor, Humanoid, Line, Rig, corner, lerp2
from anime_stage.engine.physics import Strand, fan
from anime_stage.engine.pose import REST, Pose, keyed, wave
from anime_stage.engine.raster import EDGE_INK, Canvas, Point
from anime_stage.roster import CharacterDef, M, Traits, register

QUILLS = 5


class Tengu(Humanoid):
    headroom = 64.0
    lower = "pants"
    eye_slant = 0.6
    default_expression = "smug"
    foot_h = 9.0  # on one-toothed geta
    shin = 17.4
    thigh = 17.4
    leg_r = (5.6, 5.0, 2.9)
    fringe_pts = (
        (12.8, 1.0), (13.0, -7.5), (10.2, 2.4), (8.2, -1.8), (4.6, 4.0), (1.4, -2.6), (-1.0, 4.4), (-5.6, -0.4),
        (-8.0, 3.0), (-13.2, -7.0), (-13.2, 1.0),
    )
    strands = {
        **{f"quill_{s}{i}": Strand(length, nodes=5, root=8.0 - 0.6 * i, tip=4.6 - 0.35 * i, damp=0.34, drag=0.8, wind=0.3)
           for s in "nf" for i, length in enumerate((20.0, 27.0, 33.0, 37.0, 38.0))},
        **fan("hair", 4, Strand(20, nodes=5, root=4.6, tip=2.0, damp=0.24, hook=-0.6, drag=1.8)),
        "sash": Strand(22, nodes=6, root=3.6, tip=1.6, damp=0.22, drag=1.8),
        **fan("vest", 3, Strand(17, nodes=4, root=5.0, tip=2.4, damp=0.28, drag=1.6)),
    }

    # ------------------------------------------------------------ wings
    def wing_bones(self, rig: Rig, far: bool) -> List[Point]:
        """Shoulder, wrist and tip of a wing; `wing` = 0 folded .. 1 spread, `flap` beats them."""
        s = 1.0 if far else -1.0
        k = rig.far if far else 1.0
        o, flap = rig.pose.ch("wing"), rig.pose.ch("flap")
        root = rig.trunk(s * 4.0, 21.0)
        up = 0.62 - 0.10 * o + 0.55 * flap - rig.lean_up * (0.4 if far else -0.4)
        a = (root[0] + s * math.cos(up) * (13.0 + 7.0 * o) * k, root[1] + math.sin(up) * (15.0 + 5.0 * o))
        out = (-0.75 + 1.05 * o) + 0.75 * flap
        b = (a[0] + s * math.cos(out) * (7.0 + 13.0 * o) * k, a[1] + math.sin(out) * (12.0 + 8.0 * o))
        return [root, a, b]

    def anchors(self, rig: Rig) -> Dict[str, Anchor]:
        out: Dict[str, Anchor] = {}
        o = rig.pose.ch("wing")
        for far, side in ((False, "n"), (True, "f")):
            s = 1.0 if far else -1.0
            root, a, b = self.wing_bones(rig, far)
            for i in range(QUILLS):
                u = i / (QUILLS - 1)
                p = lerp2(root, a, 0.35 + 1.3 * u) if u < 0.5 else lerp2(a, b, (u - 0.5) * 2.0)
                out[f"quill_{side}{i}"] = (p[0], p[1], s * (0.10 + 0.22 * u + o * (0.10 + 1.35 * u)))
        for i in range(4):
            out[f"hair{i}"] = self.hang_off_head(rig, -10.0 + 18.0 * i / 3 - rig.turn, -4.0, -0.75 + 1.25 * i / 3)
        out["sash"] = (*rig.trunk(-4.0, 6.0), -0.25)
        for i, u in enumerate((-6.6, 0.0, 6.6)):
            p = rig.trunk(u, 8.0)
            out[f"vest{i}"] = (p[0], p[1], (-0.22, 0.0, 0.22)[i] - rig.lean * 0.4)
        return out

    def wing(self, cv: Canvas, rig: Rig, far: bool) -> None:
        side, tone = ("f", 1) if far else ("n", 2)
        for i in range(QUILLS - 1, -1, -1):  # long flight feathers, the outermost at the back
            line = rig.soft[f"quill_{side}{i}"].tolist()
            cv.ribbon(line, (2.6, 3.7, 3.8, 3.0, 0.3), self.m("wing"), tone if i % 2 else max(0, tone - 1), form=1.4)
        root, a, b = self.wing_bones(rig, far)
        s = 1.0 if far else -1.0
        for u in (0.15, 0.40, 0.65, 0.90):  # short coverts over their roots
            p = lerp2(root, a, u * 1.25) if u < 0.7 else lerp2(a, b, 0.55)
            q = (p[0] + s * 3.0, p[1] - 11.0)
            cv.ribbon([p, lerp2(p, q, 0.5), q], (3.4, 3.2, 0.3), self.m("covert"), tone, form=1.2)
        cv.ribbon([root, a, b], (2.4, 3.2, 1.4), self.m("covert"), tone, form=1.4, lit=0.7)

    # ------------------------------------------------------------ behind
    def back(self, cv: Canvas, rig: Rig) -> None:
        self.wing(cv, rig, far=True)
        self.wing(cv, rig, far=False)

    def hair_back(self, cv: Canvas, rig: Rig) -> None:
        for i in (0, 3, 1, 2):
            self.strand(cv, rig, f"hair{i}", "hair", 4.2, belly=1.4, tone=1, form=1.6)
        self.hair_mass(cv, rig, drop=5.0)

    # ------------------------------------------------------------ outfit
    def leg_radii(self):
        return (6.2, 6.6, 6.8, 6.2, 3.4, 2.9)  # baggy trousers, tied below the knee

    def leg_detail(self, cv: Canvas, rig: Rig, far: bool, leg: int, line: Line, radii: Sequence[float], tone: int) -> None:
        a = lerp2(line[3], line[4], 0.45)
        cv.ribbon([a, line[4], line[5]], (4.2, 3.7, 3.1), self.m("legwear"), tone, form=1.5, on=leg)
        self.cuff(cv, lerp2(a, line[4], -0.12), lerp2(a, line[4], 0.22), 5.0, 4.4, "obi", tone, on=leg)

    def shoe(self, cv: Canvas, rig: Rig, far: bool, mat: str, tone: int) -> int:
        f = self.foot_frame(rig, far)
        ln = 0.62 + 0.38 * rig.turn
        cv.poly(f.pts([(-1.0, -9.0), (3.8, -9.0), (3.8, -4.6), (-1.0, -4.6)]), self.m("wood"), max(0, tone - 1))
        cv.poly(f.pts([(-4.6, -5.4), (8.6 * ln, -5.4), (8.6 * ln, -3.6), (-4.6, -3.6)]), self.m("wood"), tone)
        foot = cv.shape(f.pts([corner(-3.2, -3.8), corner(7.2 * ln, -3.8), (6.0 * ln, -1.8), (2.6, 1.0), (-2.8, 1.0)]), self.m("legwear"), tone,
                        form=1.0)
        cv.stroke(f.pts([(1.4, 0.6), (4.6 * ln, -3.6)]), self.m("cap"), tone, width=1.2, clip=foot)
        return foot

    def lower_garment(self, cv: Canvas, rig: Rig, body: int) -> None:
        super().lower_garment(cv, rig, body)
        self.cloth(cv, self.lines(rig, "vest", 3), "vest", 2, form=1.8, scallop=-1.0, trim="gold", trim_w=1.3, cast=1.8)

    def outfit(self, cv: Canvas, rig: Rig, body: int) -> None:
        self.collar(cv, rig, body, "vest", depth=11.0, width=2.8, spread=4.0)
        self.band(cv, rig, 5.0, 10.4, "obi", body)
        self.streamer(cv, rig, "sash", "obi", 1.6, 2.6)
        lx, ly = rig.lag.get("body", (0.0, 0.0))
        for u, vs in ((-4.6, (22.0, 15.6)), (5.2 + 0.8 * rig.turn, (22.0, 15.6))):  # yuigesa: harness with pom-poms
            top, low = rig.trunk(u * 1.1, 25.0), rig.trunk(u * 0.72, 11.0)
            cv.stroke([top, low], self.m("gold"), 2, width=1.8, clip=body)
            for v in vs:
                p = rig.trunk(u * (0.72 + 0.38 * (v - 11.0) / 14.0), v)
                cv.dot(p[0] + lx * 0.25, p[1] + ly * 0.25, 2.5, self.m("pom"), 2, form=1.0, cast=0.8)

    def arm_detail(self, cv: Canvas, rig: Rig, far: bool, arm: int, line: Line, radii: Sequence[float], tone: int) -> None:
        self.bell_sleeve(cv, rig, far, line, "sleeve", tone, flare=6.0, drop=8.5, start=-0.25, trim="vest", inner="vest", grow=1.0, on=arm)

    # ------------------------------------------------------------ head
    def hair_front(self, cv: Canvas, rig: Rig, head: int) -> None:
        self.fringe(cv, rig)

    def headwear(self, cv: Canvas, rig: Rig) -> None:
        h, x = rig.head, rig.fx * 0.45
        lx, ly = rig.lag.get("head", (0.0, 0.0))
        cv.stroke([h.pt(-13.0, 3.2), h.pt(-5.0 + x, 10.6)], self.m("cap"), 1, width=0.9)
        cv.stroke([h.pt(12.6, 3.6), h.pt(5.0 + x, 10.6)], self.m("cap"), 1, width=0.9)
        cap = cv.poly(h.pts([(x - 5.4, 9.6), (x + 5.4, 9.6), (x + 4.6, 15.0), (x + 1.6, 19.4), (x - 1.6, 19.4), (x - 4.6, 15.0)]), self.m("cap"), 2,
                      form=1.6, cast=1.6, edge=EDGE_INK)
        cv.stroke(h.pts([(x - 6, 11.4), (x + 6, 11.4)]), self.m("gold"), 2, width=1.3, clip=cap)
        cv.fold(h.pts([(x, 19.0), (x, 12.4)]), cap, -1)
        for s, y in ((-1, 6.8), (1, 6.8)):  # red tufts at the temples
            p = h.pt(s * 12.8 * (rig.far if s > 0 else 1.0), y)
            q = (p[0] + s * 3.4 + lx * 0.6, p[1] - 6.0 + ly * 0.4)
            cv.ribbon([p, lerp2(p, q, 0.5), q], (1.7, 2.0, 0.3), self.m("cap"), 2 if s < 0 else 1, form=0.8)

    # ------------------------------------------------------------ props
    def held(self, cv: Canvas, rig: Rig, name: str, hand: Point, ang: float, far: bool) -> None:
        if name != "leaf":
            return
        a0 = rig.pose.ch("leaf")
        s, c = math.sin(a0), math.cos(a0)
        lag = rig.lag.get("hand_f" if far else "hand_n", (0.0, 0.0))
        o = (hand[0] + s * 5.0, hand[1] + c * 5.0)
        cv.stroke([(hand[0] - s * 3.0, hand[1] - c * 3.0), o], self.m("wood"), 2, width=1.7)
        out: List[Sequence[float]] = []
        fingers = 7
        for i in range(fingers):
            u = i / (fingers - 1) * 2.0 - 1.0
            a = a0 + u * 1.75
            r = 19.0 - 5.0 * abs(u)
            tip = (o[0] + math.sin(a) * r + lag[0] * 0.8, o[1] + math.cos(a) * r + lag[1] * 0.8)
            w = 0.16
            for da, rr in ((-w, 0.66), (0.0, 1.0), (w, 0.66)):
                if da == 0.0:
                    out.append(corner(*tip))
                else:
                    out.append((o[0] + math.sin(a + da) * r * rr + lag[0] * 0.4, o[1] + math.cos(a + da) * r * rr + lag[1] * 0.4))
            if i < fingers - 1:
                b = a0 + ((i + 0.5) / (fingers - 1) * 2.0 - 1.0) * 1.75
                out.append(corner(o[0] + math.sin(b) * r * 0.40, o[1] + math.cos(b) * r * 0.40))
        out.append(corner(*o))
        leaf = cv.shape(out, self.m("leaf"), 2, form=1.8, lit=0.8, cast=1.8)
        for i in range(fingers):
            a = a0 + (i / (fingers - 1) * 2.0 - 1.0) * 1.75
            cv.fold([o, (o[0] + math.sin(a) * 12.0 + lag[0] * 0.5, o[1] + math.cos(a) * 12.0 + lag[1] * 0.5)], leaf, -1)


# On one tall geta tooth, wings half folded, the leaf fan at her cheek.
STANCE = REST.but(
    turn=0.42, dx=-0.8, lean=-0.04, bend=0.02, twist=0.5, head_tilt=0.10, arm_n=(-0.62, 1.48), arm_f=(0.98, 1.55), arm_f_front=True, prop_f="leaf",
    leg_n=(-0.10, 0.0), leg_f=(0.42, 0.85), foot_f=-0.15, x={"wing": 0.10, "leaf": 0.35},
)
WALK = mo.Gait(stride=22.0, period=0.88, knee=8.0, bob=1.6, swing=0.45, elbow=0.70, twist=0.9, lean=0.02, height=33.6)
RUN = mo.Gait(stride=40.0, period=0.52, contact=0.32, knee=12.0, height=31.6, bob=3.0, lean=0.50, bend=0.02, turn=0.95, twist=0.4, trailing=True)


def _preen(pose: Pose, p: float) -> Pose:
    ruffle = mo.pulse(p, 0.42, 0.06) * wave(p * 30.0)
    return pose.plus(wing=0.10 + 0.05 * wave(p * 2.0) + 0.30 * mo.pulse(p, 0.42, 0.08), flap=0.10 * ruffle, leaf=0.35 + 0.20 * wave(p * 4.0))


def _air(pose: Pose, p: float) -> Pose:
    beat = mo.plateau(p, 0.18, 0.70, 0.06)
    return pose.plus(wing=0.10 + 0.95 * beat, flap=0.85 * mo.pulse(p, 0.20, 0.10) - 0.5 * mo.pulse(p, 0.40, 0.14) + 0.4 * mo.pulse(p, 0.60, 0.10))


_GALE_UP = REST.but(
    turn=0.40, airborne=True, lift=4.0, lean=-0.14, bend=-0.14, twist=-1.2, head_tilt=-0.12, arm_f=(2.75, 0.30), arm_f_front=True, prop_f="leaf",
    arm_n=(-0.90, 0.70), leg_n=(-0.10, 0.40), leg_f=(0.60, 1.30), foot_n=-0.4, foot_f=-0.4, x={"wing": 1.0, "flap": 0.9, "leaf": -0.5},
)
_GALE_DOWN = REST.but(
    turn=0.65, airborne=True, lift=2.0, lean=0.24, bend=0.14, twist=1.4, head_tilt=0.04, arm_f=(1.05, 0.10), arm_f_front=True, prop_f="leaf",
    arm_n=(-1.40, -0.20), leg_n=(-0.50, 0.50), leg_f=(0.30, 0.90), foot_n=-0.4, foot_f=-0.4, x={"wing": 1.0, "flap": -0.7, "leaf": 1.9},
)


@mo.motion(period=1.25, steps=30, expression="fierce")
def signature(p: float) -> Pose:
    """Hangs in the air and beats up a storm."""
    return keyed(p, [(0.0, _GALE_UP), (0.16, _GALE_UP.but(lift=5.0)), (0.36, _GALE_DOWN, mo.rush), (0.56, _GALE_DOWN.but(lift=1.0), mo.snap)], loop=True)


@mo.motion(period=2.6, steps=52, expression="smug")
def quirk(p: float) -> Pose:
    """Fluffs up a wing, inspects a feather, hops from tooth to tooth."""
    s, hop = wave(p), abs(wave(p * 2.0))
    side = mo.smooth((s + 0.6) / 1.2)
    a = REST.but(turn=0.50, twist=-1.0, head_tilt=-0.18, head_dx=-1.2, look=-0.9, arm_n=(-1.55, -0.50), arm_f=(0.55, 0.70), leg_n=(-0.06, 0.0),
                 leg_f=(0.46, 0.95), x={"wing": 0.62, "flap": 0.10, "leaf": 0.5})
    b = REST.but(turn=0.30, twist=0.6, head_tilt=0.12, arm_n=(-0.70, 1.60), arm_f=(0.90, 1.60), arm_f_front=True, leg_n=(-0.46, -0.95), leg_f=(0.06, 0.0),
                 x={"wing": 0.20, "flap": -0.05, "leaf": 0.3})
    pose = mo.keyed(side, [(0.0, a), (1.0, b)])
    return pose.but(dy=1.2 * hop, prop_f="leaf")


@mo.motion(period=1.0, steps=24, expression="excited")
def special(p: float) -> Pose:
    s = wave(p)
    return mo.special.fn(p).but(prop_f="leaf", lift=4.0 + 3.0 * wave(p, -0.2)).plus(wing=1.0, flap=0.85 * s, leaf=0.3)


register(
    CharacterDef(
        id="tengu",
        name="Crow Tengu",
        tagline="Mischievous winged mountain tengu wielding a gale-summoning leaf fan",
        home_scene="bamboo",
        figure=Tengu,
        materials=[
            M("hair", (62, 56, 104)),
            M("iris", (255, 80, 72)),
            M("top", (250, 248, 252), value_span=0.22),
            M("sleeve", (250, 248, 252), value_span=0.22),
            M("vest", (34, 150, 112)),
            M("obi", (236, 146, 48)),
            M("pom", (255, 158, 60)),
            M("bottom", (40, 92, 92)),
            M("legwear", (248, 246, 252), value_span=0.22),
            M("shoe", (158, 104, 66)),
            M("cap", (232, 44, 60)),
            M("gold", (255, 204, 84)),
            M("wing", (58, 52, 102)),
            M("covert", (84, 78, 146)),
            M("wood", (150, 98, 64)),
            M("leaf", (92, 208, 104)),
        ],
        motions=mo.repertoire(
            STANCE, WALK, RUN,
            idle=mo.extend(mo.idle_from(STANCE, period=6.0, sway=0.7), _preen),
            dash=mo.extend(RUN.motion(STANCE, expression="focused"), lambda pose, p: pose.plus(wing=0.75, flap=0.25 * wave(p))),
            jump=mo.extend(mo.jump, _air),
            dance=mo.extend(mo.dance_from(), lambda pose, p: pose.but(prop_f="leaf").plus(wing=0.45 + 0.25 * wave(p * 2.0), flap=0.3 * wave(p * 2.0), leaf=0.4)),
            signature=signature,
            quirk=quirk,
            special=special,
        ),
        traits=Traits(energy=0.8, sociability=0.45, playfulness=0.85, focus=0.6, shyness=0.1),
        accent=(126, 214, 152),
        vfx="feathers",
        quirk="preens her crow wings and hops about",
        signature="Gale Feather Storm",
        chatter=("Caw! Outta my way!", "Nice hat you got...", "Feel the gale!", "Mountain boss here.", "Feather check!"),
    )
)
