"""Crow Tengu — mischievous mountain tengu: crow wings, tokin cap, gale-summoning leaf fan."""

from __future__ import annotations

import math

from anime_stage.engine import motion as mo
from anime_stage.engine.figure import G_BACK, G_HAT, G_PROP, G_TORSO, Humanoid, Rig
from anime_stage.engine.pose import REST, Pose, wave
from anime_stage.engine.raster import Canvas, Point
from anime_stage.roster import M, CharacterDef, Traits, register


class Tengu(Humanoid):
    lower = "pants"
    leg_r = (5.4, 4.8, 3.0)
    sleeve_drop = 6.0
    eye_slant = 0.5
    default_expression = "smug"

    def leg_materials(self, far: bool):
        return ("bottom", "bottom", "shoe")

    def back(self, cv: Canvas, rig: Rig) -> None:
        flap = rig.pose.ch("wing")  # 0 folded .. 1 spread high
        m = self.m("wing")
        for side in (-1, 1):
            k = 1.0 if side < 0 else rig.far * 0.9
            root = (rig.chest[0] + side * 4.0 * k - 1.0, rig.chest[1] - 3.0)
            n = 5
            for i in range(n):
                f = i / (n - 1)
                # Feathers fan from pointing down (folded) to out and up (spread).
                ang = (-2.55 + 1.05 * f) + flap * (1.30 - 0.25 * f)
                ln = (15.0 + 7.5 * f) * (0.8 + 0.2 * flap)
                tip = (root[0] + side * math.cos(ang) * ln * k + rig.sway * 0.4 * f,
                       root[1] + math.sin(ang) * ln + rig.bounce * 0.3 * f)
                mid = (root[0] + side * math.cos(ang + 0.35) * ln * 0.55 * k,
                       root[1] + math.sin(ang + 0.35) * ln * 0.55)
                cv.lock(root, mid, tip, 3.6, 0.6, m, 1 if (i % 2 or side > 0) else 2, n=6, belly=1.5, grp=G_BACK,
                        form=1.0, bevel=self.strand(cv), lo=-0.2, hi=9.0)

    def hair_back(self, cv: Canvas, rig: Rig) -> None:
        self.back_hair_short(cv, rig, drop=8.0, extra=2.6)
        a = rig.head.pt(-12.0 - rig.turn * 2.0, 6.0)
        self.tail_lock(cv, rig, a, 19.0, 3.8, 0.7, angle=-0.5, curl=-2.6, sway_k=1.3)

    def hair_front(self, cv: Canvas, rig: Rig) -> None:
        self.hair_cap(cv, rig)
        self.bangs(cv, rig)
        self.side_locks(cv, rig, length=15.0, width=3.2, curl=1.4)
        self.hair_shine(cv, rig)

    def face(self, cv: Canvas, rig: Rig) -> None:
        super().face(cv, rig)
        if cv.scale < 0.5:
            return
        near, far = self.eye_centres(rig)
        h = rig.head
        for (x, y, w), outer in ((near, -1), (far, 1)):  # red eye-corner markings
            cv.stroke([h.pt(x + outer * (w + 0.4), y - 1.4), h.pt(x + outer * (w + 2.0), y + 0.6)],
                      self.m("mark"), 2, width=0.9, only=self.m("skin"))

    def outfit(self, cv: Canvas, rig: Rig) -> None:
        t = rig.torso
        f = rig.far
        self.collar_cross(cv, rig, "trim", depth=9.0)
        # Green vest panels over the white robe, with the yamabushi's pom-poms.
        for side, k in ((-1, 1.0), (1, f)):
            cv.poly([t.pt(side * 9.6 * k, 25.0), t.pt(side * 4.2 * k, 25.0), t.pt(side * 2.6 * k, 10.0),
                     t.pt(side * 8.0 * k, 10.0)], self.m("vest"), 2, only_grp=G_TORSO)
        self.band(cv, rig, 7.0, 10.0, "obi", 2)
        for side, k in ((-1, 1.0), (1, f)):
            c = t.pt(side * 4.6 * k, 18.5)
            cv.ellipse(c[0], c[1], 2.5, 2.5, self.m("pom"), 2, form=1.0, bevel=1.6, lo=-0.3, hi=0.6)

    def leg_detail(self, cv, rig, far, hipj, knee, ank) -> None:
        mid = (knee[0] + (ank[0] - knee[0]) * 0.35, knee[1] + (ank[1] - knee[1]) * 0.35)
        cv.capsule(mid, ank, 3.1, 2.6, self.m("legwear"), 1 if far else 2, only=self.m("bottom"))

    def shoe(self, cv, rig, far, ank, ang, mat, g, base) -> None:
        super().shoe(cv, rig, far, ank, ang, mat, g, base)

    def headwear(self, cv: Canvas, rig: Rig) -> None:
        h = rig.head
        R = self.head_r
        x = rig.fx * 0.8 + 1.0
        cv.poly([h.pt(x - 3.4, R - 5.0), h.pt(x + 3.4, R - 5.0), h.pt(x + 3.0, R - 0.2), h.pt(x, R + 1.4),
                 h.pt(x - 3.0, R - 0.2)], self.m("cap"), 2, r=0.7, grp=G_HAT, form=1.0, bevel=1.6, cast=1.0)
        cv.stroke([h.pt(x - 3.4, R - 4.6), h.pt(x - 13.0, R - 12.0)], self.m("trim"), 2, width=0.0,
                  only=self.m("hair"))

    def held(self, cv: Canvas, rig: Rig, name: str, hand: Point, ang: float, far: bool) -> None:
        if name != "fan":
            return
        a0 = rig.pose.ch("fan", 0.5)
        self.rod(cv, hand, a0, 3.0, 3.0, "wood", r=0.8)
        base = (hand[0] + math.sin(a0) * 3.0, hand[1] + math.cos(a0) * 3.0)
        leaf = self.m("leaf")
        for i in range(5):
            a = a0 - 0.9 + 0.45 * i
            ln = 8.0 + 2.6 * (1.0 - abs(i - 2) / 2.0)
            tip = (base[0] + math.sin(a) * ln, base[1] + math.cos(a) * ln)
            mid = (base[0] + math.sin(a) * ln * 0.5, base[1] + math.cos(a) * ln * 0.5)
            cv.lock(base, mid, tip, 0.8, 0.4, leaf, 2 if i % 2 else 3, n=5, belly=1.7, grp=G_PROP)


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
            M("hair", (58, 56, 88)),
            M("iris", (255, 190, 60)),
            M("top", (246, 246, 252), value_span=0.2),
            M("sleeve", (246, 246, 252), value_span=0.2),
            M("vest", (60, 150, 110)),
            M("trim", (60, 150, 110)),
            M("obi", (232, 150, 60)),
            M("pom", (250, 150, 60)),
            M("bottom", (44, 96, 84)),
            M("legwear", (246, 246, 252), value_span=0.2),
            M("shoe", (150, 100, 66)),
            M("cap", (222, 56, 62)),
            M("mark", (226, 60, 66)),
            M("wing", (56, 54, 86)),
            M("wood", (150, 100, 66)),
            M("leaf", (110, 204, 120)),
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
