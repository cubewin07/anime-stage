"""Starlight Witch: a hat with a will of its own, a star-lined cape and a crescent staff."""

from __future__ import annotations

import math
from typing import Dict, Sequence

from anime_stage.engine import motion as mo
from anime_stage.engine.figure import Anchor, Humanoid, Line, Rig, corner, lerp2
from anime_stage.engine.physics import Strand, fan
from anime_stage.engine.pose import REST, Pose, wave
from anime_stage.engine.raster import EDGE_INK, EDGE_NONE, Canvas, Point
from anime_stage.roster import M, CharacterDef, Traits, register

HAIR = 6
CAPE = 6
SKIRT = 6


class Witch(Humanoid):
    headroom = 88.0  # that hat
    lower = "skirt"
    eye_slant = -0.3
    default_expression = "happy"
    sh_w = 8.4
    chest_w = 7.2
    fringe_pts = (
        (13.0, 0.0), (13.0, -11.0), (10.0, 1.8), (7.0, -0.4), (4.0, 3.0), (1.4, -1.6), (-1.6, 3.4), (-5.4, -1.0),
        (-8.4, 2.4), (-13.0, -12.0), (-13.4, 0.0),
    )
    strands = {
        "hat": Strand(33, nodes=7, root=3.4, tip=1.3, damp=0.20, curl=1.5, hook=1.3, drag=1.0, wind=0.7),
        **fan("hair", HAIR, Strand(40, nodes=8, root=3.4, tip=1.15, damp=0.26, drag=2.4)),
        **fan("cape", CAPE, Strand(50, nodes=7, root=2.8, tip=0.95, damp=0.26, drag=3.4, wind=1.2)),
        **fan("skirt", SKIRT, Strand(26, nodes=5, root=4.2, tip=1.9, damp=0.30, wind=0.6)),
    }

    def anchors(self, rig: Rig) -> Dict[str, Anchor]:
        top = rig.head.pt(-1.6 - rig.turn, 12.5)
        out: Dict[str, Anchor] = {"hat": (top[0], top[1], math.pi + 0.10 + rig.head.rot)}
        for i in range(HAIR):
            k = i / (HAIR - 1)
            out[f"hair{i}"] = self.hang_off_head(rig, -11.5 + 22.0 * k - 1.0 * rig.turn, -2.0, -0.42 + 0.78 * k)
        for i in range(CAPE):
            k = i / (CAPE - 1)
            p = rig.trunk(-8.6 + 17.0 * k, 22.5)
            out[f"cape{i}"] = (p[0], p[1], -0.40 + 0.66 * k - rig.lean * 0.5)
        out.update(self.skirt_anchors(rig, "skirt", SKIRT, 9.0, 25.0, 0.44))
        return out

    # ------------------------------------------------------------ behind
    def back(self, cv: Canvas, rig: Rig) -> None:
        self.ring(cv, rig, near=False)
        lines = self.lines(rig, "cape", CAPE)
        cape = self.cloth(cv, lines, "cape", 1, form=2.0, scallop=2.4, trim="gold", trim_w=1.5)
        if cv.scale >= 0.5:  # the night sky is sewn into the lining
            for i, j, r in ((0, 4, 1.5), (1, 5, 1.0), (3, 5, 1.6), (4, 4, 1.0), (5, 5, 1.3), (4, 6, 0.9)):
                p = lerp2(lines[i][min(j, 5)], lines[min(CAPE - 1, i + 1)][min(j, 5)], 0.5)
                self.sparkle(cv, p, r * 1.5, "gold", 3) if r > 1.2 else cv.dot(p[0], p[1], 0.6, self.m("gold"), 3, clip=cape)

    def hair_back(self, cv: Canvas, rig: Rig) -> None:
        self.hair_mass(cv, rig, drop=8.0, width=2.4)
        for i in (0, 5, 1, 4, 2, 3):
            self.strand(cv, rig, f"hair{i}", "hair", 4.6, belly=2.4, tone=1, form=1.8)

    # ------------------------------------------------------------ outfit
    def leg_materials(self):
        return ("legwear", "legwear", "shoe")

    def leg_detail(self, cv: Canvas, rig: Rig, far: bool, leg: int, line: Line, radii: Sequence[float], tone: int) -> None:
        a = lerp2(line[3], line[4], 0.75)  # laced boots with a folded cuff
        cv.ribbon([a, line[4], line[5]], (radii[4] + 0.5, radii[4] + 0.6, radii[5] + 0.7), self.m("shoe"), tone, form=1.6,
                  on=leg)
        self.cuff(cv, a, lerp2(a, line[4], 0.5), radii[4] + 1.5, radii[4] + 1.1, "gold", tone, form=1.0)

    def lower_garment(self, cv: Canvas, rig: Rig, body: int) -> None:
        lines = self.lines(rig, "skirt", SKIRT)
        self.cloth(cv, lines, "frill", 2, form=2.0, scallop=1.6, cast=2.4)
        short = [ln[:-1] for ln in lines]
        self.cloth(cv, short, "bottom", 2, form=2.6, scallop=1.6, trim="gold", trim_w=1.4, cast=1.6)

    def outfit(self, cv: Canvas, rig: Rig, body: int) -> None:
        self.band(cv, rig, 7.6, 10.2, "gold", body)
        # Short mantle over the shoulders, closed with a star.
        lx, ly = rig.lag.get("body", (0.0, 0.0))
        t = rig.turn
        mantle = [corner(*rig.trunk(-3.6, 27.0)), rig.trunk(-9.0, 24.6), (rig.trunk(-11.6, 15.6)[0] + lx, rig.trunk(-11.6, 15.6)[1])]
        for i, (u, v) in enumerate(((-7.4, 13.0), (-3.0, 14.6), (1.0 + t, 11.6), (5.0, 14.4), (8.6, 13.2))):
            p = rig.trunk(u, v)
            q = (p[0] + lx * 0.8, p[1] + ly * 0.4)
            mantle.append(corner(*q) if i % 2 == 0 else q)
        mantle += [(rig.trunk(11.6, 16.0)[0] + lx, rig.trunk(11.6, 16.0)[1]), rig.trunk(9.0, 24.6), corner(*rig.trunk(4.4, 27.0))]
        sid = cv.shape(mantle, self.m("cape"), 2, form=2.2, cast=2.2)
        cv.stroke([m[:2] for m in mantle[2:9]], self.m("gold"), 2, width=1.3, clip=sid)
        self.sparkle(cv, rig.trunk(0.8 + 1.2 * t, 23.4), 3.4, "gold", 3)

    def arm_detail(self, cv: Canvas, rig: Rig, far: bool, arm: int, line: Line, radii: Sequence[float], tone: int) -> None:
        self.bell_sleeve(cv, rig, far, line, "sleeve", tone, flare=5.0, drop=6.0, start=-0.1, trim="gold", inner="cape",
                         grow=0.9, on=arm)

    # ------------------------------------------------------------ head
    def headwear(self, cv: Canvas, rig: Rig) -> None:
        h, t = rig.head, rig.turn
        k = h.k
        lx, ly = rig.lag.get("head", (0.0, 0.0))
        m = self.m("hat")
        cone = rig.on_head(rig.soft["hat"]).tolist()
        base = h.pt(-1.2 - t, 8.0)
        radii = [r * k for r in (12.2, 10.4, 8.0, 5.8, 4.0, 2.6, 1.4, 0.0)]
        # Brim: the far edge first, the near edge droops over the hair.
        brim = [corner(*h.pt(-25.0 + lx * 0.4, 3.4 + ly * 0.7)), h.pt(-14.0, 11.4), h.pt(0.0, 13.4), h.pt(14.0, 11.6),
                corner(*h.pt(24.0 + lx * 0.4, 5.4 + ly * 0.7)), h.pt(13.0, 6.2), h.pt(0.0, 4.4), h.pt(-13.0, 5.0)]
        cv.shape(brim, m, 1, form=1.4, cast=2.6, edge=EDGE_INK)
        cv.ribbon([base] + cone, radii, m, 2, form=2.8, cast=1.6)
        cv.stroke([h.pt(-12.4 - t, 9.6), h.pt(-6.0 - t, 7.6), h.pt(0.0 - t, 7.0), h.pt(6.0 - t, 7.7), h.pt(11.0 - t, 9.8)],
                  self.m("gold"), 2, width=2.8 * k)
        self.sparkle(cv, h.pt(-5.6 - t, 8.8), 4.0 * k, "star", 2)
        tip, before = cone[-1], cone[-2]
        d = math.hypot(tip[0] - before[0], tip[1] - before[1]) or 1.0
        self.sparkle(cv, (tip[0] + (tip[0] - before[0]) / d * 2.0, tip[1] + (tip[1] - before[1]) / d * 2.0 - 1.0),
                     3.2 * k, "star", 2)

    # ------------------------------------------------------------ props
    def held(self, cv: Canvas, rig: Rig, name: str, hand: Point, ang: float, far: bool) -> None:
        if name == "staff":
            up = 40.0 + rig.pose.ch("reach")
            down = min(60.0, max(6.0, (hand[1] - 0.4) / max(0.3, math.cos(rig.pose.ch("staff"))))) if not rig.pose.airborne else 34.0
            tip, _ = self.rod(cv, hand, rig.pose.ch("staff"), up, down, "wood", r=1.05, tone=2, form=0.8)
            self.crescent(cv, tip, 8.4, rig.pose.ch("staff"), rig.pose.ch("glow"))
        elif name == "book":
            self.book(cv, hand[0] + 5.0, hand[1] + 5.0, rig.pose.ch("page"))

    def crescent(self, cv: Canvas, c: Point, r: float, rot: float, glow: float) -> None:
        def at(a: float, k: float, dx: float = 0.0) -> Point:
            x, y = math.cos(a) * k + dx, math.sin(a) * k + r * 0.7
            return (c[0] + x * math.cos(rot) + y * math.sin(rot), c[1] - x * math.sin(rot) + y * math.cos(rot))

        outer = [at(1.05 + i * (4.2 / 8), r) for i in range(9)]
        inner = [at(1.20 + i * (3.9 / 6), r * 0.72, r * 0.26) for i in range(7)]
        cv.shape([corner(*outer[0])] + outer[1:-1] + [corner(*outer[-1])] + inner[::-1], self.m("gold"), 3, form=1.0)
        s = at(0.0, 0.0, r * 0.35)
        self.sparkle(cv, s, 4.4 + 1.6 * glow, "star", 2 if glow < 0.5 else 3)

    def book(self, cv: Canvas, x: float, y: float, flip: float) -> None:
        for s in (-1, 1):
            cv.poly([(x, y - 3.0), (x + s * 9.6, y - 0.6), (x + s * 9.6, y + 8.0), (x, y + 5.6)], self.m("book"), 2 if s < 0 else 1)
            cv.poly([(x, y - 1.6), (x + s * 8.4, y + 0.6), (x + s * 8.4, y + 8.6), (x, y + 6.4)], self.m("page"), 2 if s < 0 else 3)
        a = math.pi * flip
        cv.shape([corner(x, y - 1.6), corner(x, y + 6.4), (x + math.cos(a) * 5.0, y + 8.0 + math.sin(a) * 3.0),
                  corner(x + math.cos(a) * 8.6, y + 8.6 + math.sin(a) * 4.0), corner(x + math.cos(a) * 8.6, y + 0.6 + math.sin(a) * 4.0)],
                 self.m("page"), 4, edge=EDGE_NONE)

    def ring(self, cv: Canvas, rig: Rig, near: bool) -> None:
        """A ring of starlight around her, with stars riding on it."""
        k = rig.pose.ch("circle")
        if k <= 0.05:
            return
        c, r = (rig.hip[0], rig.hip[1] - 2.0), 38.0 * k
        half = -math.pi if near else math.pi
        cv.stroke([(c[0] + math.cos(half * i / 10) * r, c[1] + math.sin(half * i / 10) * r * 0.26) for i in range(11)],
                  self.m("star"), 1, width=1.2, edge=EDGE_NONE)
        for i in range(6):
            a = rig.pose.ch("spin") * 2.0 * math.pi + i * math.pi / 3
            if (math.sin(a) < 0.0) == near:
                self.sparkle(cv, (c[0] + math.cos(a) * r, c[1] + math.sin(a) * r * 0.26), 4.4, "star", 2 + i % 2)

    def front(self, cv: Canvas, rig: Rig) -> None:
        self.ring(cv, rig, near=True)


STANCE = REST.but(
    turn=0.36, dx=1.6, lean=0.05, bend=-0.04, twist=0.4, head_tilt=-0.10, arm_n=(-0.80, 1.05), arm_f=(0.42, 1.30),
    leg_n=(-0.22, 0.06), leg_f=(0.10, 0.02), prop_n="staff", x={"staff": -0.16},
)
WALK = mo.Gait(stride=19.0, period=0.96, knee=5.5, bob=1.2, sway=0.4, swing=0.26, elbow=0.70, twist=0.5, lean=0.05)


def _staffed(pose: Pose, p: float) -> Pose:
    return pose.but(arm_n=(-0.80 + 0.10 * wave(p), 1.05), prop_n="staff").plus(staff=-0.10 + 0.10 * wave(p))


def _wave(pose: Pose, p: float) -> Pose:
    return pose.but(arm_n=STANCE.arm_n, prop_n="staff").plus(staff=-0.12)


@mo.motion(period=2.4, steps=50, expression="focused")
def signature(p: float) -> Pose:
    s, up = wave(p), mo.smooth(p * 4.0) * mo.smooth((1.0 - p) * 6.0)
    return REST.but(
        turn=0.24, airborne=True, lift=2.2 + 1.2 * s, lean=-0.03, bend=-0.14, twist=-0.6, head_tilt=-0.12,
        arm_n=(-1.15 - 0.12 * s, -0.30), arm_f=(2.55, 0.15), arm_f_front=True, prop_f="staff",
        leg_n=(-0.12, 0.18), leg_f=(0.22, 0.60), foot_n=-0.5, foot_f=-0.6, expression="fierce" if up > 0.5 else None,
        x={"staff": 0.14 + 0.10 * s, "glow": up, "circle": 0.55 + 0.45 * up, "spin": p, "reach": -23.0},
    )


@mo.motion(period=5.6, steps=50, expression="neutral")
def quirk(p: float) -> Pose:
    """Reads a floating grimoire and turns the page."""
    s, turn_ = wave(p), mo.smooth((p - 0.60) / 0.16) if p < 0.9 else 1.0 - mo.smooth((p - 0.9) / 0.1)
    return REST.but(
        turn=0.62, dx=-1.0, lean=0.03, bend=0.10, breath=s, head_tilt=0.16 + 0.03 * s, look=0.6 - 1.0 * mo.plateau(p, 0.1, 0.55, 0.2),
        arm_n=(0.10, 0.60 + 0.02 * s), arm_f=(0.62, 0.95 + 0.7 * mo.pulse(p, 0.66, 0.10)), arm_f_front=False, prop_n=None,
        prop_f="book", leg_n=(-0.10, 0.02), leg_f=(0.20, 0.16), x={"page": turn_},
    )


@mo.motion(period=2.2, steps=44, expression="joy")
def special(p: float) -> Pose:
    """Rides the staff side-saddle."""
    s, c = wave(p), wave(p, 0.25)
    return REST.but(
        turn=0.55, airborne=True, lift=0.6 + 2.2 * s, lean=-0.10 + 0.05 * c, bend=0.02, head_tilt=0.04 - 0.05 * c,
        arm_n=(-0.40, 0.25), arm_f=(1.9 + 0.2 * s, 0.6), arm_f_front=True, prop_n="staff",
        leg_n=(1.05, 1.15 + 0.18 * c), leg_f=(1.25, 1.10 - 0.18 * c), foot_n=-0.3, foot_f=-0.3,
        x={"staff": 1.50 + 0.05 * c, "glow": 0.5 + 0.5 * s},
    )


register(
    CharacterDef(
        id="witch",
        name="Starlight Witch",
        tagline="Bookish star witch who rides moonbeams and calls down starfall",
        home_scene="shrine",
        figure=Witch,
        materials=[
            M("hair", (200, 164, 255)),
            M("iris", (150, 84, 240)),
            M("top", (124, 88, 214)),
            M("sleeve", (124, 88, 214)),
            M("bottom", (112, 74, 204)),
            M("frill", (238, 228, 255), value_span=0.22),
            M("cape", (64, 48, 138)),
            M("hat", (82, 58, 170)),
            M("gold", (255, 204, 88)),
            M("legwear", (50, 42, 92)),
            M("shoe", (132, 82, 66)),
            M("wood", (158, 104, 66)),
            M("book", (170, 56, 88)),
            M("page", (250, 244, 226), value_span=0.2),
            M("star", (255, 228, 120), emissive=True),
        ],
        motions=mo.repertoire(
            STANCE, WALK,
            walk=mo.extend(WALK.motion(STANCE), _staffed),
            wave=mo.extend(mo.wave_from(STANCE), _wave),
            signature=signature,
            quirk=quirk,
            special=special,
        ),
        traits=Traits(energy=0.35, sociability=0.55, playfulness=0.45, focus=0.85, shyness=0.4),
        accent=(200, 170, 255),
        vfx="stars",
        levitates=True,
        quirk="reads a floating grimoire",
        signature="Starfall Circle",
        chatter=("By the stars!", "Footnote 47...", "Hat stays ON.", "Tea, anyone?", "Twinkle twinkle~"),
    )
)
