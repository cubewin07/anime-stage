"""Sakura Kitsune — shrine fox maiden: long sakura hair, fox ears, brush tail, red hakama."""

from __future__ import annotations

import math

from anime_stage.engine import motion as mo
from anime_stage.engine.figure import G_PROP, Humanoid, Rig
from anime_stage.engine.pose import REST, Pose, keyed, wave
from anime_stage.engine.raster import Canvas, Point, quad
from anime_stage.roster import M, CharacterDef, Traits, ramp, register, soft


class Kitsune(Humanoid):
    lower = "skirt"
    skirt_len = 17.0
    skirt_flare = 10.5
    sleeve_drop = 10.0
    sleeve_trim = "trim"
    eye_slant = 0.25
    default_expression = "happy"
    fringe_line = (
        (-21.0, 4.0), (-18.5, -6.0), (-14.0, 7.0), (-11.0, 1.5), (-5.0, 10.0), (-2.5, -1.0),
        (2.5, 10.5), (9.0, 1.5), (13.5, 7.0), (18.5, -6.0), (21.0, 4.0),
    )

    def leg_materials(self, far: bool):
        return ("legwear", "legwear", "shoe")

    def back(self, cv: Canvas, rig: Rig) -> None:
        self.fluffy_tail(cv, rig, "fur", length=37.0, fat=9.6, wag=rig.pose.ch("wag") * 3.0)

    def hair_back(self, cv: Canvas, rig: Rig) -> None:
        y = rig.head.oy
        cv.fade(self.m("hair"), y - 12.0, y - 46.0)
        self.mane(cv, rig, length=45.0, top=20.5, mid=24.5, bottom=17.5, tips=7, depth=9.0)

    def hair_front(self, cv: Canvas, rig: Rig) -> None:
        self.fringe(cv, rig)
        self.side_locks(cv, rig, length=29.0, width=5.4)
        self.ahoge(cv, rig, x=0.0, size=7.0, lean=1.0)

    def lower_garment(self, cv: Canvas, rig: Rig) -> None:
        self.skirt(cv, rig, self.skirt_len, self.skirt_flare, pleats=6, waist_v=9.4)

    def outfit(self, cv: Canvas, rig: Rig) -> None:
        self.collar_cross(cv, rig, "trim")
        self.band(cv, rig, 7.8, 10.6, "trim", 2)  # hakama waistband
        self.bow(cv, rig.torso.pt(0.6, 9.0), 3.4, "trim", tails=8.0)

    def headwear(self, cv: Canvas, rig: Rig) -> None:
        self.animal_ears(cv, rig, "ear", "cream", twitch=rig.pose.ch("ear"), fluff="cream")
        # Shrine bell on a red cord, tied into the side lock.
        c = rig.head.pt(-19.6 + rig.fx * 0.35, -3.0)
        self.bow(cv, c, 3.6, "trim", rot=0.12, tails=7.0)
        b = (c[0] + rig.sway * 0.2, c[1] - 2.2)
        cv.ellipse(b[0], b[1], 1.5, 1.5, self.m("bell"), 2, grp=G_PROP, form=1.0, bevel=1.0, hi=0.4)

    def held(self, cv: Canvas, rig: Rig, name: str, hand: Point, ang: float, far: bool) -> None:
        if name == "fan":
            a0 = rig.pose.ch("fan", 0.0)
            R = 12.5
            m = self.m("paper")
            n = 7
            rim: list = []
            for i in range(n):
                a, b = (a0 - 1.10 + 2.2 * k / n for k in (i, i + 1))
                mid = 0.5 * (a + b)
                rim += quad((hand[0] + math.sin(a) * R, hand[1] + math.cos(a) * R),
                            (hand[0] + math.sin(mid) * R * 1.07, hand[1] + math.cos(mid) * R * 1.07),
                            (hand[0] + math.sin(b) * R, hand[1] + math.cos(b) * R), 3)
            rim.append((hand[0] + math.sin(a0 + 1.10) * R, hand[1] + math.cos(a0 + 1.10) * R))
            cv.shape([hand] + rim, m, 2, grp=G_PROP, cast=1.0)
            sun = (hand[0] + math.sin(a0) * R * 0.66, hand[1] + math.cos(a0) * R * 0.66)
            cv.ellipse(sun[0], sun[1], 2.9, 2.9, self.m("trim"), 2, only=m)
            for i in range(1, n):
                a = a0 - 1.10 + 2.2 * i / n
                p = (hand[0] + math.sin(a) * R, hand[1] + math.cos(a) * R)
                cv.tone_curve(hand, ((hand[0] + p[0]) / 2, (hand[1] + p[1]) / 2), p, -1, grps=G_PROP)
            cv.stroke(rim, self.m("trim"), 2, width=0.9, grp=G_PROP)
            self.grip(cv, hand)
        elif name == "foxfire":
            c = (hand[0], hand[1] + 6.5)
            f = self.m("flame")
            cv.lock((c[0] - rig.sway * 0.4, c[1] + 8.0), (c[0] + 2.8, c[1] + 2.2), (c[0], c[1] - 2.8), 0.3, 2.8, f, 1, n=6,
                    belly=1.4, grp=G_PROP)
            cv.lock((c[0], c[1] + 4.0), (c[0] + 1.4, c[1] + 1.0), (c[0], c[1] - 2.2), 0.3, 1.8, f, 3, n=6, belly=0.8)
            cv.ellipse(c[0], c[1] - 1.4, 1.1, 1.3, f, 4)


def _idle(pose: Pose, p: float) -> Pose:
    return pose.but(x={"ear": mo.pulse(p, 0.62, 0.07), "wag": wave(p, 0.1)})


def _walk(pose: Pose, p: float) -> Pose:
    return pose.but(x={"wag": wave(p * 2.0)})


_FAN_UP = REST.but(
    turn=0.2, lean=-0.06, head_tilt=-0.10, dx=-1.5,
    arm_f=(2.55, 0.35), arm_f_front=True, prop_f="fan",
    arm_n=(-1.15, -0.55), prop_n="foxfire",
    leg_n=(-0.20, 0.05), leg_f=(0.30, 0.20),
    sway=1.8, x={"fan": -0.3, "wag": 1.0, "ear": 0.0},
)
_FAN_SWEEP = REST.but(
    turn=0.45, lean=0.08, head_tilt=0.10, dx=1.5,
    arm_f=(1.35, 0.25), arm_f_front=True, prop_f="fan",
    arm_n=(-2.20, -0.40), prop_n="foxfire",
    leg_n=(-0.34, 0.45), leg_f=(0.16, 0.0),
    sway=-1.8, x={"fan": 0.9, "wag": -1.0, "ear": 0.6},
)


@mo.motion(period=1.6, steps=16, expression="wink")
def signature(p: float) -> Pose:
    return keyed(p, [(0.0, _FAN_UP), (0.5, _FAN_SWEEP)], loop=True)


@mo.motion(period=1.4, steps=12, expression="joy")
def quirk(p: float) -> Pose:
    s = wave(p)
    return REST.but(
        turn=0.5, lean=-0.10, head_tilt=-0.16 + 0.04 * s, head_dx=-1.0,
        arm_n=(-1.00 + 0.16 * s, -0.75), arm_f=(-0.55 - 0.16 * s, -1.35), arm_f_front=True,
        sway=0.5 * s, x={"wag": 0.8 + 0.4 * s, "ear": mo.pulse(p, 0.5, 0.12)},
    )


def _dance(pose: Pose, p: float) -> Pose:
    return pose.but(prop_f="fan", x={"fan": 0.6 * wave(p), "wag": wave(p)})


register(
    CharacterDef(
        id="kitsune",
        name="Sakura Kitsune",
        tagline="Mischievous shrine fox maiden with a fluffy tail, paper fan & foxfire",
        home_scene="sakura",
        figure=Kitsune,
        materials=[
            soft("hair", (255, 190, 208), (232, 138, 178), tip=(206, 176, 250), tip_shadow=(160, 128, 220)),
            ramp("iris", [(122, 34, 44), (196, 70, 40), (248, 142, 44), (255, 200, 84), (255, 240, 170)]),
            soft("fur", (255, 178, 104), (236, 126, 84), tip=(255, 246, 232), tip_shadow=(240, 208, 206)),
            soft("ear", (255, 178, 104), (236, 126, 84)),
            soft("cream", (255, 240, 226), (244, 202, 196)),
            soft("top", (255, 252, 252), (222, 208, 234)),
            soft("sleeve", (255, 252, 252), (222, 208, 234)),
            soft("paper", (255, 250, 240), (234, 212, 216)),
            soft("trim", (232, 70, 88), (178, 38, 78)),
            soft("bottom", (228, 62, 84), (172, 34, 76)),
            soft("legwear", (255, 250, 250), (218, 204, 230)),
            soft("shoe", (206, 58, 74), (142, 32, 66)),
            soft("bell", (255, 214, 110), (226, 156, 72)),
            M("flame", (120, 236, 255), emissive=True),
        ],
        motions={
            "idle": mo.extend(mo.idle, _idle),
            "walk": mo.extend(mo.walk, _walk),
            "dance": mo.extend(mo.dance, _dance),
            "signature": signature,
            "quirk": quirk,
        },
        traits=Traits(energy=0.65, sociability=0.7, playfulness=0.9, focus=0.35, shyness=0.1),
        accent=(255, 165, 210),
        vfx="foxfire",
        quirk="grooms her tail, ears twitching",
        signature="Foxfire Fan Dance",
        chatter=("Kon kon~!", "Tail floof check!", "Fox magic time!", "Hehe, gotcha~", "Shrine snacks?"),
    )
)
