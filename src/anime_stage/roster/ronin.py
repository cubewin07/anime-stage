"""Storm Ronin: wandering swordsman, torn crimson scarf in the wind, hand on the hilt."""

from __future__ import annotations

import math
from typing import Dict, Sequence, Tuple

from anime_stage.engine import motion as mo
from anime_stage.engine.figure import Anchor, Humanoid, Line, Rig, corner, lerp2
from anime_stage.engine.physics import Strand, fan
from anime_stage.engine.pose import REST, Pose, keyed, wave
from anime_stage.engine.raster import EDGE_INK, EDGE_NONE, Canvas, Point
from anime_stage.roster import M, CharacterDef, Traits, register

COAT = 5


class Ronin(Humanoid):
    headroom = 62.0
    scale = 1.05
    lower = "pants"
    eye_slant = 0.8
    eye_h = 6.4
    default_expression = "focused"
    sh_w = 10.4
    chest_w = 8.4
    waist_w = 6.4
    arm_r = (3.8, 3.2, 2.5)
    fringe_pts = (
        (13.0, 1.0), (13.4, -9.0), (10.4, 1.6), (8.6, -3.4), (5.6, 4.0), (3.4, -5.4), (-0.4, 4.6), (-5.0, -0.6),
        (-7.6, 3.2), (-13.0, -8.0), (-13.4, 1.0),
    )
    strands = {
        "scarf_n": Strand(50, nodes=9, root=2.6, tip=0.75, damp=0.18, curl=-0.5, drag=3.4, wind=2.6),
        "scarf_f": Strand(42, nodes=8, root=2.8, tip=0.85, damp=0.18, curl=-0.3, drag=3.4, wind=2.4),
        **fan("pony", 3, Strand(30, nodes=7, root=3.4, tip=1.2, damp=0.22, curl=0.6, hook=-0.5, drag=2.2, wind=1.2)),
        **fan("coat", COAT, Strand(25, nodes=5, root=3.6, tip=1.5, damp=0.26, drag=2.4, wind=0.9)),
    }

    def anchors(self, rig: Rig) -> Dict[str, Anchor]:
        nape = rig.trunk(-4.0, 25.0)
        out: Dict[str, Anchor] = {
            "scarf_n": (nape[0], nape[1], -1.05),
            "scarf_f": (nape[0] + 1.0, nape[1] + 0.6, -0.85),
        }
        for i in range(3):
            out[f"pony{i}"] = self.hang_off_head(rig, -8.0, 11.0, -1.75 + 0.36 * i, 0.7)
        out.update(self.skirt_anchors(rig, "coat", COAT, 9.0, 24.0, 0.42, grow=1.4))
        return out

    # ------------------------------------------------------------ behind
    def back(self, cv: Canvas, rig: Rig) -> None:
        self.sword(cv, rig, sheath=True)

    def hair_back(self, cv: Canvas, rig: Rig) -> None:
        for name, w in (("scarf_f", 2.6), ("scarf_n", 3.2)):
            self.torn(cv, rig, name, w)
        for i in range(3):
            self.strand(cv, rig, f"pony{i}", "hair", 2.0, belly=2.4, tone=1 + (i == 1), form=1.6)
        self.hair_mass(cv, rig, drop=4.0)
        self.spikes(cv, rig, ((128, 6.0), (152, 8.0), (176, 7.0), (200, 7.5), (224, 5.0)), tone=1)

    def torn(self, cv: Canvas, rig: Rig, name: str, w: float) -> None:
        """A scarf end whose hem has seen many battles."""
        line = rig.soft[name].tolist()
        n = len(line)
        a, b = line[-2], line[-1]
        d = math.hypot(b[0] - a[0], b[1] - a[1]) or 1.0
        tx, ty = (b[0] - a[0]) / d, (b[1] - a[1]) / d
        left, right = [], []
        for i, (x, y) in enumerate(line):
            p, q = line[max(0, i - 1)], line[min(n - 1, i + 1)]
            dd = math.hypot(q[0] - p[0], q[1] - p[1]) or 1.0
            nx, ny = -(q[1] - p[1]) / dd, (q[0] - p[0]) / dd
            r = w * (0.65 + 0.65 * i / (n - 1))
            left.append((x + nx * r, y + ny * r))
            right.append((x - nx * r, y - ny * r))
        r = w * 1.3
        hem = [(b[0] - ty * r * u + tx * e, b[1] + tx * r * u + ty * e, 1)
               for u, e in ((0.95, 4.5), (0.45, -1.0), (0.10, 6.5), (-0.35, 0.0), (-0.95, 3.5))]
        cv.shape(left + hem + right[::-1], self.m("scarf"), 2, form=1.6)

    def sword(self, cv: Canvas, rig: Rig, sheath: bool) -> None:
        """The katana at his hip: scabbard behind him, hilt in front."""
        c = rig.trunk(-4.0, 6.0)
        a = 1.22 + rig.pose.ch("draw") * 0.20 + rig.lean  # direction of the hilt, from straight up
        f = (math.sin(a), math.cos(a))
        at = lambda k: (c[0] + f[0] * k, c[1] + f[1] * k)  # noqa: E731
        if sheath:
            cv.ribbon([at(4.0), at(-14.0), (at(-34.0)[0], at(-34.0)[1] + 2.0)], (1.7, 1.6, 1.3), self.m("sheath"), 2, form=0.9)
            cv.ribbon([at(-31.0), (at(-34.5)[0], at(-34.5)[1] + 2.0)], (1.7, 1.5), self.m("gold"), 2)
            return
        cv.ribbon([at(1.0), at(5.0)], (1.8, 1.8), self.m("sheath"), 2, form=0.9)
        if rig.pose.prop_f != "katana":
            cv.ribbon([at(6.0), at(17.0)], (1.6, 1.5), self.m("hilt"), 2, form=0.9, cast=1.2)
            for k in (8.0, 11.0, 14.0):
                cv.dot(*at(k), 0.7, self.m("trim"), 2)
            g = at(5.6)
            cv.ribbon([(g[0] - f[1] * 3.0, g[1] + f[0] * 3.0), (g[0] + f[1] * 3.0, g[1] - f[0] * 3.0)], (0.9, 0.9),
                      self.m("gold"), 3)

    # ------------------------------------------------------------ outfit
    def leg_radii(self) -> Tuple[float, ...]:
        return (6.4, 6.6, 6.8, 7.0, 7.4, 7.8)  # hakama

    def leg_detail(self, cv: Canvas, rig: Rig, far: bool, leg: int, line: Line, radii: Sequence[float], tone: int) -> None:
        if cv.scale >= 0.45:
            for off in (-2.4, 2.6):
                pts = [(p[0] + off * (0.6 + 0.12 * i), p[1]) for i, p in enumerate(line)]
                cv.fold(pts[1:], leg, -1)

    def shoe(self, cv: Canvas, rig: Rig, far: bool, mat: str, tone: int) -> int:
        f = self.foot_frame(rig, far)
        ln = 0.6 + 0.4 * rig.turn
        foot = cv.shape(f.pts([corner(-3.0, -3.0), corner(7.4 * ln, -3.0), (6.4 * ln, -0.8), (2.6, 2.6), (-2.6, 2.6)]),
                        self.m("wrap"), tone, form=1.0)
        cv.poly(f.pts([(-3.6, -4.0), (8.0 * ln, -4.0), (8.0 * ln, -2.7), (-3.6, -2.7)]), self.m("shoe"), tone)
        return foot

    def lower_garment(self, cv: Canvas, rig: Rig, body: int) -> None:
        super().lower_garment(cv, rig, body)
        lines = self.lines(rig, "coat", COAT)  # coat tails, open in front
        near, far = lines[:3], lines[3:]
        self.cloth(cv, far, "top", 1, form=1.6, scallop=1.0, trim="trim", trim_w=1.2, cast=1.8)
        self.cloth(cv, near[:2] + [[(p[0] - 1.2, p[1]) for p in near[2]]], "top", 2, form=2.0, scallop=1.0, trim="trim",
                   trim_w=1.2, cast=1.8)

    def outfit(self, cv: Canvas, rig: Rig, body: int) -> None:
        self.collar(cv, rig, body, "trim", depth=12.0, width=1.8, spread=4.2)
        sash = self.band(cv, rig, 5.6, 10.4, "sash", body)
        cv.stroke(rig.trunks([(-10.0, 8.0), (10.0, 8.0)]), self.m("gold"), 2, width=1.2, clip=(body, sash))
        self.sword(cv, rig, sheath=False)
        # Scarf wound twice around the neck.
        cv.shape(rig.trunks([(-7.4, 24.2), (-6.4, 28.4), (0.0, 29.2), (7.2, 28.6), (7.6, 25.0), (2.6, 21.8), (-3.0, 21.6)]),
                 self.m("scarf"), 2, form=1.8, cast=2.4, edge=EDGE_INK)
        cv.stroke(rig.trunks([(-6.8, 26.4), (0.0, 24.2), (7.2, 27.0)]), self.m("scarf"), 0, width=0.8)

    def arm_detail(self, cv: Canvas, rig: Rig, far: bool, arm: int, line: Line, radii: Sequence[float], tone: int) -> None:
        a, b = lerp2(line[-3], line[-1], 0.30), line[-1]
        cv.ribbon([a, lerp2(a, b, 0.5), b], (radii[-3] - 0.2, radii[-2] - 0.3, radii[-1]), self.m("wrap"), tone, form=1.2,
                  on=arm)
        if cv.scale >= 0.5:
            for k in (0.30, 0.66):
                p, q = lerp2(a, b, k), lerp2(a, b, k + 0.16)
                dx, dy = b[1] - a[1], a[0] - b[0]
                d = math.hypot(dx, dy) or 1.0
                cv.fold([(p[0] + dx / d * 3, p[1] + dy / d * 3), (q[0] - dx / d * 3, q[1] - dy / d * 3)], arm, -1)
        sh, el = line[0], line[-3]  # wide short kimono sleeve
        cv.ribbon([sh, lerp2(sh, el, 0.5), lerp2(sh, el, 1.08)], (radii[0], radii[1] + 0.9, radii[2] + 2.0), self.m("sleeve"),
                  tone, form=1.6, on=arm)

    # ------------------------------------------------------------ head
    def hair_front(self, cv: Canvas, rig: Rig, head: int) -> None:
        self.fringe(cv, rig, shine=0.8)
        h = rig.head
        c = h.pt(-7.6, 11.6)
        cv.dot(c[0], c[1], 2.2 * h.k, self.m("scarf"), 2, form=0.6)

    def front(self, cv: Canvas, rig: Rig) -> None:
        k = rig.pose.ch("slash")
        if k <= 0.05:
            return
        # The cut hangs in the air: a crescent sweeping around him, nearest in the middle.
        o, r = (rig.waist[0] + 3.0, rig.waist[1] + 5.0), 50.0
        a0, a1 = 0.22, 0.22 - 3.1 * k
        outer, inner = [], []
        for i in range(10):
            u = i / 9
            a = a0 + (a1 - a0) * u
            w = 0.24 * math.sin(math.pi * u ** 0.7) * k
            outer.append((o[0] + math.cos(a) * r, o[1] + math.sin(a) * r * 0.30))
            inner.append((o[0] + math.cos(a) * r * (1.0 - w), o[1] + math.sin(a) * r * 0.30 * (1.0 - w * 1.9)))
        cv.shape([corner(*outer[0])] + outer[1:-1] + [corner(*outer[-1])] + inner[::-1][1:-1], self.m("blade"), 3,
                 edge=EDGE_NONE)

    def held(self, cv: Canvas, rig: Rig, name: str, hand: Point, ang: float, far: bool) -> None:
        if name != "katana":
            return
        d = rig.pose.ch("blade")  # direction of the blade, from straight up
        s, c = math.sin(d), math.cos(d)
        glow = rig.pose.ch("slash")
        tip = (hand[0] + s * 34.0 - c * 0.9, hand[1] + c * 34.0 + s * 0.9)
        mid = (hand[0] + s * 18.0 + c * 0.5, hand[1] + c * 18.0 - s * 0.5)
        cv.ribbon([(hand[0] + s * 3.0, hand[1] + c * 3.0), mid, tip], (1.3, 1.25, 0.3), self.m("blade" if glow > 0.05 else "steel"),
                  3, form=0.7)
        cv.ribbon([(hand[0] - s * 4.0, hand[1] - c * 4.0), (hand[0] + s * 2.6, hand[1] + c * 2.6)], (1.4, 1.5), self.m("hilt"), 2)
        g = (hand[0] + s * 3.0, hand[1] + c * 3.0)
        cv.ribbon([(g[0] - c * 2.8, g[1] + s * 2.8), (g[0] + c * 2.8, g[1] - s * 2.8)], (0.9, 0.9), self.m("gold"), 3)


# Side on, feet apart, left hand resting on the scabbard.
STANCE = REST.but(
    turn=0.62, dx=-1.0, crouch=0.6, lean=-0.02, bend=0.04, twist=-0.5, head_tilt=0.03, head_dy=-0.4, arm_n=(-0.34, 1.05),
    arm_f=(0.30, 0.30), leg_n=(-0.24, 0.02), leg_f=(0.26, 0.10),
)
WALK = mo.Gait(stride=26.0, period=1.10, contact=0.60, knee=5.0, bob=1.0, lean=0.07, swing=0.24, elbow=0.55, twist=0.4,
               head=0.01)
RUN = mo.Gait(stride=38.0, period=0.46, contact=0.34, knee=12.0, height=32.6, bob=1.4, lean=0.46, bend=0.06, turn=0.98,
              twist=0.4, head=0.01, trailing=True)


_SET = REST.but(  # coiled, thumb on the guard
    turn=0.85, dx=-5.0, crouch=9.0, lean=0.26, bend=0.14, twist=-1.4, head_tilt=-0.10, arm_n=(-0.30, 1.05), arm_f=(-0.45, 0.55),
    arm_f_front=True, leg_n=(-0.44, 0.30), leg_f=(0.55, 0.50), x={"draw": 1.0},
)
_CUT = REST.but(
    turn=0.90, dx=7.0, crouch=7.0, lean=0.20, bend=0.06, twist=1.4, head_tilt=-0.04, arm_n=(-0.95, 0.30), arm_f=(1.75, 0.10),
    arm_f_front=True, prop_f="katana", leg_n=(-0.72, 0.10), leg_f=(0.50, 0.72), x={"blade": 1.35, "slash": 1.0, "draw": 0.0},
)
_REST_CUT = _CUT.but(arm_f=(1.95, 0.05), x={"blade": 1.10, "slash": 0.35, "draw": 0.0})
_CHIBURI = REST.but(
    turn=0.75, dx=0.0, crouch=2.0, lean=0.02, twist=0.2, arm_n=(-0.34, 1.05), arm_f=(0.95, 0.20), arm_f_front=True, prop_f="katana",
    leg_n=(-0.26, 0.04), leg_f=(0.28, 0.14), x={"blade": 2.4, "slash": 0.0, "draw": 0.3},
)


@mo.motion(period=2.1, steps=46, expression="fierce")
def signature(p: float) -> Pose:
    """Iaijutsu: coil, one flash, flick the blade clean, sheathe."""
    return keyed(p, [(0.0, _SET, mo.snap), (0.26, _SET.but(crouch=10.5, dx=-6.0)), (0.33, _CUT, mo.rush), (0.50, _REST_CUT),
                     (0.64, _CHIBURI, mo.snap), (0.80, _CHIBURI.but(x={"blade": 2.55, "slash": 0.0, "draw": 0.3}))], loop=True)


@mo.motion(period=4.4, steps=44, expression="calm")
def quirk(p: float) -> Pose:
    """Kneels and wipes the blade in one long stroke."""
    s = wave(p)
    return REST.but(
        turn=0.60, lean=0.02, bend=0.10, breath=s, head_tilt=0.12, leg_n=(1.30, 2.40), leg_f=(1.52, 2.52), foot_n=-0.9, foot_f=-0.9,
        arm_n=(0.55 + 0.16 * s, 1.00 + 0.10 * s), arm_f=(0.60, 0.85), arm_f_front=True, prop_f="katana",
        x={"blade": 1.25, "slash": 0.0},
    )


_KATA = (
    REST.but(turn=0.6, dx=-3.0, crouch=4.0, lean=-0.04, twist=-1.0, arm_n=(-0.5, 1.2), arm_f=(2.5, 0.5), arm_f_front=True,
             prop_f="katana", leg_n=(-0.30, 0.10), leg_f=(0.36, 0.20), x={"blade": -0.7}),
    REST.but(turn=0.8, dx=4.0, crouch=6.0, lean=0.16, bend=0.08, twist=1.2, arm_n=(-0.9, 0.4), arm_f=(1.1, 0.2), arm_f_front=True,
             prop_f="katana", leg_n=(-0.60, 0.10), leg_f=(0.42, 0.60), x={"blade": 1.9}),
    REST.but(turn=0.5, dx=1.0, crouch=3.0, lean=0.0, twist=0.6, arm_n=(-1.2, 0.6), arm_f=(1.9, 0.4), arm_f_front=True,
             prop_f="katana", leg_n=(-0.34, 0.10), leg_f=(0.26, 0.10), x={"blade": 0.4}),
    REST.but(turn=0.4, dx=-2.0, crouch=5.0, lean=-0.06, twist=-0.6, arm_n=(-0.4, 1.4), arm_f=(0.6, 1.2), arm_f_front=True,
             prop_f="katana", leg_n=(-0.30, 0.20), leg_f=(0.40, 0.10), x={"blade": -1.2}),
)


register(
    CharacterDef(
        id="ronin",
        name="Storm Ronin",
        tagline="Stoic wandering swordsman whose iaijutsu splits the thunder",
        home_scene="rooftop",
        figure=Ronin,
        materials=[
            M("hair", (62, 70, 150)),
            M("iris", (96, 190, 255)),
            M("top", (52, 62, 116)),
            M("sleeve", (52, 62, 116)),
            M("trim", (220, 226, 244), value_span=0.2),
            M("bottom", (92, 96, 138)),
            M("sash", (34, 32, 60)),
            M("wrap", (236, 230, 226), value_span=0.22),
            M("shoe", (150, 108, 76)),
            M("scarf", (232, 40, 62)),
            M("sheath", (44, 36, 66)),
            M("hilt", (70, 48, 92)),
            M("gold", (244, 198, 88)),
            M("steel", (206, 220, 240), value_span=0.3),
            M("blade", (150, 236, 255), emissive=True),
        ],
        motions=mo.repertoire(
            STANCE, WALK, RUN,
            idle=mo.idle_from(STANCE, period=7.2, sway=0.5, glance=0.5),
            dance=mo.dance_from(_KATA, period=2.6, expression="focused"),
            signature=signature,
            quirk=quirk,
        ),
        traits=Traits(energy=0.45, sociability=0.3, playfulness=0.2, focus=0.95, shyness=0.35),
        accent=(150, 200, 255),
        vfx="lightning",
        quirk="meditates, polishing his blade",
        signature="Raijin Iaijutsu",
        chatter=("...", "Steel decides.", "Hmph.", "The storm waits.", "Again."),
    )
)
