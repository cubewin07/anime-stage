"""Crow Tengu — mischievous mountain tengu: crow wings, tokin cap, gale-summoning leaf fan."""

from __future__ import annotations

import math

from anime_stage.engine import motion as mo
from anime_stage.engine.figure import (
    G_BACK, G_EXTRA, G_HAT, G_LEG_F, G_LEG_N, G_PROP, G_TAIL, G_TORSO, Humanoid, Rig,
)
from anime_stage.engine.pose import REST, Pose, wave
from anime_stage.engine.raster import Canvas, Point, quad, spline
from anime_stage.roster import CharacterDef, Traits, ramp, register, soft


class Tengu(Humanoid):
    lower = "pants"
    leg_r = (4.8, 4.8, 3.2)
    sleeve_drop = 7.5
    sleeve_trim = "trim"
    eye_w = 5.5
    eye_h = 6.5
    eye_slant = 0.6
    default_expression = "smug"
    fringe_line = (
        (-21.0, 3.0), (-20.0, -8.0), (-14.5, 7.0), (-6.0, -2.0), (-4.0, 9.5), (2.0, 0.5), (5.5, 9.5), (14.0, -1.0),
        (15.0, 6.0), (20.0, -7.5), (21.0, 3.0),
    )

    def leg_materials(self, far: bool):
        return ("bottom", "bottom", "shoe")

    def back(self, cv: Canvas, rig: Rig) -> None:
        flap = rig.pose.ch("wing")  # 0 folded .. 1 spread high
        m = self.m("wing")
        cv.fade(m, rig.chest[1] - 2.0, rig.chest[1] - 22.0 + 30.0 * flap)
        for side in (1, -1):
            k = 1.0 if side < 0 else rig.far * 0.94
            root = (rig.chest[0] + side * 3.0 * k, rig.chest[1] - 3.0)
            # Arm of the wing: shoulder, wrist, then long primaries fanning off it.
            wa = 0.35 + 1.0 * flap
            wrist = (root[0] + side * math.cos(wa) * (15.0 + 5.0 * flap) * k + rig.sway * 0.3, root[1] + math.sin(wa) * 15.0)
            n = 7
            for i in range(n):
                f = i / (n - 1)
                base = (root[0] + (wrist[0] - root[0]) * f, root[1] + (wrist[1] - root[1]) * f)
                ang = -1.75 + 0.62 * f + flap * (0.55 + 0.75 * f)
                ln = (17.0 + 13.0 * f) * (0.92 + 0.12 * flap)
                tip = (base[0] + side * math.cos(ang) * ln * k + rig.sway * 0.8 * f, base[1] + math.sin(ang) * ln + rig.bounce * 0.4 * f)
                out = (base[0] + side * math.cos(ang + 0.30) * ln * 0.66 * k, base[1] + math.sin(ang + 0.30) * ln * 0.66)
                in_ = (base[0] + side * math.cos(ang - 0.26) * ln * 0.60 * k, base[1] + math.sin(ang - 0.26) * ln * 0.60)
                e = quad(base, out, tip, 6) + quad(tip, in_, base, 6)
                cv.shape(e, m, 2 if side < 0 else 1, grp=G_BACK, form=1.0, bevel=1.7, lo=-0.1, hi=9.0)
                cv.tone_curve(base, ((base[0] + tip[0]) * 0.5, (base[1] + tip[1]) * 0.5), tip, -1, mats=m, grps=G_BACK)
            cv.lock(root, ((root[0] + wrist[0]) * 0.5, (root[1] + wrist[1]) * 0.5 + 2.0), wrist, 3.2, 2.6, m,
                    3 if side < 0 else 2, n=6, belly=0.8, grp=G_TAIL, form=1.0, bevel=2.0, lo=-0.2, hi=9.0)

    def hair_back(self, cv: Canvas, rig: Rig) -> None:
        h = rig.head
        cv.fade(self.m("hair"), h.oy - 8.0, h.oy - 36.0)
        a = h.pt(-13.0 - rig.turn * 3.0, 2.0)
        self.tress(cv, rig, a, 39.0, 9.5, angle=-0.45, curl=-5.0, flip=-1, sway_k=1.4, root=0.4)
        self.bob(cv, rig, drop=15.5, width=21.5, tips=5)
        self.tufts(cv, rig, ((158, 5.0, 9.0), (182, 5.0, 9.0), (22, 4.0, 9.0)))

    def hair_front(self, cv: Canvas, rig: Rig) -> None:
        self.fringe(cv, rig, part=2.0, spikes=((36, 3.6, -7), (128, 4.4, 9), (150, 4.0, 8)))
        self.side_locks(cv, rig, length=25.0, width=4.8, curl=1.6)

    def face(self, cv: Canvas, rig: Rig, over_hair: bool = False) -> None:
        super().face(cv, rig, over_hair)
        if cv.scale < 0.6 or over_hair:
            return
        near, far = self.eye_centres(rig)
        h = rig.head
        for (x, y, w), outer in ((near, -1), (far, 1)):  # red eyeliner at the outer corners
            cv.stroke([h.pt(x + outer * (w * 0.9), y - 3.4), h.pt(x + outer * (w + 2.6), y + 1.0)], self.m("mark"), 2,
                      width=1.0, only=self.m("skin"))

    def outfit(self, cv: Canvas, rig: Rig) -> None:
        t = rig.torso
        f = rig.far
        self.collar_cross(cv, rig, "trim", depth=8.5)
        # Green sash panels over the white robe, with the yamabushi's pom-poms.
        for side, k in ((-1, 1.0), (1, f)):
            cv.poly([t.pt(side * 7.4 * k, 20.0), t.pt(side * 3.8 * k, 20.0), t.pt(side * 2.2 * k, 6.0),
                     t.pt(side * 5.6 * k, 6.0)], self.m("vest"), 2, only_grp=G_TORSO)
        self.band(cv, rig, 4.6, 7.4, "obi", 2)
        self.bow(cv, t.pt(-1.8, 5.8), 2.8, "obi", tails=7.0)
        for side, k in ((-1, 1.0), (1, f)):
            for v in (15.0, 10.6):
                c = t.pt(side * (3.4 if v > 12 else 2.9) * k, v)
                cv.ellipse(c[0], c[1], 1.9, 1.9, self.m("pom"), 2, grp=G_EXTRA, form=1.0, bevel=1.4, lo=-0.3, hi=0.5)

    def leg_detail(self, cv, rig, far, hipj, knee, ank) -> None:
        mid = (knee[0] + (ank[0] - knee[0]) * 0.45, knee[1] + (ank[1] - knee[1]) * 0.45)
        g = G_LEG_F if far else G_LEG_N
        cv.capsule(mid, ank, 2.9, 2.5, self.m("legwear"), 1 if far else 2, grp=g, form=1.0, bevel=1.8)
        cv.stroke([(mid[0] - 3.4, mid[1] + 0.6), (mid[0] + 3.4, mid[1] + 0.6)], self.m("obi"), 1 if far else 2, width=0.9,
                  only_grp=g)

    def shoe(self, cv, rig, far, ank, ang, mat, g, base) -> None:
        # One-toothed geta.
        fr = self.shoe_frame(rig, ank, ang)
        toe = 2.0 + 3.0 * rig.turn
        cv.capsule(fr.pt(0.6 + rig.turn, 0.0), fr.pt(0.6 + rig.turn, 1.6), 0.9, 1.1, self.m("shoe"), 1, grp=g)
        cv.capsule(fr.pt(-2.4, 1.9), fr.pt(toe + 1.2, 1.9), 0.9, 0.9, self.m("shoe"), base, grp=g)
        cv.capsule(fr.pt(-1.4, 3.3), fr.pt(toe, 2.9), 1.3, 1.0, self.m("legwear"), base, grp=g)

    def headwear(self, cv: Canvas, rig: Rig) -> None:
        h = rig.head
        x = rig.fx * 0.6
        cap = self.m("cap")
        # Tokin: a small lacquered cap, tied with a cord whose tassels hang by the ears.
        for side in (-1, 1):
            cv.stroke([h.pt(x + side * 4.0, 18.0), h.pt(x * 0.5 + side * 15.0, 14.0), h.pt(side * 21.0, 5.0)], self.m("cord"), 2,
                      width=1.1, only=self.m("hair"))
        cv.shape(spline([h.pt(x - 5.4, 16.5), h.pt(x - 5.0, 22.5), h.pt(x, 28.0), h.pt(x + 5.0, 22.5), h.pt(x + 5.4, 16.5),
                         h.pt(x, 15.2)], closed=True, n=4), cap, 2, grp=G_HAT, form=1.0, bevel=2.4, cast=1.4, hi=0.6)
        for dx in (-2.0, 0.0, 2.0):
            cv.tone_curve(h.pt(x + dx * 1.5, 16.0), h.pt(x + dx * 1.2, 21.0), h.pt(x, 27.0), -1, mats=cap)
        for side in (-1, 1):
            c = h.pt(side * 20.6 + rig.fx * 0.25, 2.0)
            cv.ellipse(c[0], c[1], 2.3, 2.3, self.m("pom"), 2, grp=G_EXTRA, form=1.0, bevel=1.6, cast=0.8)
            sw = rig.sway * 0.5
            cv.lock((c[0], c[1] - 1.5), (c[0] + sw * 0.4, c[1] - 5.0), (c[0] + sw, c[1] - 9.0), 0.8, 1.3, self.m("cord"), 2,
                    n=4, grp=G_EXTRA)

    def held(self, cv: Canvas, rig: Rig, name: str, hand: Point, ang: float, far: bool) -> None:
        if name != "fan":
            return
        a0 = rig.pose.ch("fan", 0.5)
        self.rod(cv, hand, a0, 4.0, 4.0, "shoe", r=1.0)
        base = (hand[0] + math.sin(a0) * 4.0, hand[1] + math.cos(a0) * 4.0)
        leaf = self.m("leaf")
        for i in (0, 6, 1, 5, 2, 4, 3):  # yatsude leaf: outer fingers first
            a = a0 + (i - 3) * 0.44
            ln = 15.0 - 1.7 * abs(i - 3)
            tip = (base[0] + math.sin(a) * ln, base[1] + math.cos(a) * ln)
            l_ = (base[0] + math.sin(a - 0.24) * ln * 0.62, base[1] + math.cos(a - 0.24) * ln * 0.62)
            r_ = (base[0] + math.sin(a + 0.24) * ln * 0.62, base[1] + math.cos(a + 0.24) * ln * 0.62)
            cv.shape(quad(base, l_, tip, 5) + quad(tip, r_, base, 5), leaf, 2, grp=G_PROP, form=1.0, bevel=1.4, lo=-0.2, hi=9.0)
            cv.tone_curve(base, ((base[0] + tip[0]) / 2, (base[1] + tip[1]) / 2), tip, 1, mats=leaf, grps=G_PROP)
        self.grip(cv, hand)


def _fan(pose: Pose, p: float) -> Pose:
    return pose.but(prop_n="fan", arm_n=(-0.50, 1.15), x={"fan": -0.4, "wing": 0.06 + 0.04 * wave(p)})


def _walk(pose: Pose, p: float) -> Pose:
    return pose.but(prop_n="fan", x={"fan": -0.6, "wing": 0.12 + 0.08 * wave(p * 2.0)})


@mo.motion(period=0.7, steps=10, expression="excited")
def signature(p: float) -> Pose:
    s = wave(p)
    return REST.but(
        turn=0.35, airborne=True, lift=2.0 + 1.5 * s, lean=0.05, head_tilt=-0.08,
        arm_n=(-2.10 + 0.9 * s, -0.25), prop_n="fan",
        arm_f=(1.70, 0.50), arm_f_front=True,
        leg_n=(-0.26, 0.45), leg_f=(0.40, 0.80),
        sway=2.0 * s, bounce=-1.5,
        x={"fan": -0.9 + 1.1 * s, "wing": 0.62 + 0.38 * s},
    )


@mo.motion(period=1.8, steps=12, expression="calm")
def quirk(p: float) -> Pose:
    s = wave(p)
    return REST.but(
        turn=0.55, head_tilt=-0.20, head_dx=-1.5, lean=-0.06,
        arm_n=(-1.30 + 0.18 * s, -0.95), arm_f=(-0.40, -1.20), arm_f_front=True,  # preening the near wing
        sway=0.5 * s, x={"wing": 0.42 + 0.06 * s},
    )


def _air(pose: Pose, p: float) -> Pose:
    return pose.but(x={"wing": 0.7 + 0.3 * wave(p)})


register(
    CharacterDef(
        id="tengu",
        name="Crow Tengu",
        tagline="Mischievous winged mountain tengu wielding a gale-summoning leaf fan",
        home_scene="bamboo",
        figure=Tengu,
        materials=[
            soft("hair", (74, 68, 104), (46, 40, 76), tip=(116, 96, 168), tip_shadow=(78, 60, 130)),
            ramp("iris", [(110, 30, 32), (184, 60, 36), (244, 140, 48), (255, 202, 96), (255, 244, 190)]),
            soft("top", (252, 250, 255), (206, 200, 232)),
            soft("sleeve", (252, 250, 255), (206, 200, 232)),
            soft("trim", (232, 82, 82), (176, 42, 76)),
            soft("vest", (78, 160, 126), (48, 112, 110)),
            soft("bottom", (64, 122, 112), (42, 84, 96)),
            soft("obi", (250, 172, 92), (218, 116, 84)),
            soft("pom", (255, 196, 108), (232, 132, 84)),
            soft("legwear", (252, 248, 252), (206, 196, 224)),
            soft("shoe", (168, 104, 84), (112, 62, 70)),
            soft("wing", (70, 62, 104), (46, 38, 76), tip=(108, 104, 178), tip_shadow=(72, 66, 140)),
            soft("cap", (228, 84, 84), (164, 42, 76)),
            soft("cord", (236, 84, 84), (176, 44, 78)),
            soft("mark", (236, 74, 78), (186, 46, 76)),
            soft("leaf", (124, 206, 118), (72, 156, 116)),
        ],
        motions={
            "idle": mo.extend(mo.idle, _fan),
            "walk": mo.extend(mo.walk, _walk),
            "dash": mo.extend(mo.dash, lambda pose, p: pose.but(x={"wing": 0.8})),
            "jump": mo.extend(mo.jump, _air),
            "special": mo.extend(mo.special, _air),
            "signature": signature,
            "quirk": quirk,
        },
        traits=Traits(energy=0.8, sociability=0.45, playfulness=0.85, focus=0.6, shyness=0.1),
        accent=(126, 214, 152),
        vfx="feathers",
        quirk="preens her crow wings and hops about",
        signature="Gale Feather Storm",
        chatter=("Caw! Outta my way!", "Nice hat you got...", "Feel the gale!", "Mountain boss here.", "Feather check!"),
    )
)
