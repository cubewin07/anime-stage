"""Lantern Yurei: a shy ghost, all pale hair and long sleeves, with nothing where feet would be."""

from __future__ import annotations

import math
from typing import Dict, Sequence

from anime_stage.engine import motion as mo
from anime_stage.engine.figure import Anchor, Humanoid, Line, Rig, corner, lerp2
from anime_stage.engine.physics import Strand, fan
from anime_stage.engine.pose import REST, Pose, keyed, wave
from anime_stage.engine.raster import EDGE_NONE, Canvas, Point
from anime_stage.roster import CharacterDef, M, Traits, ramp, register

HAIR = 6
ROBE = 4


class Yurei(Humanoid):
    lower = "none"
    sleeve = "long"
    eye_slant = -0.4
    default_expression = "timid"
    sh_w = 7.8
    chest_w = 7.0
    waist_w = 5.8
    fringe_pts = (
        (12.8, 0.0), (12.8, -10.0), (10.0, 2.0), (7.4, 0.0), (4.2, 3.4), (0.6, -0.8), (-2.2, 3.0), (-4.6, -3.2),
        (-7.0, 1.4), (-12.6, -11.0), (-13.4, 0.0),
    )
    strands = {
        **fan("hair", HAIR, Strand(58, nodes=9, root=2.4, tip=0.60, damp=0.22, hook=0.7, drag=2.0, wind=1.8)),
        "veil": Strand(30, nodes=7, root=3.2, tip=1.3, damp=0.24, hook=0.6, wind=0.9),
        **fan("robe", ROBE, Strand(50, nodes=8, root=2.6, tip=0.75, damp=0.20, curl=-0.5, hook=-1.1, drag=2.2, wind=1.6)),
        "obi": Strand(26, nodes=6, root=3.0, tip=1.1, damp=0.22, drag=2.0, wind=1.4),
        "wisp_n": Strand(20, nodes=6, root=2.0, tip=1.1, damp=0.20, curl=1.2, drag=1.2, wind=2.0),
        "wisp_f": Strand(17, nodes=6, root=2.0, tip=1.2, damp=0.20, curl=-1.2, drag=1.2, wind=2.0),
    }

    def anchors(self, rig: Rig) -> Dict[str, Anchor]:
        out: Dict[str, Anchor] = {}
        for i in range(HAIR):
            k = i / (HAIR - 1)
            out[f"hair{i}"] = self.hang_off_head(rig, -11.0 + 20.0 * k - rig.turn, -1.0, -0.40 + 0.62 * k)
        out["veil"] = self.hang_off_head(rig, -7.0, 7.0, 0.06, 0.6)
        for i in range(ROBE):
            k = i / (ROBE - 1)
            p = rig.trunk(-7.4 + 14.8 * k, 6.0)
            out[f"robe{i}"] = (p[0], p[1], -0.14 + 0.30 * k - rig.lean * 0.8)
        out["obi"] = (*rig.trunk(-4.0, 9.0), -0.5)
        for name, s in (("wisp_n", -1.0), ("wisp_f", 1.0)):
            x, y = self.orbit(rig, s)
            out[name] = (x, y, math.pi + s * 0.1)
        return out

    def orbit(self, rig: Rig, s: float) -> Point:
        a = rig.pose.ch("orbit") * 2.0 * math.pi + (math.pi if s > 0 else 0.0)
        r = 1.0 + 0.35 * rig.pose.ch("wide")
        return (rig.hip[0] - 26.0 * rig.lean + math.cos(a) * 36.0 * r, rig.hip[1] + 26.0 + math.sin(a) * 9.0 * r + 3.0 * s)

    # ------------------------------------------------------------ behind
    def wisp(self, cv: Canvas, rig: Rig, name: str) -> None:
        """A hitodama: a soul-light dragging its flame behind."""
        line = rig.soft[name].tolist()
        cv.ribbon([(p[0], p[1]) for p in line], (3.9, 4.0, 3.0, 2.0, 1.1, 0.0), self.m("flame"), 1, edge=EDGE_NONE)
        cv.ellipse(line[0][0], line[0][1] + 0.4, 2.3, 2.3, self.m("flame"), 4, edge=EDGE_NONE)

    def back(self, cv: Canvas, rig: Rig) -> None:
        for name, s in (("wisp_n", -1.0), ("wisp_f", 1.0)):
            if self._behind(rig, s):
                self.wisp(cv, rig, name)

    def _behind(self, rig: Rig, s: float) -> bool:
        return math.sin(rig.pose.ch("orbit") * 2.0 * math.pi + (math.pi if s > 0 else 0.0)) > 0.0

    def hair_back(self, cv: Canvas, rig: Rig) -> None:
        for i in (0, 5, 1, 4, 2, 3):
            self.strand(cv, rig, f"hair{i}", "hair", 4.8, belly=1.8, tone=1, form=1.9, tip="fade", tip_at=0.72)
        self.hair_mass(cv, rig, drop=9.0, width=2.2)

    def leg(self, cv: Canvas, rig: Rig, far: bool) -> int:
        """No legs: the robe trails off into mist instead."""
        if far:
            return 0
        lines = self.lines(rig, "robe", ROBE)
        n = len(lines[0])
        mid = [(sum(ln[i][0] for ln in lines) / ROBE, sum(ln[i][1] for ln in lines) / ROBE) for i in range(n)]
        left, right = [], []
        for i in range(n):
            k = (i / (n - 1)) ** 2.0  # all threads run together at the tip
            left.append(lerp2(lines[0][i], mid[i], k))
            right.append(lerp2(lines[-1][i], mid[i], k))
        top = [corner(left[0][0] - 1.0, left[0][1] + 4.0), (left[1][0] - 1.6, left[1][1])]
        end = [(right[1][0] + 1.6, right[1][1]), corner(right[0][0] + 1.0, right[0][1] + 4.0)]
        robe = cv.shape(top + left[2:-1] + [corner(*mid[-1])] + right[2:-1][::-1] + end, self.m("bottom"), 2, form=2.8)
        for ln in lines[1:3]:
            cv.fold([lerp2(ln[i], mid[i], (i / (n - 1)) ** 2.0) for i in range(1, 6)], robe, -1)
        a, b = left[4], right[4]
        dx, dy = mid[5][0] - mid[4][0], mid[5][1] - mid[4][1]
        d = math.hypot(dx, dy) or 1.0
        dx, dy = dx / d, dy / d
        zig = [corner(*(lerp2(a, b, u)[0] + dx * e, lerp2(a, b, u)[1] + dy * e))
               for u, e in ((-0.4, 4.0), (0.12, 0.0), (0.34, 6.0), (0.56, -1.0), (0.80, 5.0), (1.4, 0.0))]
        below = [corner(b[0] + dx * 40 - dy * 9, b[1] + dy * 40 + dx * 9), corner(a[0] + dx * 40 + dy * 9, a[1] + dy * 40 - dx * 9)]
        cv.shape(zig + below, self.m("fade"), 2, clip=robe)
        return robe

    # ------------------------------------------------------------ outfit
    def outfit(self, cv: Canvas, rig: Rig, body: int) -> None:
        self.collar(cv, rig, body, "trim", depth=10.0, width=2.2, spread=3.4)
        self.band(cv, rig, 5.6, 11.4, "obi", body)
        cv.stroke(rig.trunks([(-9.0, 8.6), (9.0, 8.6)]), self.m("trim"), 3, width=1.2, clip=body)
        self.streamer(cv, rig, "obi", "obi", 1.4, 3.0)
        self.bow(cv, rig.trunk(-4.6, 9.2), 5.0, "obi", rot=0.2)

    def arm_detail(self, cv: Canvas, rig: Rig, far: bool, arm: int, line: Line, radii: Sequence[float], tone: int) -> None:
        self.bell_sleeve(cv, rig, far, line, "sleeve", tone, flare=8.0, drop=17.0, start=-0.2, trim="trim", inner="trim", grow=1.0, on=arm)

    def hand(self, cv: Canvas, rig: Rig, far: bool, hand: Point, ang: float, tone: int) -> None:
        """Hands hang limply from the wrists, as ghosts' hands do."""
        d = (math.sin(ang), -math.cos(ang))
        drop = 3.6 if rig.pose.ch("limp", 1.0) > 0.5 else 0.0
        cv.ribbon([hand, (hand[0] + d[0] * 2.2, hand[1] + d[1] * 2.2 - drop * 0.3), (hand[0] + d[0] * 3.4, hand[1] + d[1] * 3.4 - drop)],
                  (1.9, 2.1, 1.0), self.m("skin"), tone, form=0.8)

    # ------------------------------------------------------------ head
    def hair_over(self, cv: Canvas, rig: Rig, head: int) -> None:
        self.strand(cv, rig, "veil", "hair", 3.6, belly=1.8, form=1.6, cast=1.2)  # hides one eye

    def headwear(self, cv: Canvas, rig: Rig) -> None:
        h, t = rig.head, rig.turn
        lx, ly = rig.lag.get("head", (0.0, 0.0))
        band = [h.pt(x - 0.5 * t, y) for x, y in ((-14.4, 5.0), (-8.0, 7.8), (0.0, 8.8), (8.0, 7.8), (13.6, 5.2))]
        cv.stroke(band, self.m("cloth"), 2, width=2.0 * h.k)
        x = 2.0 + rig.fx * 0.5  # tenkan, the paper triangle of the departed
        cv.poly(h.pts([(x - 4.8, 7.4), (x + 4.8, 7.4), (x + lx * 0.5, 17.4 + ly * 0.3)]), self.m("cloth"), 3, form=1.4, cast=1.4)

    def held(self, cv: Canvas, rig: Rig, name: str, hand: Point, ang: float, far: bool) -> None:
        if name != "lantern":
            return
        lx, ly = rig.lag.get("hand_f" if far else "hand_n", (0.0, 0.0))
        rod = rig.pose.ch("rod", 1.2)
        tip = (hand[0] + math.sin(rod) * 13.0, hand[1] + math.cos(rod) * 13.0)
        cv.stroke([hand, tip], self.m("wood"), 2, width=1.3)
        c = (tip[0] + lx * 1.2, tip[1] - 11.0 + ly * 0.6)
        cv.stroke([tip, (c[0], c[1] + 6.0)], self.m("wood"), 1, width=0.8)
        body = cv.ellipse(c[0], c[1], 5.2, 6.4, self.m("lamp"), 2, edge=EDGE_NONE)
        cv.ellipse(c[0], c[1] - 0.6, 2.6, 3.6, self.m("lamp"), 4, clip=body)
        for y in (-3.4, 3.2):
            cv.stroke([(c[0] - 6, c[1] + y), (c[0] + 6, c[1] + y)], self.m("lamp"), 1, width=0.8, clip=body)
        for y in (-6.6, 6.0):
            self.cuff(cv, (c[0] - 2.8, c[1] + y), (c[0] + 2.8, c[1] + y), 0.9, 0.9, "wood", 1)

    def front(self, cv: Canvas, rig: Rig) -> None:
        for name, s in (("wisp_n", -1.0), ("wisp_f", 1.0)):
            if not self._behind(rig, s):
                self.wisp(cv, rig, name)


# Floating, a little hunched, sleeves held up in front of the chest.
STANCE = REST.but(
    turn=0.42, airborne=True, lift=2.0, lean=0.03, bend=0.12, shrug=0.4, head_tilt=0.10, head_dy=-0.6, arm_n=(0.05, 1.15), arm_f=(0.85, 0.70),
    arm_f_front=False, prop_f="lantern", x={"rod": 1.1},
)


def _hover(pose: Pose, p: float, beats: float = 1.0, height: float = 1.8) -> Pose:
    return pose.but(airborne=True, lift=2.0 + height * wave(p * beats)).plus(orbit=p)


@mo.motion(period=6.4, steps=64)
def idle(p: float) -> Pose:
    b, s = wave(p * 2.0), wave(p)
    look = mo.plateau(p, 0.50, 0.76, 0.06)
    return STANCE.but(
        lift=2.4 + 1.9 * b, dx=1.4 * s, lean=0.03 + 0.03 * s, head_tilt=0.10 + 0.03 * b - 0.10 * look, turn=0.42 - 0.20 * look, look=-0.9 * look,
        breath=b, arm_n=(0.05 + 0.04 * b, 1.15 + 0.05 * b), arm_f=(0.85 - 0.04 * b, 0.70 + 0.04 * b),
    ).plus(orbit=p)


def _glide(p: float) -> Pose:
    s = wave(p)
    return STANCE.but(turn=0.75, lift=2.6 + 1.4 * s, lean=0.16 + 0.02 * s, bend=0.08, head_tilt=0.02, arm_n=(-0.15 + 0.08 * s, 1.10),
                      arm_f=(1.05, 0.45)).plus(orbit=p)


def _flee(p: float) -> Pose:
    s = wave(p)
    return STANCE.but(turn=0.95, lift=4.0 + 1.0 * s, lean=0.62, bend=0.02, head_tilt=-0.34, arm_n=(-1.30, -0.15), arm_f=(-1.05, -0.20), arm_n_front=True,
                      prop_f=None).plus(orbit=p)


@mo.motion(period=4.8, steps=40, expression="asleep")
def sleep(p: float) -> Pose:
    b = wave(p)
    return STANCE.but(lift=-1.0 + 1.2 * b, lean=0.10, bend=0.26, head_tilt=0.34 + 0.05 * b, head_dy=-1.6, arm_n=(0.10, 0.35), arm_f=(0.40, 0.30)).plus(orbit=p)


_WHIRL = (
    STANCE.but(turn=0.20, lift=8.0, lean=-0.04, bend=-0.14, head_tilt=-0.12, arm_n=(-1.95, -0.35), arm_f=(1.95, 0.35), arm_f_front=True, prop_f="lantern",
               x={"rod": 0.2, "wide": 1.0}),
    STANCE.but(turn=0.45, lift=5.0, lean=0.08, bend=0.08, head_tilt=0.12, arm_n=(-1.20, -0.35), arm_f=(1.35, 0.30), arm_f_front=True, prop_f="lantern",
               x={"rod": 0.8, "wide": 0.6}),
)


@mo.motion(period=2.4, steps=48, expression="calm")
def signature(p: float) -> Pose:
    pose = keyed(p, [(0.0, _WHIRL[0]), (0.5, _WHIRL[1])], loop=True)
    return pose.plus(orbit=2.0 * p)


@mo.motion(period=3.6, steps=48, expression="shy")
def quirk(p: float) -> Pose:
    """Hides behind both sleeves, dares a peek."""
    hide = STANCE.but(turn=0.20, lift=0.5, lean=0.05, bend=0.20, shrug=1.0, head_tilt=0.16, head_dy=-1.6, prop_f=None, arm_n=(1.50, 1.55),
                      arm_f=(-1.50, -1.55), arm_f_front=True, expression="calm", x={"limp": 0.0})
    peek = hide.but(turn=0.45, head_dy=0.4, head_tilt=-0.10, bend=0.10, arm_n=(1.00, 1.90), arm_f=(-1.00, -1.90), look=0.8, expression="shy")
    pose = keyed(p, [(0.0, hide), (0.42, hide.but(dx=0.6)), (0.54, peek, mo.snap), (0.86, peek.but(dx=1.0))], loop=True)
    return pose.but(lift=pose.lift + 1.2 * wave(p * 2.0)).plus(orbit=p)


def _dance(p: float) -> Pose:
    s, c = wave(p), wave(p, 0.25)
    return STANCE.but(turn=0.25, lift=3.6 + 2.0 * wave(p * 2.0), dx=3.4 * s, lean=0.12 * s, bend=-0.10 * s, head_tilt=0.14 * s, prop_f=None, arm_n=(-1.35 - 0.55 * s, -0.40),
                      arm_f=(1.35 - 0.55 * s, 0.40), arm_f_front=True, expression="happy", x={"limp": 0.0}).plus(orbit=p, wide=0.5 + 0.5 * c)


def _drifting(base: mo.Motion, **fixed: object) -> mo.Motion:
    return mo.extend(base, lambda pose, p: _hover(pose, p).but(**fixed))


register(
    CharacterDef(
        id="yurei",
        name="Lantern Yurei",
        tagline="Shy floating ghost girl who drifts behind friends with a pale hitodama lantern",
        home_scene="bamboo",
        figure=Yurei,
        materials=[
            ramp("skin", [(142, 150, 206), (196, 206, 240), (236, 242, 255), (247, 250, 255), (255, 255, 255)]),
            ramp("blush", [(170, 150, 220), (206, 160, 230), (232, 184, 240), (236, 208, 246), (244, 226, 250)]),
            M("hair", (158, 186, 244)),
            M("fade", (132, 236, 232)),
            M("iris", (40, 206, 196)),
            M("top", (240, 244, 255), value_span=0.24),
            M("sleeve", (240, 244, 255), value_span=0.24),
            M("bottom", (232, 238, 255), value_span=0.26),
            M("trim", (120, 158, 240)),
            M("obi", (92, 104, 206)),
            M("cloth", (252, 252, 255), value_span=0.18),
            M("legwear", (238, 243, 255)),
            M("shoe", (238, 243, 255)),
            M("wood", (96, 74, 110)),
            M("lamp", (255, 214, 120), emissive=True),
            M("flame", (110, 250, 226), emissive=True),
        ],
        motions=mo.repertoire(
            STANCE,
            idle=idle,
            walk=mo.Motion(_glide, 1.8, 36, True, None, travel=70.0),
            dash=mo.Motion(_flee, 0.8, 18, True, "surprised", travel=130.0),
            dance=mo.Motion(_dance, 2.4, 48, True, "joy"),
            wave=_drifting(mo.wave_from(STANCE), arm_n=(0.05, 1.15)),
            slump=_drifting(mo.slump),
            stretch=_drifting(mo.stretch),
            sleep=sleep,
            signature=signature,
            quirk=quirk,
        ),
        traits=Traits(energy=0.35, sociability=0.2, playfulness=0.35, focus=0.55, shyness=0.95),
        accent=(120, 242, 224),
        vfx="wisps",
        levitates=True,
        quirk="fades into thin air and peeks out shyly",
        signature="Hitodama Wisp Swirl",
        chatter=("U-um... boo...", "D-don't look at me...", "*floats quietly*", "Cold lantern...", "Eep?!"),
    )
)
