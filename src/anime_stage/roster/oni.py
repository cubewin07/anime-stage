"""Taiko Oni — horned festival drummer: wild red hair, happi coat, thunderous sticks."""

from __future__ import annotations

import math

import numpy as np

from anime_stage.engine import motion as mo
from anime_stage.engine.figure import G_ARM_F, G_ARM_N, G_EXTRA, G_HAT, G_LOWER, G_PROP, G_TORSO, Humanoid, Rig
from anime_stage.engine.pose import REST, Pose, wave
from anime_stage.engine.raster import Canvas, Point, quad
from anime_stage.roster import CharacterDef, Traits, ramp, register, soft


class Oni(Humanoid):
    lower = "shorts"
    sleeve = "short"
    sh_w = 6.8
    chest_w = 6.0
    arm_r = (2.7, 2.4, 2.0)
    leg_r = (4.2, 3.4, 2.6)
    eye_slant = 0.55
    default_expression = "happy"
    fringe_line = (
        (-21.0, 4.0), (-22.0, -6.0), (-15.5, 6.0), (-15.0, -1.0), (-9.5, 9.0), (-8.0, 1.0), (-3.0, 10.0),
        (2.0, -1.0), (4.5, 9.5), (10.0, 1.0), (11.5, 8.0), (17.0, -1.5), (17.5, 5.0), (22.0, -6.0), (21.0, 4.0),
    )

    def leg_materials(self, far: bool):
        return ("skin", "legwear", "shoe")

    def hair_back(self, cv: Canvas, rig: Rig) -> None:
        y = rig.head.oy
        cv.fade(self.m("hair"), y - 6.0, y - 32.0)
        self.tufts(cv, rig, ((168, 9.0, 13.0), (192, 10.0, 13.0), (12, 8.0, 13.0), (-12, 9.0, 13.0), (146, 6.0, 11.0),
                             (34, 5.0, 11.0)), bend=-0.25)
        self.mane(cv, rig, length=31.0, top=20.5, mid=29.0, bottom=24.0, tips=6, depth=10.0, wave=1.4)

    def hair_front(self, cv: Canvas, rig: Rig) -> None:
        self.fringe(cv, rig, volume=3.0, spikes=((26, 5.0, -8), (74, 4.0, -8), (154, 5.0, 8)))
        self.side_locks(cv, rig, length=22.0, width=5.6, curl=2.6)
        self.ahoge(cv, rig, x=-1.0, size=8.0, lean=-1.0)

    def lower_garment(self, cv: Canvas, rig: Rig) -> None:
        super().lower_garment(cv, rig)
        # Happi coat tails over the shorts.
        t = rig.torso
        sw = rig.sway * 0.4
        for side, k in ((-1, 1.0), (1, rig.far)):
            cv.shape(quad(t.pt(side * 5.6 * k, 7.0), t.pt(side * 7.6 * k + sw, 0.0), t.pt(side * 8.4 * k + sw, -5.0), 5)
                     + [t.pt(side * 8.4 * k + sw, -5.0), t.pt(side * 2.4 * k + sw, -4.2), t.pt(side * 1.6 * k, 7.0)],
                     self.m("top"), 2, grp=G_EXTRA, form=1.0, bevel=2.0, cast=0.9)
            cv.stroke([t.pt(side * 8.8 * k + sw, -3.6), t.pt(side * 2.2 * k + sw, -2.8)], self.m("lapel"), 2, width=1.0,
                      only=self.m("top"), only_grp=G_EXTRA)

    def outfit(self, cv: Canvas, rig: Rig) -> None:
        t = rig.torso
        f = rig.far
        # Open happi coat over a sarashi wrap.
        cv.poly([t.pt(-3.4, 20.0), t.pt(3.6 * f, 20.0), t.pt(2.8 * f, 6.0), t.pt(-2.6, 6.0)], self.m("skin"), 1,
                only_grp=G_TORSO)
        cv.poly([t.pt(-3.6, 15.0), t.pt(3.6 * f, 15.0), t.pt(3.4 * f, 7.0), t.pt(-3.4, 7.0)], self.m("wrap"), 2,
                only_grp=G_TORSO)
        for v in (12.8, 10.6):
            cv.stroke([t.pt(-3.2, v), t.pt(3.4 * f, v + 0.7)], self.m("wrap"), 1, width=0.4, only=self.m("wrap"))
        for side, k in ((-1, 1.0), (1, f)):
            cv.stroke([t.pt(side * 4.0 * k, 20.0), t.pt(side * 3.0 * k, 6.0)], self.m("lapel"), 2, width=1.5,
                      only_grp=G_TORSO)
        self.band(cv, rig, 4.6, 7.4, "obi", 2, grps=(G_TORSO, G_LOWER, G_EXTRA))
        # A twisted festival rope with its knot.
        self.bow(cv, t.pt(-2.6, 6.0), 3.2, "obi", rot=-0.2, tails=6.0)

    def collar(self, cv: Canvas, rig: Rig) -> None:
        n = rig.neck
        for k in np.linspace(0.0, 1.0, 8):  # wooden beads
            a = math.pi * (1.0 + float(k))
            cv.dot(n[0] + 0.4 + math.cos(a) * 5.0, n[1] - 0.6 + math.sin(a) * 4.6, self.m("bead"), 2, r=1.15, grp=G_EXTRA,
                   form=1.0, bevel=0.8, hi=0.4)

    def arm_detail(self, cv, rig, far, sh, el, hand, base) -> None:
        g = G_ARM_F if far else G_ARM_N
        for k, mat in ((0.12, "obi"), (0.34, "wrap")):
            c = (hand[0] + (el[0] - hand[0]) * k, hand[1] + (el[1] - hand[1]) * k)
            e = (hand[0] + (el[0] - hand[0]) * (k + 0.18), hand[1] + (el[1] - hand[1]) * (k + 0.18))
            cv.capsule(c, e, self.arm_r[2] + 0.5, self.arm_r[2] + 0.5, self.m(mat), base, grp=g, form=1.0, bevel=1.6)

    def headwear(self, cv: Canvas, rig: Rig) -> None:
        h = rig.head
        R = self.head_r
        horn = self.m("horn")
        for side in (-1, 1):
            k = 1.0 if side < 0 else 1.0 - 0.12 * rig.turn
            x = rig.fx * 0.5 + side * 10.5 * k
            a, b = h.pt(x - 3.4, R - 4.2), h.pt(x + 3.4, R - 4.2)
            tip = h.pt(x + side * 3.0 * k, R + 14.5)
            out, in_ = (a, b) if side < 0 else (b, a)
            pts = quad(out, h.pt(x + side * 7.4 * k, R + 5.0), tip, 6) + quad(tip, h.pt(x + side * 1.2 * k, R + 5.5), in_, 6) + [in_]
            cv.shape(pts, horn, 2, grp=G_HAT, form=1.0, bevel=2.2, cast=1.2, hi=0.6)
            for v in (0.5, 3.6):
                cv.tone_curve(h.pt(x - 4.0, R + v), h.pt(x, R + v - 1.6), h.pt(x + 5.0, R + v + 0.4), -1, width=0.5, mats=horn)
        cv.fade(horn, h.pt(0, R + 1.0)[1], h.pt(0, R + 13.0)[1])

    def mouth(self, cv: Canvas, rig: Rig, kind: str) -> None:
        super().mouth(cv, rig, kind)
        if cv.scale >= 0.6:  # a little fang
            p = rig.head
            x, y = rig.fx + 0.6 * rig.turn + 1.5, -13.9 if kind in ("open", "sing", "grin") else -14.9
            cv.poly([p.pt(x - 0.8, y + 0.4), p.pt(x + 0.8, y + 0.5), p.pt(x + 0.1, y - 1.4)], self.m("white"), 4,
                    r=cv.thin(0.0, 0.2))

    def held(self, cv: Canvas, rig: Rig, name: str, hand: Point, ang: float, far: bool) -> None:
        if name == "stick":
            d = ang + 3.14159 + (0.5 if far else -0.5) * rig.pose.ch("twirl")
            tip, _ = self.rod(cv, hand, d, 13.0, 3.0, "wood", r=1.25, form=1.0, bevel=1.0, hi=0.5)
            self.grip(cv, hand)

    def front(self, cv: Canvas, rig: Rig) -> None:
        if rig.pose.ch("drum") <= 0.0:
            return
        cx, cy = rig.hip[0] + 21.0, 17.0
        body, skin_ = self.m("drum"), self.m("drumhead")
        for x in (-5.5, 6.5):
            cv.capsule((cx + x * 0.5, cy - 6.0), (cx + x, 1.5), 1.4, 1.4, self.m("wood"), 1, grp=G_PROP)
        cv.ellipse(cx, cy, 11.5, 12.5, body, 2, grp=G_PROP, form=1.0, bevel=6.0)
        cv.ellipse(cx - 2.8, cy + 0.8, 8.2, 11.4, self.m("wood"), 2, rot=0.12, grp=G_PROP)
        cv.ellipse(cx - 3.2, cy + 0.9, 7.0, 10.2, skin_, 2 if rig.pose.ch("hit") < 0.5 else 3, rot=0.12, form=0.6, bevel=3.0)
        cv.ellipse(cx - 3.2, cy + 0.9, 3.0, 4.4, self.m("obi"), 2, rot=0.12)
        for a in (-0.9, -0.3, 0.3, 0.9):
            cv.dot(cx + 6.0 + 2.6 * (1 - abs(a)), cy + a * 9.0, self.m("gold"), 3, r=0.9)


def _sticks(pose: Pose, p: float) -> Pose:
    return pose.but(prop_n="stick", prop_f="stick")


@mo.motion(period=0.62, steps=10, expression="excited")
def signature(p: float) -> Pose:
    s = wave(p)
    up_n, up_f = max(0.0, s), max(0.0, -s)
    return REST.but(
        turn=0.78, lean=0.16 + 0.03 * abs(s), head_tilt=-0.06, head_dy=-0.4 * abs(s),
        arm_n=(0.75 + 1.35 * up_n, 0.75 - 0.40 * up_n), prop_n="stick",
        arm_f=(0.95 + 1.35 * up_f, 0.65 - 0.40 * up_f), arm_f_front=True, prop_f="stick",
        leg_n=(-0.42, 0.32), leg_f=(0.50, 0.50),
        sway=1.4 * s, bounce=-0.8 * abs(s),
        x={"drum": 1.0, "hit": 1.0 - abs(s)},
    )


@mo.motion(period=1.0, steps=12, expression="grin")
def quirk(p: float) -> Pose:
    s = wave(p)
    return REST.but(
        turn=0.2, head_tilt=0.08 * s, lean=-0.03,
        arm_n=(-1.35, -1.20), prop_n="stick", arm_f=(1.40, 1.15), arm_f_front=True, prop_f="stick",
        leg_n=(-0.22, 0.0), leg_f=(0.26, 0.0),
        sway=0.8 * s, x={"twirl": p * 12.566},
        expression="wink",
    )


register(
    CharacterDef(
        id="oni",
        name="Taiko Oni",
        tagline="Horned festival taiko drummer whose thunderous beats shake the matsuri",
        home_scene="festival",
        figure=Oni,
        materials=[
            ramp("skin", [(160, 72, 84), (232, 156, 134), (252, 204, 174), (255, 222, 198), (255, 238, 220)]),
            soft("hair", (242, 88, 82), (186, 42, 78), tip=(255, 178, 92), tip_shadow=(238, 108, 82)),
            ramp("iris", [(110, 40, 30), (190, 92, 30), (246, 182, 52), (255, 224, 110), (255, 250, 200)]),
            soft("top", (66, 98, 196), (42, 60, 148)),
            soft("sleeve", (66, 98, 196), (42, 60, 148)),
            soft("lapel", (252, 248, 255), (208, 202, 232)),
            soft("wrap", (255, 248, 240), (228, 206, 208)),
            soft("obi", (238, 78, 82), (180, 40, 74)),
            soft("bottom", (54, 50, 94), (36, 30, 66)),
            soft("legwear", (255, 250, 246), (216, 202, 220)),
            soft("shoe", (182, 122, 88), (128, 78, 72)),
            soft("horn", (255, 236, 206), (236, 190, 168), tip=(255, 158, 116), tip_shadow=(226, 102, 98)),
            soft("bead", (208, 104, 88), (148, 58, 72)),
            soft("gold", (252, 212, 122), (216, 152, 92)),
            soft("wood", (222, 172, 122), (170, 116, 96)),
            soft("drum", (182, 60, 66), (126, 32, 60)),
            soft("drumhead", (255, 244, 224), (232, 206, 190)),
        ],
        motions={
            "dance": mo.extend(mo.dance, _sticks),
            "special": mo.extend(mo.special, _sticks),
            "signature": signature,
            "quirk": quirk,
        },
        traits=Traits(energy=0.9, sociability=0.85, playfulness=0.75, focus=0.4, shyness=0.05),
        accent=(255, 110, 72),
        vfx="taiko",
        quirk="spins her drumsticks in a festival flourish",
        signature="Taiko Thunder Beat",
        chatter=("DON DON KA!", "Festival time!", "Feel that bass!", "Matsuri hype!", "One more beat!"),
    )
)
