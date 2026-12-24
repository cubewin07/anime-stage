"""Neko Hacker: street-wear DJ with floor-length neon twin tails and cat-ear headphones."""

from __future__ import annotations

import math
from typing import Dict, Sequence

from anime_stage.engine import motion as mo
from anime_stage.engine.figure import Anchor, Humanoid, Line, Rig, corner, lerp2
from anime_stage.engine.physics import Strand, fan
from anime_stage.engine.pose import REST, Pose, keyed, wave
from anime_stage.engine.raster import EDGE_INK, EDGE_NONE, Canvas
from anime_stage.roster import M, CharacterDef, Traits, register

SKIRT = 5


class Neko(Humanoid):
    aspect = 1.5
    headroom = 62.0
    lower = "skirt"
    eye_slant = 0.45
    default_expression = "happy"
    arm_r = (4.2, 4.0, 3.7)  # a jacket two sizes too big
    leg_r = (4.9, 3.5, 2.6)
    fringe_pts = (
        (12.8, 0.0), (11.6, -9.0), (10.0, 2.8), (7.6, 0.6), (4.8, 4.2), (1.6, -1.8), (-0.6, 4.4), (-4.4, 0.4),
        (-7.0, 3.4), (-11.8, -9.5), (-13.0, 0.0),
    )
    strands = {
        "twin_n": Strand(66, nodes=9, root=2.9, tip=0.95, damp=0.22, curl=1.35, hook=-1.5, drag=2.6),
        "twin_f": Strand(66, nodes=9, root=2.9, tip=0.95, damp=0.22, curl=-1.35, hook=1.5, drag=2.6),
        "tail": Strand(40, nodes=8, root=3.0, tip=1.3, damp=0.22, curl=-1.9, hook=1.6, drag=0.8, wind=0.4),
        **fan("skirt", SKIRT, Strand(12, nodes=3, root=6.0, tip=3.0, damp=0.32, wind=0.4)),
        "cord": Strand(17, nodes=5, root=3.4, tip=1.8, damp=0.18, curl=0.4),
    }

    def anchors(self, rig: Rig) -> Dict[str, Anchor]:
        k = 0.72 + 0.28 * rig.far
        hip = rig.trunk(-1.0, 1.5)
        out: Dict[str, Anchor] = {
            "twin_n": self.hang_off_head(rig, -11.8, 6.4, -1.25, 0.5),
            "twin_f": self.hang_off_head(rig, 11.0 * k, 6.4, 1.25 * k, 0.5),
            "tail": (hip[0], hip[1], -1.0 - 0.45 * rig.pose.ch("wag") - rig.lean),
            "cord": (*rig.trunk(-3.6, 12.0), -0.2),
        }
        out.update(self.skirt_anchors(rig, "skirt", SKIRT, 6.0, 12.0, 0.66))
        return out

    # ------------------------------------------------------------ behind
    def back(self, cv: Canvas, rig: Rig) -> None:
        self.strand(cv, rig, "tail", "gear", 1.7, belly=0.2, w1=1.4, head=False, form=0.9)
        end, before = rig.soft["tail"][-1], rig.soft["tail"][-2]
        cv.stroke([before, end], self.m("neon"), 3, width=2.8, edge=EDGE_NONE)

    def hair_back(self, cv: Canvas, rig: Rig) -> None:
        for name in ("twin_f", "twin_n"):
            self.strand(cv, rig, name, "hair", 2.6, belly=3.6, tone=2 if name == "twin_n" else 1, form=2.0, tip="tip",
                        tip_at=0.62)
        self.hair_mass(cv, rig, drop=5.0)

    # ------------------------------------------------------------ outfit
    def leg_materials(self):
        return ("skin", "skin", "shoe")

    def leg_detail(self, cv: Canvas, rig: Rig, far: bool, leg: int, line: Line, radii: Sequence[float], tone: int) -> None:
        if far:  # one short sock, one long one
            cv.ribbon([lerp2(line[3], line[4], 0.7), line[4], line[5]], (radii[4] + 0.3, radii[4] + 0.2, radii[5] + 0.5),
                      self.m("legwear"), tone, form=1.6, on=leg)
            return
        top = lerp2(line[1], line[2], 0.2)
        cv.ribbon([top, line[2], line[3], line[4], line[5]],
                  (radii[1] + 0.3, radii[2] + 0.3, radii[3] + 0.3, radii[4] + 0.2, radii[5] + 0.5), self.m("legwear"), tone,
                  form=1.6, on=leg)
        self.cuff(cv, top, lerp2(line[1], line[2], 0.44), 7.0, 7.0, "neon", 2, clip=leg)

    def shoe(self, cv: Canvas, rig: Rig, far: bool, mat: str, tone: int) -> int:
        f = self.foot_frame(rig, far)
        ln = 0.62 + 0.38 * rig.turn
        cv.shape(f.pts([corner(-4.0, -4.0), corner(8.4 * ln + 0.6, -4.0), (8.8 * ln + 0.6, -2.6), corner(-4.2, -2.4)]),
                 self.m("neon"), 2 if tone > 1 else 1, edge=EDGE_NONE)
        shoe = cv.shape(f.pts([corner(-3.9, -2.8), corner(8.0 * ln + 0.6, -2.8), (7.4 * ln + 0.4, -0.4), (3.6, 1.2),
                               corner(3.2, 3.2), corner(-3.4, 3.2)]), self.m(mat), tone, form=1.2)
        cv.shape(f.pts([(0.6, 2.4), (4.4 * ln + 0.4, 0.2), (2.6 * ln, -1.6), (-0.4, 0.6)]), self.m("bottom"), tone, clip=shoe)
        return shoe

    def lower_garment(self, cv: Canvas, rig: Rig, body: int) -> None:
        self.cloth(cv, self.lines(rig, "skirt", SKIRT), "bottom", 2, form=1.8, scallop=1.0, trim="legwear", trim_w=1.4,
                   cast=2.0)

    def outfit(self, cv: Canvas, rig: Rig, body: int) -> None:
        # Cropped tee with a glowing print under an open bomber jacket.
        cv.poly(rig.trunks([(-9, 9.0), (9, 9.0), (9, 11.6), (-9, 11.6)]), self.m("skin"), 1, clip=body)
        x = 1.2 + 1.6 * rig.turn
        cv.stroke(rig.trunks([(x - 2.4, 19.6), (x - 0.6, 17.4), (x + 0.8, 19.4), (x + 2.4, 17.2)]), self.m("neon"), 2,
                  width=1.2, clip=body)
        lx, ly = rig.lag.get("body", (0.0, 0.0))
        for s, far in ((1, True), (-1, False)):
            w = 0.8 if far else 1.0
            flap = [corner(*rig.trunk(s * 3.4 + x * 0.4, 25.6)), rig.trunk(s * 9.6 * w, 23.2), rig.trunk(s * 9.0 * w, 12.0)]
            low = [rig.trunk(s * 11.0 * w, 1.0), rig.trunk(s * (3.6 if not far else 5.0) + x * 0.4, 0.0)]
            flap += [corner(low[0][0] + lx, low[0][1] + ly * 0.5), corner(low[1][0] + lx, low[1][1] + ly * 0.5)]
            sid = cv.shape(flap, self.m("top"), 2 if not far else 1, form=2.0, cast=1.8)
            cv.stroke([flap[0][:2], lerp2(flap[0], flap[4], 0.5), flap[4][:2]], self.m("neon"), 2 if not far else 1, width=1.4,
                      clip=sid)
            cv.stroke([flap[3][:2], flap[4][:2]], self.m("bottom"), 2, width=2.6, clip=sid)
        cv.stroke(rig.trunks([(-5.2, 24.6), (0.5, 22.8), (6.0, 24.8)]), self.m("top"), 3, width=3.0)

    def arm_detail(self, cv: Canvas, rig: Rig, far: bool, arm: int, line: Line, radii: Sequence[float], tone: int) -> None:
        a, b = lerp2(line[-3], line[-1], 0.80), line[-1]
        self.cuff(cv, a, b, radii[-1], radii[-1] - 0.7, "bottom", tone, form=1.2, on=arm)
        s, e = lerp2(line[1], line[-3], 0.50), lerp2(line[1], line[-3], 0.64)
        self.cuff(cv, s, e, 8.0, 8.0, "neon", 2 if tone > 1 else 1, clip=arm)

    # ------------------------------------------------------------ head
    def hair_front(self, cv: Canvas, rig: Rig, head: int) -> None:
        self.fringe(cv, rig)
        h = rig.head
        lx = rig.lag.get("head", (0.0, 0.0))[0] * 0.5
        cv.lock(h.pt(3.0 + rig.fx * 0.6, 12.0), h.pt(7.6 + rig.fx * 0.8, 6.0), h.pt(6.6 + rig.fx + lx, 0.8), 1.4 * h.k,
                self.m("tip"), 2, belly=0.7 * h.k)

    def headwear(self, cv: Canvas, rig: Rig) -> None:
        h, t = rig.head, rig.turn
        for s in (1, -1):  # hair ties
            p = h.pt(s * 12.2 * (rig.far if s > 0 else 1.0), 7.0)
            cv.dot(p[0], p[1], 2.3 * h.k, self.m("neon"), 2, edge=EDGE_NONE)
        self.ears(cv, rig, "gear", "neon", height=9.0, width=10.0, spread=8.0, splay=0.30, twitch=rig.pose.ch("ear"),
                  base=12.0)
        arc = [h.pt(math.cos(a) * 14.6 - 0.8 * t, math.sin(a) * 15.6) for a in (0.30, 0.8, 1.3, 1.85, 2.35, 2.84)]
        cv.ribbon(arc, [1.6 * h.k] * 6, self.m("gear"), 3, form=0.8, edge=EDGE_INK)
        for s, w in ((1, 2.4 * rig.far), (-1, 3.8)):
            c = h.pt(s * 13.6 * (0.96 if s > 0 else 1.0) - 0.5 * t, 0.6)
            cup = cv.ellipse(c[0], c[1], w * h.k, 5.0 * h.k, self.m("gear"), 2, rot=h.rot, form=1.2, cast=1.4, edge=EDGE_INK)
            if s < 0:
                cv.ellipse(c[0], c[1], 1.9 * h.k, 2.7 * h.k, self.m("neon"), 2 + int(rig.pose.ch("beat") > 0.4), rot=h.rot,
                           clip=cup)

    def front(self, cv: Canvas, rig: Rig) -> None:
        if rig.pose.prop_n == "deck":
            self.deck(cv, rig)

    def deck(self, cv: Canvas, rig: Rig) -> None:
        """Holographic turntables hovering in front of her."""
        c = (rig.hip[0] + 5.0, rig.hip[1] + 7.0)
        m, neon, spin = self.m("holo"), self.m("neon"), rig.pose.ch("spin")
        for i in range(7):  # level meters rise behind the plate
            hgt = 2.0 + 6.0 * abs(math.sin(spin * 4.0 * math.pi + i * 1.3))
            x = c[0] - 9.6 + i * 2.8
            cv.poly([(x, c[1] + 3.0), (x + 1.7, c[1] + 3.0), (x + 1.7, c[1] + 4.0 + hgt), (x, c[1] + 4.0 + hgt)], neon, 2,
                    edge=EDGE_NONE)
        plate = cv.poly([(c[0] - 25, c[1] - 4.0), (c[0] - 21, c[1] + 4.0), (c[0] + 21, c[1] + 4.0), (c[0] + 25, c[1] - 4.0)],
                        m, 1)
        for dx, k in ((-12.5, 1.0), (12.5, -1.0)):
            d = cv.ellipse(c[0] + dx, c[1], 8.4, 3.0, m, 0, edge=EDGE_NONE)
            cv.ellipse(c[0] + dx, c[1], 2.8, 1.1, neon, 3, clip=d)
            a = spin * k * 2.0 * math.pi
            cv.stroke([(c[0] + dx, c[1]), (c[0] + dx + math.cos(a) * 8.4, c[1] + math.sin(a) * 3.0)], neon, 2, width=1.1,
                      clip=d)
        cv.stroke([(c[0] - 25, c[1] - 4.0), (c[0] + 25, c[1] - 4.0)], neon, 2, width=1.4, clip=plate)


STANCE = REST.but(
    turn=0.44, dx=1.0, lean=0.04, bend=-0.06, twist=-0.3, head_tilt=-0.08, arm_n=(-0.46, 1.25), arm_f=(0.62, 1.45),
    leg_n=(-0.26, 0.10), leg_f=(0.12, 0.02), shrug=0.2,
)
WALK = mo.Gait(stride=24.0, period=0.80, knee=9.0, bob=2.0, sway=0.6, swing=0.62, elbow=0.75, twist=1.2, lean=0.05,
               head=0.06)


def _groove(pose: Pose, p: float) -> Pose:
    b = max(0.0, wave(p * 4.0))
    return pose.plus(wag=0.8 * wave(p * 2.0, 0.2), beat=b, ear=mo.pulse(p, 0.35, 0.03)).but(
        head_dy=pose.head_dy - 0.5 * b, head_tilt=pose.head_tilt + 0.03 * wave(p * 4.0))


@mo.motion(period=1.0, steps=24, expression="excited")
def signature(p: float) -> Pose:
    s, b = wave(p), wave(p * 2.0)
    hit = max(0.0, b)
    return REST.but(
        turn=0.34, dx=1.4 * s, crouch=2.0 + 2.4 * hit, lean=0.12, bend=0.10 + 0.06 * hit, twist=0.7 * s,
        head_tilt=0.06 + 0.10 * hit, head_dy=-0.8 * hit, arm_n=(-0.55 + 0.30 * s, 1.25), arm_f=(0.62 - 0.25 * b, 0.65 + 0.9 * hit),
        arm_f_front=True, prop_n="deck", leg_n=(-0.30, 0.12), leg_f=(0.26, 0.10), x={"spin": p, "beat": hit, "wag": s},
    )


@mo.motion(period=1.04, steps=24, expression="calm")
def quirk(p: float) -> Pose:
    """Both hands on the headphones, nodding, one foot tapping."""
    b = max(0.0, wave(p * 2.0))
    return REST.but(
        turn=0.26, dx=-0.8, lean=-0.02, bend=0.06 * b, head_tilt=0.10 * wave(p), head_dy=-1.2 * b, shrug=0.5,
        arm_n=(-1.60, -2.05), arm_f=(1.60, 2.05), arm_f_front=True, crouch=0.8 * b, leg_n=(-0.14, 0.02), leg_f=(0.28, 0.20),
        foot_f=0.30 * (1.0 - b), expression="happy", x={"beat": b, "wag": wave(p)},
    )


_DROP = (
    REST.but(turn=0.20, dx=-3.0, crouch=2.0, lean=0.06, bend=-0.12, twist=1.0, head_tilt=-0.12, arm_n=(-0.75, -1.70),
             arm_f=(2.60, 0.15), arm_f_front=True, leg_n=(-0.22, 0.05), leg_f=(0.42, 0.50), foot_f=-0.3),
    REST.but(turn=0.20, dx=0.0, crouch=6.5, bend=0.14, head_dy=-1.4, arm_n=(-0.60, 1.60), arm_f=(0.60, -1.60), arm_f_front=True,
             leg_n=(-0.34, 0.10), leg_f=(0.36, 0.10), shrug=0.8),
    REST.but(turn=0.20, dx=3.0, crouch=2.0, lean=-0.06, bend=0.12, twist=-1.0, head_tilt=0.12, arm_n=(-2.60, -0.15),
             arm_f=(0.75, 1.70), arm_f_front=True, leg_n=(-0.42, -0.50), leg_f=(0.22, 0.05), foot_n=-0.3),
    REST.but(turn=0.20, dx=0.0, crouch=6.5, bend=0.14, head_dy=-1.4, arm_n=(-1.30, 1.00), arm_f=(1.30, -1.00), arm_f_front=True,
             leg_n=(-0.34, 0.10), leg_f=(0.36, 0.10), shrug=0.8),
)


register(
    CharacterDef(
        id="neko",
        name="Neko Hacker",
        tagline="Cyberpunk twin-tail DJ dropping neon beats from holographic decks",
        home_scene="cyber",
        figure=Neko,
        materials=[
            M("hair", (250, 74, 170)),
            M("tip", (76, 214, 250)),
            M("iris", (30, 214, 236)),
            M("top", (62, 54, 108)),
            M("sleeve", (62, 54, 108)),
            M("bottom", (255, 92, 160)),
            M("legwear", (42, 36, 70)),
            M("shoe", (240, 240, 250), value_span=0.2),
            M("gear", (58, 54, 92)),
            M("neon", (60, 240, 255), emissive=True),
            M("holo", (150, 120, 255), emissive=True),
        ],
        motions=mo.repertoire(
            STANCE, WALK,
            idle=mo.extend(mo.idle_from(STANCE, period=5.6), _groove),
            dance=mo.extend(mo.dance_from(_DROP, period=1.7), _groove),
            signature=signature,
            quirk=quirk,
        ),
        traits=Traits(energy=0.8, sociability=0.6, playfulness=0.7, focus=0.6, shyness=0.1),
        accent=(0, 238, 255),
        vfx="neon_beat",
        quirk="taps her headphones to the beat",
        signature="Holo-Deck Drop",
        chatter=("Nya~ bass check!", "Dropping the beat!", "Hack the planet!", "Volume UP!", "Ping? Pong~"),
    )
)
