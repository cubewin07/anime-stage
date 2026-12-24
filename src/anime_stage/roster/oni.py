"""Taiko Oni: a fire-maned festival drummer who does nothing by halves."""

from __future__ import annotations

import math
from typing import Dict, Sequence

from anime_stage.engine import motion as mo
from anime_stage.engine.figure import Anchor, Humanoid, Line, Rig, corner, lerp2
from anime_stage.engine.physics import Strand, fan
from anime_stage.engine.pose import REST, Pose, keyed, wave
from anime_stage.engine.raster import EDGE_INK, Canvas, Point
from anime_stage.roster import CharacterDef, M, Traits, ramp, register

MANE = 7


class Oni(Humanoid):
    headroom = 72.0  # horns
    scale = 1.03
    lower = "shorts"
    sleeve = "short"
    eye_slant = 0.7
    default_expression = "happy"
    sh_w = 10.2
    chest_w = 8.2
    waist_w = 6.4
    hip_w = 8.0
    arm_r = (3.9, 3.4, 2.8)
    leg_r = (6.4, 4.8, 3.2)
    hand_r = 3.1
    fringe_pts = (
        (13.0, 2.0), (15.6, -4.0), (11.4, 3.4), (9.6, -1.6), (6.0, 4.8), (3.0, 0.4), (0.4, 5.4), (-4.6, 0.2),
        (-6.6, 4.4), (-11.6, -2.4), (-11.8, 3.0), (-16.2, -4.0), (-13.4, 2.0),
    )
    strands = {
        **fan("mane", MANE, Strand(38, nodes=7, root=4.4, tip=1.7, damp=0.24, hook=-0.7, drag=2.2)),
        "band_n": Strand(20, nodes=6, root=3.6, tip=1.5, damp=0.20, drag=1.8, wind=1.4),
        "band_f": Strand(16, nodes=6, root=3.6, tip=1.6, damp=0.20, drag=1.8, wind=1.4),
        **fan("happi", 4, Strand(19, nodes=4, root=5.0, tip=2.4, damp=0.28, drag=1.6, wind=0.6)),
        "rope": Strand(15, nodes=5, root=3.8, tip=2.2, damp=0.20),
    }

    def anchors(self, rig: Rig) -> Dict[str, Anchor]:
        out: Dict[str, Anchor] = {}
        for i in range(MANE):
            k = i / (MANE - 1)
            out[f"mane{i}"] = self.hang_off_head(rig, -11.0 + 21.0 * k - rig.turn, 4.0 - 6.0 * math.sin(k * math.pi),
                                                 -1.30 + 2.15 * k, 0.7)
        knot = rig.head.pt(-13.4, 5.4)
        out["band_n"], out["band_f"] = (knot[0], knot[1], -1.0), (knot[0], knot[1], -0.55)
        for i, u in enumerate((-9.6, -4.6, 5.4, 9.4)):
            p = rig.trunk(u, 13.0)
            out[f"happi{i}"] = (p[0], p[1], (-0.34, -0.12, 0.12, 0.34)[i] - rig.lean * 0.4)
        out["rope"] = (*rig.trunk(-3.0, 6.0), -0.12)
        return out

    # ------------------------------------------------------------ behind
    def hair_back(self, cv: Canvas, rig: Rig) -> None:
        self.happi_panel(cv, rig, back=True)
        for i in (0, 6, 1, 5, 2, 4, 3):
            self.strand(cv, rig, f"mane{i}", "hair", 5.4, belly=2.6, tone=1, form=1.8, tip="flare", tip_at=0.66)
        self.spikes(cv, rig, ((38, 7.0), (62, 6.0), (90, 6.5), (118, 7.0), (140, 9.0), (160, 8.0), (184, 9.0)), tone=1)
        for name in ("band_f", "band_n"):
            self.streamer(cv, rig, name, "obi", 1.0, 2.0, head=True)

    # ------------------------------------------------------------ outfit
    def leg_materials(self):
        return ("skin", "legwear", "shoe")

    def leg_detail(self, cv: Canvas, rig: Rig, far: bool, leg: int, line: Line, radii: Sequence[float], tone: int) -> None:
        cv.ribbon([line[0], line[1], lerp2(line[1], line[2], 0.55)], (radii[0] + 0.7, radii[1] + 1.0, radii[1] + 1.2),
                  self.m("bottom"), tone, form=2.0, on=leg)
        if cv.scale >= 0.5:  # cloth strips wound around the shins
            for k in (0.25, 0.62, 0.95):
                p = lerp2(line[3], line[5], k)
                cv.fold([(p[0] - 5, p[1] - 1.0), (p[0] + 5, p[1] + 1.2)], leg, -1)
        self.cuff(cv, lerp2(line[2], line[3], 0.2), lerp2(line[3], line[4], 0.35), radii[2] + 0.7, radii[3] + 0.6, "obi", tone, on=leg)

    def shoe(self, cv: Canvas, rig: Rig, far: bool, mat: str, tone: int) -> int:
        f = self.foot_frame(rig, far)
        ln = 0.62 + 0.38 * rig.turn
        cv.poly(f.pts([(-4.0, -4.0), (8.2 * ln, -4.0), (8.2 * ln, -2.5), (-4.0, -2.5)]), self.m(mat), tone)
        foot = cv.shape(f.pts([corner(-3.4, -2.7), corner(7.6 * ln, -2.7), (6.8 * ln, -0.6), (2.8, 2.0), (-3.0, 2.0)]), self.m("legwear"),
                        tone, form=1.1)
        cv.stroke(f.pts([(1.6, 1.8), (4.8 * ln, -2.6)]), self.m("obi"), tone, width=1.2, clip=foot)
        return foot

    def torso(self, cv: Canvas, rig: Rig) -> int:
        body = cv.shape(self.torso_outline(rig), self.m("skin"), 2, form=2.6, cast=1.6)
        wrap = self.band(cv, rig, 8.0, 21.0, "wrap", body)  # sarashi
        if cv.scale >= 0.45:
            for v in (11.2, 14.4, 17.6):
                cv.fold(rig.trunks([(-10, v - 0.8), (10, v + 0.8)]), (body, wrap), -1)
        return body

    def happi_panel(self, cv: Canvas, rig: Rig, back: bool) -> None:
        lines = self.lines(rig, "happi", 4)
        if back:
            self.cloth(cv, lines, "top", 0, form=1.0, folds=False)
            return
        for s, (outer, inner) in ((1, (lines[3], lines[2])), (-1, (lines[0], lines[1]))):
            t = 2 if s < 0 else 1
            neck, sh = rig.trunk(s * 3.6 + 0.6, 26.0), rig.trunk(s * 10.0, 23.6)
            mid = lerp2(neck, inner[0], 0.6)
            pts = [corner(*neck), sh, tuple(outer[0]), tuple(outer[-2]), corner(*outer[-1]), corner(*inner[-1]), tuple(inner[-2]), tuple(inner[0]),
                   (mid[0] + s * 1.0, mid[1])]
            sid = cv.shape(pts, self.m("top"), t, form=2.2, cast=2.0)
            edge = [neck, (mid[0] + s * 1.0, mid[1]), tuple(inner[0]), tuple(inner[-2]), tuple(inner[-1])]
            cv.stroke(edge, self.m("lapel"), t, width=4.2, clip=sid)
            hem = [(outer[-1][0], outer[-1][1] + 2.4), (inner[-1][0], inner[-1][1] + 2.4)]
            cv.stroke(hem, self.m("obi"), t, width=1.5, clip=sid)

    def outfit(self, cv: Canvas, rig: Rig, body: int) -> None:
        self.happi_panel(cv, rig, back=False)
        # A thick twisted festival rope around the hips, knotted in front.
        for i in range(7):
            u = -8.4 + 2.8 * i
            a, b = rig.trunk(u - 1.3, 6.2 - 0.5 * math.sin(i / 6 * math.pi)), rig.trunk(u + 1.3, 8.0 - 0.5 * math.sin(i / 6 * math.pi))
            cv.ribbon([a, b], (1.9, 1.9), self.m("wrap" if i % 2 else "obi"), 2, form=0.9)
        self.strand(cv, rig, "rope", "wrap", 1.4, w1=1.9, head=False, form=0.8)
        k = rig.trunk(-3.0, 6.8)
        cv.dot(k[0], k[1], 2.5, self.m("obi"), 2, form=0.8)

    def arm_detail(self, cv: Canvas, rig: Rig, far: bool, arm: int, line: Line, radii: Sequence[float], tone: int) -> None:
        sh, el = line[1], line[-3]
        d = lerp2(sh, el, 0.62)
        sl = self.cuff(cv, line[0], d, radii[0] + 1.2, radii[1] + 2.6, "sleeve", tone, form=1.8, on=arm)
        self.cuff(cv, lerp2(line[0], d, 0.78), d, 9.0, 9.0, "lapel", tone, clip=sl)
        a, b = lerp2(line[-3], line[-1], 0.55), line[-1]
        self.cuff(cv, a, b, radii[-2] + 0.5, radii[-1] + 0.5, "wrap", tone, form=1.0, on=arm)

    # ------------------------------------------------------------ head
    def hair_front(self, cv: Canvas, rig: Rig, head: int) -> None:
        self.fringe(cv, rig)

    def headwear(self, cv: Canvas, rig: Rig) -> None:
        h, t = rig.head, rig.turn
        band = [h.pt(x - 0.6 * t, y) for x, y in ((-14.4, 5.2), (-9.4, 7.0), (0.0, 8.2), (9.0, 7.2), (13.8, 5.4))]
        cv.ribbon(band, [1.7 * h.k] * 5, self.m("wrap"), 2, form=0.9, cast=1.2, edge=EDGE_INK)
        for i in range(4):
            a = lerp2(band[i], band[i + 1], 0.5)
            cv.stroke([(a[0] - 0.8, a[1] - 1.6), (a[0] + 0.8, a[1] + 1.6)], self.m("obi"), 2, width=1.0)
        for s, k in ((1, rig.far), (-1, 1.0)):  # horns sweep out and up
            x = s * 7.4 * k - 0.6 * t
            horn = cv.shape(h.pts([corner(x - s * 3.2, 9.6), (x - s * 1.6, 15.0), (x + s * 2.0, 20.0), corner(x + s * 7.4 * k, 26.0),
                                   (x + s * 6.4 * k, 18.6), (x + s * 5.2, 13.0), corner(x + s * 3.4, 8.8)]), self.m("horn"), 2 if s < 0 else 1,
                            form=1.8, lit=0.8, cast=1.6, edge=EDGE_INK)
            for y in (11.4, 14.6):
                cv.fold(h.pts([(x - s * 5.0, y), (x + s * 8.0, y - 1.0)]), horn, -1)
            self.cuff(cv, h.pt(x - s * 4.0, 9.6), h.pt(x + s * 4.6, 9.0), 1.0 * h.k, 1.0 * h.k, "gold", 2)

    def mouth(self, cv: Canvas, rig: Rig, head: int, kind: str) -> None:
        super().mouth(cv, rig, head, kind)
        if cv.scale * rig.head.k >= 0.55:  # one cheeky fang
            col, row = cv.pixel(*rig.head.pt(rig.fx + 0.9 * rig.turn, -9.4))
            cv.stamp(col - 1, row + (0 if kind in ("open", "sing", "grin") else 1), ("T",), {"T": (self.m("white"), 4)}, on=head)

    # ------------------------------------------------------------ props
    def held(self, cv: Canvas, rig: Rig, name: str, hand: Point, ang: float, far: bool) -> None:
        if name == "stick":
            a = rig.pose.ch("stick_f" if far else "stick_n", 0.6)
            tip, _ = self.rod(cv, hand, a, 19.0, 4.0, "wood", r=1.25, tone=2, form=0.7, cast=1.0)
            cv.dot(tip[0], tip[1], 1.7, self.m("wood"), 3, form=0.6)

    def front(self, cv: Canvas, rig: Rig) -> None:
        if rig.pose.ch("drum") < 0.5:
            return
        # The big drum on its stand, skin toward the viewer, ringing after every hit.
        hit = rig.pose.ch("hit")
        x, y, r = rig.pose.ch("drum_x", 13.0), 19.0, 16.0
        cv.poly([(x - 13, 0.6), (x - 9.4, 0.6), (x + 3.0, 17.0), (x - 1.0, 17.0)], self.m("wood"), 1)
        cv.poly([(x + 13, 0.6), (x + 9.4, 0.6), (x - 3.0, 17.0), (x + 1.0, 17.0)], self.m("wood"), 1)
        wob = 1.0 + 0.05 * hit
        shell = cv.ellipse(x, y, r * wob, r / wob, self.m("drum"), 2, form=3.0, cast=2.4, edge=EDGE_INK)
        for i in range(12):
            a = i * math.pi / 6
            cv.dot(x + math.cos(a) * r * 0.88, y + math.sin(a) * r * 0.88, 0.8, self.m("gold"), 3, clip=shell)
        skin = cv.ellipse(x, y, r * 0.78, r * 0.78, self.m("drumhead"), 2, form=1.6)
        for i in range(3):  # three commas chase each other around the middle
            a = i * 2.0 * math.pi / 3 + 0.5
            c = (x + math.cos(a) * 5.0, y + math.sin(a) * 5.0)
            cv.dot(c[0], c[1], 2.9, self.m("obi"), 2, clip=skin)
            cv.ribbon([c, (x + math.cos(a + 0.6) * 7.6, y + math.sin(a + 0.6) * 7.6), (x + math.cos(a + 1.35) * 8.8, y + math.sin(a + 1.35) * 8.8)],
                      (2.2, 1.5, 0.2), self.m("obi"), 2, clip=skin)


# Feet wide, chest out, a stick over the shoulder.
STANCE = REST.but(
    turn=0.34, dx=1.2, crouch=1.4, lean=-0.03, bend=-0.10, twist=0.3, head_tilt=-0.07, arm_n=(-0.72, 1.70), arm_f=(0.62, 1.95), arm_f_front=True,
    leg_n=(-0.36, 0.10), leg_f=(0.32, 0.14), prop_f="stick", x={"stick_f": 0.85},
)
WALK = mo.Gait(stride=27.0, period=0.92, knee=10.0, bob=2.2, sway=1.6, swing=0.70, elbow=0.65, twist=1.6, lean=0.0, height=34.0)
RUN = mo.Gait(stride=36.0, period=0.46, contact=0.36, knee=15.0, height=33.0, bob=2.6, lean=0.28, bend=0.08, turn=0.95, swing=1.15,
              elbow=1.35, twist=1.6)


def _hit(up_n: bool, deep: float) -> Pose:
    hi, lo = 2.75, 1.05
    return REST.but(
        turn=0.30, dx=-6.0, crouch=5.0 + 2.0 * deep, lean=0.06, bend=0.04 + 0.10 * deep, twist=1.2 if up_n else -1.2, head_tilt=0.10 * (1 if up_n else -1),
        head_dy=-1.0 * deep, arm_n=(-hi, 0.30) if up_n else (0.42, lo), arm_f=(0.95, 0.35) if up_n else (hi, -0.40), arm_f_front=True,
        leg_n=(-0.50, 0.20), leg_f=(0.44, 0.24), prop_n="stick", prop_f="stick",
        x={"drum": 1.0, "drum_x": 15.0, "hit": 1.0, "stick_n": -0.5 if up_n else 1.75, "stick_f": 1.95 if up_n else 0.6},
    )


@mo.motion(period=1.0, steps=26, expression="fierce")
def signature(p: float) -> Pose:
    """Don! Don! Ka! Every blow goes down to the knees."""
    a, b = _hit(True, 1.0), _hit(False, 1.0)
    pose = keyed(p, [(0.0, a, mo.rush), (0.22, a.but(crouch=4.0), mo.snap), (0.5, b, mo.rush), (0.72, b.but(crouch=4.0), mo.snap)], loop=True)
    ring = max(mo.pulse(p, 0.03, 0.10), mo.pulse(p, 0.53, 0.10))
    return pose.plus(hit=ring * math.cos(p * 40.0))


@mo.motion(period=1.5, steps=32, expression="smug")
def quirk(p: float) -> Pose:
    """Spins both sticks like it is nothing."""
    s = wave(p)
    return REST.but(
        turn=0.28, dx=1.6 * s, crouch=1.6, lean=-0.04, bend=-0.10, twist=0.5 * s, head_tilt=0.08 * s, arm_n=(-0.95, 1.90), arm_f=(0.95, 1.95),
        arm_f_front=True, prop_n="stick", prop_f="stick", leg_n=(-0.36, 0.10), leg_f=(0.34, 0.14),
        x={"stick_n": p * 4.0 * math.pi, "stick_f": -p * 4.0 * math.pi},
    )


_FEST = tuple(k.but(prop_n="stick", prop_f="stick", x={"stick_n": sn, "stick_f": sf}) for k, sn, sf in zip(
    (
        REST.but(turn=0.2, dx=-3.4, crouch=3.0, bend=-0.10, twist=1.2, head_tilt=-0.12, arm_n=(-2.45, -0.30), arm_f=(1.10, 1.30), arm_f_front=True,
                 leg_n=(-0.30, 0.10), leg_f=(0.70, 1.15), foot_f=-0.3),
        REST.but(turn=0.2, crouch=8.0, bend=0.12, head_dy=-1.6, shrug=0.6, arm_n=(-1.30, -0.60), arm_f=(1.30, 0.60), arm_f_front=True,
                 leg_n=(-0.50, 0.15), leg_f=(0.50, 0.15)),
        REST.but(turn=0.2, dx=3.4, crouch=3.0, bend=0.10, twist=-1.2, head_tilt=0.12, arm_n=(-1.10, -1.30), arm_f=(2.45, 0.30), arm_f_front=True,
                 leg_n=(-0.70, -1.15), leg_f=(0.30, 0.10), foot_n=-0.3),
        REST.but(turn=0.2, crouch=8.0, bend=0.12, head_dy=-1.6, shrug=0.6, arm_n=(-1.30, -0.60), arm_f=(1.30, 0.60), arm_f_front=True,
                 leg_n=(-0.50, 0.15), leg_f=(0.50, 0.15)),
    ), (-0.4, -1.2, -0.9, -1.2), (0.9, 1.2, 0.4, 1.2)))


register(
    CharacterDef(
        id="oni",
        name="Taiko Oni",
        tagline="Horned festival taiko drummer whose thunderous beats shake the matsuri",
        home_scene="festival",
        figure=Oni,
        materials=[
            ramp("skin", [(158, 74, 80), (212, 124, 98), (244, 174, 130), (252, 202, 164), (255, 228, 200)]),
            M("hair", (238, 52, 52)),
            M("flare", (255, 150, 56)),
            M("iris", (255, 190, 40)),
            M("top", (36, 78, 190)),
            M("sleeve", (36, 78, 190)),
            M("lapel", (248, 246, 250), value_span=0.2),
            M("wrap", (250, 242, 232), value_span=0.22),
            M("obi", (236, 48, 62)),
            M("bottom", (40, 38, 72)),
            M("legwear", (246, 240, 236), value_span=0.2),
            M("shoe", (158, 104, 66)),
            M("horn", (255, 232, 184), value_span=0.26),
            M("gold", (255, 200, 76)),
            M("wood", (214, 162, 104)),
            M("drum", (168, 44, 48)),
            M("drumhead", (252, 238, 210), value_span=0.2),
        ],
        motions=mo.repertoire(
            STANCE, WALK, RUN,
            idle=mo.idle_from(STANCE, period=5.2, sway=1.3, glance=0.8),
            dance=mo.dance_from(_FEST, period=1.8, expression="joy"),
            signature=signature,
            quirk=quirk,
        ),
        traits=Traits(energy=0.9, sociability=0.85, playfulness=0.75, focus=0.4, shyness=0.05),
        accent=(255, 110, 72),
        vfx="taiko",
        quirk="spins her drumsticks in a festival flourish",
        signature="Taiko Thunder Beat",
        chatter=("DON DON KA!", "Festival time!", "Feel that bass!", "Matsuri hype!", "One more beat!"),
    )
)
