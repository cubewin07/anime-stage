"""Shadow Ninja — silent scarf shinobi: silver hair, half mask, twin kunai."""

from __future__ import annotations

import math

from anime_stage.engine import motion as mo
from anime_stage.engine.figure import (
    G_ARM_F, G_ARM_N, G_EXTRA, G_HAT, G_HEAD, G_LEG_F, G_LEG_N, G_PROP, G_TORSO, Humanoid, Rig,
)
from anime_stage.engine.pose import REST, Pose, keyed, wave
from anime_stage.engine.raster import Canvas, Point, quad, spline
from anime_stage.roster import CharacterDef, Traits, ramp, register, soft


class Ninja(Humanoid):
    lower = "pants"
    sh_w = 6.6
    eye_w = 5.5
    eye_h = 6.2
    eye_slant = 0.75
    default_expression = "focused"
    blush_always = False
    fringe_line = (
        (-21.0, 4.0), (-21.5, -6.0), (-15.0, 6.5), (-15.5, -1.0), (-9.0, 8.5), (-9.5, 0.0), (-3.0, 10.0), (1.0, -4.5),
        (4.5, 9.0), (9.5, 0.0), (11.5, 8.0), (17.5, -2.0), (17.5, 5.0), (21.5, -6.5), (21.0, 4.0),
    )

    def leg_materials(self, far: bool):
        return ("bottom", "legwear", "shoe")

    def back(self, cv: Canvas, rig: Rig) -> None:
        cv.fade(self.m("scarf"), rig.neck[1] - 2.0, rig.neck[1] - 24.0)
        self.scarf_tails(cv, rig, "scarf", length=38.0, width=7.0, angle=-1.25, flap=rig.pose.ch("flap"))

    def hair_back(self, cv: Canvas, rig: Rig) -> None:
        h = rig.head
        cv.fade(self.m("hair"), h.oy + 10.0, h.oy - 22.0)
        self.tufts(cv, rig, ((72, 5.0, 10.0), (100, 8.0, 11.0), (126, 9.0, 11.0), (152, 9.5, 12.0), (176, 9.0, 12.0),
                             (200, 8.0, 12.0), (44, 5.0, 10.0), (14, 5.0, 10.0), (-8, 5.0, 10.0)))
        self.bob(cv, rig, drop=14.0, width=21.5, tips=5, flick=2.6)

    def hair_front(self, cv: Canvas, rig: Rig) -> None:
        self.fringe(cv, rig, part=-4.0, spikes=((34, 5.0, -8), (60, 6.0, -7), (86, 7.0, 8), (108, 7.0, 10)))
        self.side_locks(cv, rig, length=17.0, width=4.6, curl=2.0)

    def nose(self, cv: Canvas, rig: Rig) -> None:
        return

    def mouth(self, cv: Canvas, rig: Rig, kind: str) -> None:
        # Half mask over the nose and mouth; a crease hints at the expression underneath.
        h = rig.head
        fx = rig.fx
        mask = self.m("mask")
        top = quad(h.pt(fx - 26.0, -9.0), h.pt(fx + 0.8, -10.2), h.pt(fx + 26.0, -9.0), 8)
        cv.shape(top + [h.pt(fx + 26.0, -9.0), h.pt(fx + 26.0, -26.0), h.pt(fx - 26.0, -26.0)], mask, 2, only_grp=G_HEAD,
                 only=(self.m("skin"), self.m("blush")))
        cv.stroke(top, mask, 3, width=0.5, only=mask)
        cv.tone_ellipse(h.pt(-14.0 * cv.light_dir, -16.0)[0], h.pt(0, -16.0)[1], 9.0, 6.0, -1, mats=mask)
        cv.tone_curve(h.pt(fx - 9.0, -17.4), h.pt(fx - 3.0, -14.6), h.pt(fx + 1.2, -12.6), -1, width=0.5, mats=mask)
        if kind in ("open", "sing", "grin", "o") and cv.scale >= 0.5:
            cv.curve(h.pt(fx - 2.0, -14.4), h.pt(fx + 0.8, -16.6), h.pt(fx + 3.6, -14.4), mask, 0, width=0.4, only=mask)

    def outfit(self, cv: Canvas, rig: Rig) -> None:
        t = rig.torso
        f = rig.far
        self.collar_cross(cv, rig, "trim", depth=8.0, width=1.2)
        # Chest strap with pouches, and a sash.
        cv.stroke([t.pt(-6.4, 17.0), t.pt(5.4 * f, 7.4)], self.m("strap"), 2, width=1.7, only_grp=G_TORSO)
        for k in (0.42, 0.68):
            c = t.pt(-6.4 + (5.4 * f + 6.4) * k, 17.0 - 9.6 * k)
            cv.poly([(c[0] - 1.3, c[1] + 1.2), (c[0] + 1.3, c[1] + 1.2), (c[0] + 1.2, c[1] - 1.4), (c[0] - 1.2, c[1] - 1.4)],
                    self.m("steel"), 2, r=0.2, grp=G_EXTRA)
        self.band(cv, rig, 4.8, 7.4, "strap", 2)

    def collar(self, cv: Canvas, rig: Rig) -> None:
        self.scarf_wrap(cv, rig, "scarf", r=4.0, w=9.0)

    def arm_detail(self, cv, rig, far, sh, el, hand, base) -> None:
        g = G_ARM_F if far else G_ARM_N
        a = (hand[0] + (el[0] - hand[0]) * 0.72, hand[1] + (el[1] - hand[1]) * 0.72)
        b = (hand[0] + (el[0] - hand[0]) * 0.12, hand[1] + (el[1] - hand[1]) * 0.12)
        cv.capsule(a, b, 2.5, 2.2, self.m("steel"), base, grp=g, form=1.0, bevel=1.6)
        for k in (0.30, 0.54):
            c = (hand[0] + (el[0] - hand[0]) * k, hand[1] + (el[1] - hand[1]) * k)
            dx, dy = el[0] - hand[0], el[1] - hand[1]
            n = math.hypot(dx, dy) or 1.0
            cv.stroke([(c[0] - dy / n * 4, c[1] + dx / n * 4), (c[0] + dy / n * 4, c[1] - dx / n * 4)], self.m("strap"), 2,
                      width=0.6, only=self.m("steel"), only_grp=g)

    def leg_detail(self, cv, rig, far, hipj, knee, ank) -> None:
        g = G_LEG_F if far else G_LEG_N
        for k in (0.15, 0.45, 0.75):  # wrapped shins
            c = (knee[0] + (ank[0] - knee[0]) * k, knee[1] + (ank[1] - knee[1]) * k)
            cv.tone_curve((c[0] - 4.0, c[1] + 0.9), c, (c[0] + 4.0, c[1] - 0.9), -1, mats=self.m("legwear"), grps=g)

    def headwear(self, cv: Canvas, rig: Rig) -> None:
        h = rig.head
        # Fox mask worn on the side of the head.
        c = h.pt(-15.5 + rig.fx * 0.2, 14.0)
        f = type(h)(c, h.rot + 0.42)
        w = self.m("fox")
        for s in (-1, 1):
            cv.shape([f.pt(s * 1.2, 5.2), f.pt(s * 7.4, 12.6), f.pt(s * 7.2, 3.0)], w, 2, grp=G_HAT, form=1.0, bevel=1.6, cast=1.0)
            cv.shape([f.pt(s * 3.2, 5.6), f.pt(s * 6.6, 10.4), f.pt(s * 6.2, 4.4)], self.m("mark"), 2, only=w)
        cv.shape(spline([f.pt(-7.6, 4.0), f.pt(0, 6.4), f.pt(7.6, 4.0), f.pt(6.0, -3.0), f.pt(1.6, -8.4), f.pt(-1.6, -8.4),
                         f.pt(-6.0, -3.0)], closed=True, n=4), w, 2, grp=G_HAT, form=1.0, bevel=2.6, cast=1.2)
        for s in (-1, 1):
            cv.curve(f.pt(s * 1.9, -1.0), f.pt(s * 3.8, 1.4), f.pt(s * 5.8, 1.6), self.m("lash_"), 1, width=0.8, only=w)
            cv.stroke([f.pt(s * 6.6, -1.6), f.pt(s * 3.6, -3.4)], self.m("mark"), 2, width=0.8, only=w)
        cv.dot(*f.pt(0, -6.8), self.m("lash_"), 1, r=0.8)
        cv.poly([f.pt(-1.0, 5.6), f.pt(1.0, 5.6), f.pt(0, 2.4)], self.m("mark"), 2, only=w)

    def held(self, cv: Canvas, rig: Rig, name: str, hand: Point, ang: float, far: bool) -> None:
        if name != "kunai":
            return
        direction = rig.pose.ch("kunai_f" if far else "kunai_n", 2.6)
        dx, dy = math.sin(direction), math.cos(direction)
        self.rod(cv, hand, direction, 3.0, 3.0, "strap", r=0.9)
        a = (hand[0] + dx * 2.8, hand[1] + dy * 2.8)
        tip = (hand[0] + dx * 15.0, hand[1] + dy * 15.0)
        for s, sh_ in ((-1, 2), (1, 4)):
            w = (hand[0] + dx * 6.5 + s * dy * 2.3, hand[1] + dy * 6.5 - s * dx * 2.3)
            cv.poly([a, w, tip], self.m("steel"), sh_, r=0.15, grp=G_PROP)
        ring = (hand[0] - dx * 4.8, hand[1] - dy * 4.8)
        cv.dot(ring[0], ring[1], self.m("steel"), 2, r=1.6, grp=G_PROP)
        self.grip(cv, hand)


def _scarf(pose: Pose, p: float) -> Pose:
    return pose.but(x={"flap": wave(p, 0.2)})


def _dash(pose: Pose, p: float) -> Pose:
    return pose.but(prop_n="kunai", prop_f="kunai", x={"flap": wave(p), "kunai_n": -1.9, "kunai_f": -1.9})


_COIL = REST.but(
    turn=0.6, lean=0.30, head_tilt=-0.14, head_dy=-0.5,
    leg_n=(-0.30, 0.75), leg_f=(0.85, 1.25),
    arm_n=(0.95, 1.40), prop_n="kunai", arm_f=(0.55, -1.50), arm_f_front=True, prop_f="kunai",
    sway=1.0, x={"kunai_n": -0.5, "kunai_f": 0.6, "flap": -1.0},
)
_BURST = REST.but(
    turn=0.4, lean=0.06, head_tilt=-0.05, airborne=True, lift=3.0,
    leg_n=(-0.75, 0.50), leg_f=(0.80, 1.10),
    arm_n=(-1.75, -0.20), prop_n="kunai", arm_f=(1.85, 0.20), arm_f_front=True, prop_f="kunai",
    sway=-2.4, bounce=-1.5, x={"kunai_n": -1.5, "kunai_f": 1.5, "flap": 1.0},
)


@mo.motion(period=1.2, steps=12, expression="angry")
def signature(p: float) -> Pose:
    return keyed(p, [(0.0, _COIL), (0.35, _COIL.but(lean=0.34)), (0.5, _BURST), (0.8, _BURST.but(lift=1.0))],
                 loop=True)


@mo.motion(period=2.6, steps=12, expression="focused")
def quirk(p: float) -> Pose:
    s = wave(p)
    return REST.but(
        turn=0.35 + 0.3 * s, lean=0.22, head_dx=1.6 * s, look=s, head_dy=-0.4,
        leg_n=(0.85, 1.75), leg_f=(1.20, 2.05),  # crouched low, scanning
        arm_n=(0.30, 1.30), arm_f=(0.65, 1.00), arm_f_front=True, prop_f="kunai",
        x={"kunai_f": 0.4, "flap": 0.4 * s},
    )


register(
    CharacterDef(
        id="ninja",
        name="Shadow Ninja",
        tagline="Silent scarf shinobi who vanishes in smoke and strikes with twin kunai",
        home_scene="bamboo",
        figure=Ninja,
        materials=[
            soft("hair", (242, 244, 255), (186, 188, 228), tip=(164, 206, 238), tip_shadow=(122, 150, 210)),
            ramp("iris", [(10, 62, 92), (18, 122, 138), (54, 214, 194), (142, 248, 214), (232, 255, 244)]),
            soft("top", (72, 74, 116), (48, 46, 84)),
            soft("sleeve", (72, 74, 116), (48, 46, 84)),
            soft("trim", (122, 126, 172), (84, 84, 132)),
            soft("bottom", (62, 62, 102), (42, 40, 74)),
            soft("legwear", (150, 154, 194), (106, 106, 156)),
            soft("shoe", (52, 48, 82), (36, 30, 58)),
            soft("mask", (76, 78, 122), (52, 50, 90)),
            soft("strap", (52, 48, 84), (36, 32, 60)),
            soft("scarf", (74, 220, 204), (40, 160, 176), tip=(92, 150, 240), tip_shadow=(66, 100, 200)),
            soft("steel", (220, 226, 244), (156, 162, 204)),
            soft("fox", (255, 252, 250), (220, 204, 222)),
            soft("mark", (236, 74, 86), (180, 42, 78)),
            ramp("lash_", [(30, 14, 40), (52, 26, 58), (72, 40, 76), (96, 60, 98), (126, 88, 126)]),
        ],
        motions={
            "idle": mo.extend(mo.idle, _scarf),
            "walk": mo.extend(mo.walk, lambda pose, p: pose.but(x={"flap": wave(p * 2.0)})),
            "dash": mo.extend(mo.dash, _dash),
            "signature": signature,
            "quirk": quirk,
        },
        traits=Traits(energy=0.75, sociability=0.25, playfulness=0.4, focus=0.9, shyness=0.45),
        accent=(86, 226, 212),
        vfx="smoke",
        quirk="vanishes in a puff of smoke and peeks out",
        signature="Smoke-Bomb Kunai Blitz",
        chatter=("...", "*poof*", "Behind you.", "Shadow style.", "Mission awaits."),
    )
)
