"""Starlight Idol — twin-tailed pop idol: ribbons, frilled dress, star microphone."""

from __future__ import annotations

import math

from anime_stage.engine import motion as mo
from anime_stage.engine.figure import (
    G_ARM_F, G_ARM_N, G_EXTRA, G_LEG_F, G_LEG_N, G_NECK, G_PROP, G_TORSO, Humanoid, Rig,
)
from anime_stage.engine.pose import REST, Pose, keyed, wave
from anime_stage.engine.raster import Canvas, Point, quad
from anime_stage.roster import M, CharacterDef, Traits, ramp, register, soft


class Idol(Humanoid):
    lower = "skirt"
    sleeve = "short"
    skirt_len = 10.0
    skirt_flare = 13.5
    eye_w = 5.9
    eye_h = 7.3
    eye_slant = -0.1
    default_expression = "happy"
    fringe_line = (
        (-21.0, 3.5), (-19.5, -7.0), (-14.5, 6.5), (-13.0, 0.5), (-8.0, 9.5), (-7.0, 0.5), (-2.0, 10.5),
        (6.0, -0.5), (8.0, 8.5), (13.5, 1.0), (14.5, 6.0), (19.5, -6.5), (21.0, 3.5),
    )

    def leg_materials(self, far: bool):
        return ("skin", "legwear", "shoe")

    def hair_back(self, cv: Canvas, rig: Rig) -> None:
        h = rig.head
        cv.fade(self.m("hair"), h.oy - 4.0, h.oy - 34.0)
        self.bob(cv, rig, drop=15.0, width=21.5, tips=5)
        for side in (-1, 1):  # big bouncy tails, curling out at the ends
            a = h.pt(side * 19.0 - rig.turn * 1.5, 14.0)
            self.tress(cv, rig, a, 44.0 if side < 0 else 42.0, 14.0, angle=side * 0.52, curl=side * 7.5, shade=2, flip=side,
                       wave=-3.0 * side, root=0.40, split=0.8)

    def hair_front(self, cv: Canvas, rig: Rig) -> None:
        self.fringe(cv, rig, part=-2.0)
        self.ahoge(cv, rig, x=-1.0, size=8.5, lean=1.0)
        self.side_locks(cv, rig, length=24.0, width=4.8, curl=2.6)
        for side in (-1, 1):
            self.bow(cv, rig.head.pt(side * 18.5 + rig.fx * 0.2, 16.0), 6.0, "ribbon", rot=-side * 0.55, tails=7.0)
        c = rig.head.pt(rig.fx * 0.4 + 11.5, 11.5)
        self.star(cv, c, 3.6, "star", rot=0.2)

    def star(self, cv: Canvas, c: Point, r: float, mat: str, rot: float = 0.0) -> None:
        pts = [(c[0] + math.sin(rot + i * math.pi / 5) * (r if i % 2 == 0 else r * 0.46),
                c[1] + math.cos(rot + i * math.pi / 5) * (r if i % 2 == 0 else r * 0.46)) for i in range(10)]
        cv.poly(pts, self.m(mat), 3, r=0.25, grp=G_PROP)

    def lower_garment(self, cv: Canvas, rig: Rig) -> None:
        self.skirt(cv, rig, self.skirt_len + 2.6, self.skirt_flare + 0.6, mat="frill", pleats=10, waist_v=7.6)
        self.skirt(cv, rig, self.skirt_len, self.skirt_flare, pleats=6, puff=1.0, trim="frill", trim_w=0.8)

    def outfit(self, cv: Canvas, rig: Rig) -> None:
        t = rig.torso
        f = rig.far
        # White bodice front with lacing, a waist ribbon and a big chest bow.
        cv.poly([t.pt(-3.0, 18.0), t.pt(3.2 * f, 18.0), t.pt(2.0 * f, 7.0), t.pt(-1.8, 7.0)], self.m("frill"), 2,
                only_grp=G_TORSO)
        for v in (11.4, 9.4):
            cv.stroke([t.pt(-1.8, v + 0.7), t.pt(2.0 * f, v - 0.7)], self.m("ribbon"), 2, width=0.4, only=self.m("frill"),
                      only_grp=G_TORSO)
        self.band(cv, rig, 6.4, 8.0, "ribbon", 2)
        self.bow(cv, t.pt(-6.6, 6.8), 4.6, "ribbon", rot=0.3, tails=9.0)

    def collar(self, cv: Canvas, rig: Rig) -> None:
        n, f = rig.neck, rig.far
        for sh, k in ((rig.sh_n, 1.0), (rig.sh_f, f)):  # puff sleeves
            cv.ellipse(sh[0] + (-0.8 if k == 1.0 else 0.8), sh[1] - 0.6, 4.2 * k + 0.3, 3.7, self.m("sleeve"), 2, grp=G_EXTRA,
                       form=1.0, bevel=2.6, cast=0.9, hi=0.7)
        cv.stroke(quad((n[0] - 4.6, n[1] + 0.2), (n[0] + 0.3, n[1] - 3.4), (n[0] + 4.6 * f, n[1] + 0.2), 6), self.m("frill"), 2,
                  width=2.0, grp=G_NECK)
        self.bow(cv, (n[0] + 0.5, n[1] - 3.8), 4.6, "ribbon", tails=6.0)
        cv.ellipse(n[0] + 0.5, n[1] - 3.8, 1.3, 1.5, self.m("gem"), 3, grp=G_PROP)

    def leg_detail(self, cv, rig, far, hipj, knee, ank) -> None:
        top = (knee[0] + (ank[0] - knee[0]) * 0.14, knee[1] + (ank[1] - knee[1]) * 0.14)
        cv.capsule(knee, top, self.leg_r[1] + 0.7, self.leg_r[1] + 0.7, self.m("frill"), 1 if far else 2,
                   grp=G_LEG_F if far else G_LEG_N, form=1.0, bevel=1.4)
        if not far:
            self.bow(cv, (knee[0], knee[1] - 1.2), 2.4, "ribbon")

    def arm_detail(self, cv, rig, far, sh, el, hand, base) -> None:
        a = (hand[0] + (el[0] - hand[0]) * 0.10, hand[1] + (el[1] - hand[1]) * 0.10)
        b = (hand[0] + (el[0] - hand[0]) * 0.26, hand[1] + (el[1] - hand[1]) * 0.26)
        cv.capsule(a, b, 2.3, 2.3, self.m("frill"), base, grp=G_ARM_F if far else G_ARM_N, form=1.0, bevel=1.4)

    def held(self, cv: Canvas, rig: Rig, name: str, hand: Point, ang: float, far: bool) -> None:
        if name != "mic":
            return
        direction = rig.pose.ch("mic", 0.2)
        tip, _ = self.rod(cv, hand, direction, 6.0, 3.5, "gear", r=1.2, form=1.0, bevel=1.0)
        cv.ellipse(tip[0], tip[1], 2.7, 2.7, self.m("gem"), 2, grp=G_PROP, form=1.0, bevel=1.8, hi=0.3)
        self.star(cv, (tip[0], tip[1]), 2.0, "star")
        self.grip(cv, hand)


_SING_A = REST.but(
    turn=0.3, dx=-1.6, lean=-0.05, head_tilt=-0.10,
    arm_n=(0.50, 2.05), prop_n="mic",
    arm_f=(2.45, 0.30), arm_f_front=True,
    leg_n=(-0.16, 0.0), leg_f=(0.34, 0.45),
    sway=1.2, x={"mic": 0.9},
)
_SING_B = REST.but(
    turn=0.45, dx=1.6, lean=0.06, head_tilt=0.10,
    arm_n=(0.60, 2.00), prop_n="mic",
    arm_f=(1.35, 0.10), arm_f_front=True,
    leg_n=(-0.34, 0.40), leg_f=(0.18, 0.0),
    sway=-1.2, x={"mic": 0.9},
)


@mo.motion(period=1.3, steps=14, expression="sing")
def signature(p: float) -> Pose:
    return keyed(p, [(0.0, _SING_A), (0.5, _SING_B)], loop=True)


@mo.motion(period=1.8, steps=12, expression="wink")
def quirk(p: float) -> Pose:
    s = wave(p)
    return REST.but(
        turn=0.15, dx=1.5 * s, lean=0.05 * s, head_tilt=0.14,
        arm_f=(2.10, 1.35), arm_f_front=True,  # peace sign by the eye
        arm_n=(-0.55, 1.30),
        leg_n=(-0.14, 0.0), leg_f=(0.30, 0.50),
        sway=1.0 * s,
    )


def _mic(pose: Pose, p: float) -> Pose:
    return pose.but(prop_n="mic", x={"mic": 0.2})


register(
    CharacterDef(
        id="idol",
        name="Starlight Idol",
        tagline="Twin-tailed pop idol with a star mic who turns every stage into an encore",
        home_scene="festival",
        figure=Idol,
        materials=[
            soft("hair", (255, 222, 132), (242, 170, 100), tip=(255, 164, 184), tip_shadow=(240, 112, 158)),
            ramp("iris", [(28, 40, 130), (44, 96, 204), (84, 174, 255), (160, 226, 255), (238, 252, 255)]),
            soft("top", (255, 146, 188), (224, 92, 160)),
            soft("sleeve", (255, 146, 188), (224, 92, 160)),
            soft("bottom", (255, 146, 188), (224, 92, 160)),
            soft("frill", (255, 250, 254), (236, 204, 230)),
            soft("ribbon", (244, 78, 136), (186, 40, 116)),
            soft("legwear", (255, 250, 254), (232, 204, 230)),
            soft("shoe", (244, 78, 136), (186, 40, 116)),
            soft("gear", (74, 62, 112), (50, 40, 82)),
            soft("gem", (130, 214, 255), (92, 146, 236)),
            M("star", (255, 232, 120), emissive=True),
        ],
        motions={
            "dance": mo.extend(mo.dance, _mic),
            "signature": signature,
            "quirk": quirk,
        },
        traits=Traits(energy=0.85, sociability=0.95, playfulness=0.8, focus=0.5, shyness=0.05),
        accent=(255, 128, 206),
        vfx="spotlight",
        quirk="practises idol poses and waves to the crowd",
        signature="Spotlight Encore",
        chatter=("Thank you all~!", "Encore! Encore!", "Wave your glowsticks!", "Love & sparkle~!", "Ready, set, sing!"),
    )
)
