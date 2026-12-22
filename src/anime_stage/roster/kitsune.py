"""Sakura Kitsune — shrine fox maiden: long sakura hair, fox ears, brush tail, red hakama."""

from __future__ import annotations

import math

from anime_stage.engine import motion as mo
from anime_stage.engine.figure import G_PROP, Humanoid, Rig
from anime_stage.engine.pose import REST, Pose, keyed, wave
from anime_stage.engine.raster import Canvas, Point
from anime_stage.roster import M, CharacterDef, Traits, register


class Kitsune(Humanoid):
    lower = "skirt"
    skirt_len = 25.0
    skirt_flare = 10.0
    sleeve_drop = 9.5
    sleeve_trim = "trim"
    eye_slant = 0.25
    default_expression = "happy"

    def leg_materials(self, far: bool):
        return ("legwear", "legwear", "shoe")

    def back(self, cv: Canvas, rig: Rig) -> None:
        self.fluffy_tail(cv, rig, "fur", "cream", wag=rig.pose.ch("wag") * 4.0)

    def hair_back(self, cv: Canvas, rig: Rig) -> None:
        self.back_hair_long(cv, rig, length=36.0, width=22.0, n=7)

    def lower_garment(self, cv: Canvas, rig: Rig) -> None:
        self.skirt(cv, rig, self.skirt_len, self.skirt_flare, pleats=5, waist_v=11.0)

    def outfit(self, cv: Canvas, rig: Rig) -> None:
        self.collar_cross(cv, rig, "trim")
        self.band(cv, rig, 9.6, 12.6, "trim", 3)  # hakama waistband
        knot = rig.torso.pt(-1.5, 10.6)
        self.bow(cv, knot, 2.6, "trim", shade=2)

    def headwear(self, cv: Canvas, rig: Rig) -> None:
        self.animal_ears(cv, rig, "fur", "cream", twitch=rig.pose.ch("ear"))

    def held(self, cv: Canvas, rig: Rig, name: str, hand: Point, ang: float, far: bool) -> None:
        if name == "fan":
            a0 = rig.pose.ch("fan", 0.0)
            pts = [hand]
            for i in range(8):
                a = a0 - 1.05 + 2.1 * i / 7.0
                pts.append((hand[0] + math.sin(a) * 9.5, hand[1] + math.cos(a) * 9.5))
            m = self.m("top")
            cv.poly(pts, m, 3, r=0.4, grp=G_PROP, cast=1.0)
            for i in (1, 3, 5):
                a = a0 - 1.05 + 2.1 * (i + 0.5) / 7.0
                tip = (hand[0] + math.sin(a) * 9.0, hand[1] + math.cos(a) * 9.0)
                cv.stroke([hand, tip], self.m("trim"), 2, width=1.0, only=m)
            cv.dot(hand[0], hand[1], self.m("trim"), 1, r=1.0)
        elif name == "foxfire":
            c = (hand[0], hand[1] + 5.5)
            cv.lock((c[0], c[1] + 5.0), (c[0] + 2.2, c[1] + 1.0), (c[0], c[1] - 2.6), 0.4, 2.2,
                    self.m("flame"), 2, n=5, belly=1.2, grp=G_PROP)
            cv.ellipse(c[0], c[1] - 0.8, 1.2, 1.5, self.m("flame"), 4)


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
            M("hair", (255, 170, 204)),
            M("iris", (255, 170, 44)),
            M("fur", (255, 142, 62)),
            M("cream", (255, 240, 220), value_span=0.2),
            M("top", (250, 247, 255), value_span=0.16),
            M("sleeve", (250, 247, 255), value_span=0.16),
            M("trim", (222, 48, 78)),
            M("bottom", (206, 38, 70)),
            M("legwear", (250, 247, 255), value_span=0.16),
            M("shoe", (196, 60, 76)),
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
