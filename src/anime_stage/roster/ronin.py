"""Storm Ronin — stoic swordsman: indigo topknot, billowing crimson scarf, lightning katana."""

from __future__ import annotations

import math

from anime_stage.engine import motion as mo
from anime_stage.engine.figure import G_BACK, G_EXTRA, G_LEG_F, G_LEG_N, G_LOWER, G_PROP, Humanoid, Rig
from anime_stage.engine.pose import REST, Pose, keyed, wave
from anime_stage.engine.raster import Canvas, Point
from anime_stage.roster import M, CharacterDef, Traits, ramp, register, soft


class Ronin(Humanoid):
    lower = "pants"
    sh_w = 7.0
    waist_w = 5.0
    chest_w = 6.3
    leg_r = (4.8, 5.0, 4.8)  # wide hakama legs
    arm_r = (2.6, 2.4, 2.0)
    sleeve_drop = 7.5
    sleeve_trim = "gold"
    eye_w = 5.4
    eye_h = 6.2
    eye_slant = 0.7
    shoe_len = 4.0
    blush_always = False
    default_expression = "focused"
    fringe_line = (
        (-21.0, 3.0), (-20.0, -9.0), (-15.0, 6.0), (-13.5, -1.5), (-8.0, 9.5), (-1.5, -3.5),
        (2.0, 9.5), (4.0, 1.0), (9.5, 9.0), (17.0, -1.5), (17.5, 5.0), (20.5, -8.0), (21.0, 3.0),
    )

    def back(self, cv: Canvas, rig: Rig) -> None:
        self.scarf_tails(cv, rig, "scarf", length=33.0, width=7.0, flap=rig.pose.ch("flap"))
        self.sheathed(cv, rig, with_sword=not (rig.pose.prop_f or rig.pose.prop_n))

    def sheathed(self, cv: Canvas, rig: Rig, with_sword: bool) -> None:
        a = rig.torso.pt(-2.5, 5.5)
        d = (-math.cos(0.50), -math.sin(0.50))
        tip = (a[0] + d[0] * 25.0, a[1] + d[1] * 25.0 + 3.0)
        cv.lock((a[0] - d[0] * 3.0, a[1] - d[1] * 3.0), (a[0] + d[0] * 13.0, a[1] + d[1] * 13.0 - 1.5), tip, 1.5, 1.1,
                self.m("sheath"), 2, grp=G_BACK, form=1.0, bevel=1.0, hi=0.4)
        cv.ellipse(tip[0], tip[1], 1.4, 1.4, self.m("gold"), 2, grp=G_BACK)

    def hilt(self, cv: Canvas, rig: Rig) -> None:
        a = rig.torso.pt(-2.5, 5.5)
        d = (-math.cos(0.50), -math.sin(0.50))
        g = (a[0] - d[0] * 7.0, a[1] - d[1] * 7.0)
        end = (g[0] - d[0] * 8.5, g[1] - d[1] * 8.5)
        cv.capsule(g, end, 1.25, 1.25, self.m("hilt"), 2, grp=G_PROP, cast=0.8)
        for k in (0.3, 0.55, 0.8):
            p = (g[0] + (end[0] - g[0]) * k, g[1] + (end[1] - g[1]) * k)
            cv.dot(p[0], p[1], self.m("trim"), 2, r=0.45, only=self.m("hilt"))
        cv.capsule((g[0] - d[1] * 2.3, g[1] + d[0] * 2.3), (g[0] + d[1] * 2.3, g[1] - d[0] * 2.3), 0.8, 0.8, self.m("gold"),
                   2, grp=G_PROP)

    def hair_back(self, cv: Canvas, rig: Rig) -> None:
        h = rig.head
        cv.fade(self.m("hair"), h.oy + 14.0, h.oy - 22.0)
        # A high ponytail whipping back in the wind.
        a = h.pt(-8.0 - rig.turn * 3.0, 19.0)
        for ln, wd, ang, curl, sh in ((34.0, 8.0, -1.45, -7.0, 1), (50.0, 11.0, -0.72, -11.0, 1), (45.0, 11.0, -1.05, -12.0, 2)):
            self.tress(cv, rig, a, ln, wd, angle=ang, curl=curl, sway_k=1.6, flip=-1, wave=1.6, root=0.30, shade=sh, split=0.6)
        cv.capsule((a[0] - 2.6, a[1] - 1.0), (a[0] - 0.4, a[1] + 2.4), 2.6, 2.6, self.m("scarf"), 2, grp=G_EXTRA, form=1.0,
                   bevel=1.6)
        self.bob(cv, rig, drop=13.0, width=21.0, tips=5)
        self.tufts(cv, rig, ((150, 6.0, 9.0), (174, 7.0, 10.0), (196, 6.0, 9.0), (6, 5.0, 9.0), (-14, 5.0, 9.0)))

    def hair_front(self, cv: Canvas, rig: Rig) -> None:
        self.fringe(cv, rig, part=-5.0, spikes=((38, 4.5, -7), (66, 5.0, 8), (92, 6.0, 10), (140, 4.5, 9)))
        self.side_locks(cv, rig, length=22.0, width=5.4, curl=1.0)

    def lower_garment(self, cv: Canvas, rig: Rig) -> None:
        super().lower_garment(cv, rig)
        for hipj, ank, far in ((rig.hip_f, rig.ank_f, True), (rig.hip_n, rig.ank_n, False)):  # hakama pleats
            for dx in (-1.6, 1.3):
                cv.tone_curve((hipj[0] + dx * 0.5, hipj[1] + 2.0), (0.5 * (hipj[0] + ank[0]) + dx, 0.5 * (hipj[1] + ank[1])),
                              (ank[0] + dx * 1.3, ank[1] - 0.5), -1, width=0.5, mats=self.m("bottom"),
                              grps=(G_LEG_F,) if far else (G_LEG_N, G_LOWER))

    def outfit(self, cv: Canvas, rig: Rig) -> None:
        self.collar_cross(cv, rig, "trim", depth=9.0, under="scarf")
        self.band(cv, rig, 4.2, 7.0, "sash", 2)
        self.band(cv, rig, 5.2, 5.9, "gold", 2)
        if not (rig.pose.prop_f or rig.pose.prop_n):
            self.hilt(cv, rig)

    def collar(self, cv: Canvas, rig: Rig) -> None:
        self.scarf_wrap(cv, rig, "scarf", r=3.6, w=8.4)

    def held(self, cv: Canvas, rig: Rig, name: str, hand: Point, ang: float, far: bool) -> None:
        if name != "katana":
            return
        direction = rig.pose.ch("blade", 1.2)
        dx, dy = math.sin(direction), math.cos(direction)
        a = (hand[0] + dx * 2.0, hand[1] + dy * 2.0)
        tip = (hand[0] + dx * 36.0 - dy * 2.6, hand[1] + dy * 36.0 + dx * 2.6)
        mid = (hand[0] + dx * 20.0 + dy * 1.0, hand[1] + dy * 20.0 - dx * 1.0)
        cv.lock(a, mid, tip, 1.25, 0.5, self.m("blade"), 2, n=8, grp=G_PROP)
        cv.lock(a, mid, tip, 0.5, 0.2, self.m("blade"), 4, n=8)
        self.rod(cv, hand, direction, 1.8, 6.5, "hilt", r=1.2)
        g = (hand[0] + dx * 2.2, hand[1] + dy * 2.2)
        cv.capsule((g[0] - dy * 2.4, g[1] + dx * 2.4), (g[0] + dy * 2.4, g[1] - dx * 2.4), 0.9, 0.9, self.m("gold"), 2,
                   grp=G_PROP)
        self.grip(cv, hand)


def _idle(pose: Pose, p: float) -> Pose:
    return pose.but(arm_n=(-0.30, 0.55), x={"flap": wave(p, 0.3)})


def _walk(pose: Pose, p: float) -> Pose:
    return pose.but(x={"flap": wave(p * 2.0)})


_DRAW = REST.but(
    turn=0.75, lean=0.34, head_tilt=-0.14, dx=-2.0,
    leg_n=(-0.50, 0.30), leg_f=(0.78, 0.85),
    arm_n=(-0.55, 0.95), arm_f=(-0.35, 1.40), arm_f_front=True,
    sway=1.5, x={"flap": -1.0}, expression="focused",
)
_SLASH = REST.but(
    turn=0.85, lean=0.22, head_tilt=-0.08, dx=3.0,
    leg_n=(-0.80, 0.25), leg_f=(0.95, 0.70),
    arm_n=(-0.90, 0.20), arm_f=(1.45, 0.10), arm_f_front=True, prop_f="katana",
    sway=-3.0, x={"flap": 1.0, "blade": 1.35}, expression="angry",
)
_FOLLOW = _SLASH.but(arm_f=(2.35, 0.25), dx=3.5, sway=-1.5, x={"flap": 0.4, "blade": 0.25})


@mo.motion(period=1.5, steps=15, expression="focused")
def signature(p: float) -> Pose:
    return keyed(p, [(0.0, _DRAW), (0.30, _DRAW.but(lean=0.38)), (0.42, _SLASH), (0.62, _FOLLOW),
                     (0.85, _FOLLOW)], loop=True)


@mo.motion(period=3.2, steps=12, expression="calm")
def quirk(p: float) -> Pose:
    b = wave(p)
    return REST.but(
        turn=0.5, lean=0.10, breath=b, head_tilt=0.10, head_dy=-0.4 + 0.2 * b,
        leg_n=(1.70, 2.45), leg_f=(1.85, 2.55),  # seated in meditation
        arm_n=(0.55, 0.95), arm_f=(0.85, 0.60), arm_f_front=True, prop_f="katana",
        x={"blade": 1.25, "flap": 0.3 * b},
    )


register(
    CharacterDef(
        id="ronin",
        name="Storm Ronin",
        tagline="Stoic wandering swordsman whose iaijutsu splits the thunder",
        home_scene="rooftop",
        figure=Ronin,
        materials=[
            soft("hair", (72, 84, 158), (46, 50, 114), tip=(112, 176, 240), tip_shadow=(74, 116, 204)),
            ramp("iris", [(20, 34, 96), (34, 82, 170), (74, 160, 240), (150, 220, 255), (232, 250, 255)]),
            soft("top", (66, 76, 128), (44, 48, 94)),
            soft("sleeve", (66, 76, 128), (44, 48, 94)),
            soft("trim", (242, 240, 250), (198, 196, 226)),
            soft("bottom", (96, 100, 142), (66, 66, 108)),
            soft("sash", (48, 44, 84), (34, 28, 60)),
            soft("legwear", (96, 100, 142), (66, 66, 108)),
            soft("shoe", (176, 126, 96), (122, 80, 76)),
            soft("scarf", (236, 66, 82), (172, 34, 74)),
            soft("sheath", (62, 48, 88), (40, 30, 62)),
            soft("hilt", (70, 54, 100), (48, 36, 72)),
            soft("gold", (250, 206, 112), (212, 146, 82)),
            M("blade", (150, 236, 255), emissive=True),
        ],
        motions={
            "idle": mo.extend(mo.idle, _idle),
            "walk": mo.extend(mo.walk, _walk),
            "signature": signature,
            "quirk": quirk,
        },
        traits=Traits(energy=0.45, sociability=0.3, playfulness=0.2, focus=0.95, shyness=0.35),
        accent=(150, 200, 255),
        vfx="lightning",
        quirk="meditates, polishing his blade",
        signature="Raijin Iaijutsu",
        chatter=("...", "Steel decides.", "Hmph.", "The storm waits.", "Again."),
    )
)
