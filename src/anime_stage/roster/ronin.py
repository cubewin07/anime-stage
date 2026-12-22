"""Storm Ronin — stoic swordsman: indigo topknot, billowing crimson scarf, lightning katana."""

from __future__ import annotations

import math

from anime_stage.engine import motion as mo
from anime_stage.engine.figure import G_BACK, G_PROP, Humanoid, Rig
from anime_stage.engine.pose import REST, Pose, keyed, wave
from anime_stage.engine.raster import Canvas, Point
from anime_stage.roster import M, CharacterDef, Traits, register


class Ronin(Humanoid):
    lower = "pants"
    sh_w = 10.0
    waist_w = 6.6
    chest_w = 8.4
    leg_r = (5.6, 5.2, 4.4)  # wide hakama legs
    arm_r = (3.3, 2.9, 2.4)
    sleeve_drop = 6.5
    eye_h = 4.7
    eye_slant = 0.55
    shoe_len = 4.8
    default_expression = "focused"
    bang_locks = (
        (-10.0, -15.5, -7.0, 5.0),
        (9.0, 14.5, -3.0, 5.0),
        (-5.5, -9.5, -1.5, 5.6),
        (4.5, 7.0, 2.6, 5.4),
        (-0.5, -3.0, -0.5, 5.6),
    )

    def back(self, cv: Canvas, rig: Rig) -> None:
        self.scarf_tails(cv, rig, "scarf", length=27.0, width=3.4, flap=rig.pose.ch("flap"))
        if not (rig.pose.prop_f or rig.pose.prop_n):
            self.sheathed(cv, rig, with_sword=True)
        else:
            self.sheathed(cv, rig, with_sword=False)

    def sheathed(self, cv: Canvas, rig: Rig, with_sword: bool) -> None:
        a = rig.torso.pt(-3.0, 7.0)
        d = (-math.cos(0.42), -math.sin(0.42))
        tip = (a[0] + d[0] * 19.0, a[1] + d[1] * 19.0)
        cv.capsule((a[0] - d[0] * 3.0, a[1] - d[1] * 3.0), tip, 1.3, 1.0, self.m("sheath"), 2, grp=G_BACK,
                   form=1.0, bevel=1.0)
        if with_sword:
            hilt = (a[0] - d[0] * 9.5, a[1] - d[1] * 9.5)
            cv.capsule((a[0] - d[0] * 3.4, a[1] - d[1] * 3.4), hilt, 1.0, 1.0, self.m("hilt"), 2, grp=G_BACK)
            g = (a[0] - d[0] * 3.4, a[1] - d[1] * 3.4)
            cv.ellipse(g[0], g[1], 1.9, 1.9, self.m("gold"), 2, grp=G_BACK)

    def hair_back(self, cv: Canvas, rig: Rig) -> None:
        self.back_hair_short(cv, rig, drop=4.0, extra=2.0)
        self.spikes(cv, rig, (150, 172, 196, 222), length=6.0, width=4.6)
        # High topknot tail whipping back.
        a = rig.head.pt(-7.0 - rig.turn * 2.0, 17.0)
        self.tail_lock(cv, rig, a, 17.0, 3.4, 0.6, angle=-1.9, curl=-2.0, sway_k=1.4, belly=1.2)

    def hair_front(self, cv: Canvas, rig: Rig) -> None:
        self.hair_cap(cv, rig)
        self.bangs(cv, rig)
        self.side_locks(cv, rig, length=11.0, width=2.8, curl=0.6)
        self.hair_shine(cv, rig)

    def outfit(self, cv: Canvas, rig: Rig) -> None:
        self.collar_cross(cv, rig, "trim", depth=10.0)
        self.band(cv, rig, 7.0, 10.4, "sash", 2)
        self.scarf_wrap(cv, rig, "scarf")

    def held(self, cv: Canvas, rig: Rig, name: str, hand: Point, ang: float, far: bool) -> None:
        if name != "katana":
            return
        direction = rig.pose.ch("blade", 1.2)
        tip, butt = self.rod(cv, hand, direction, 24.0, 0.0, "blade", r=0.95, shade=3)
        self.rod(cv, hand, direction, 1.5, 5.5, "hilt", r=1.0)
        dx, dy = math.sin(direction), math.cos(direction)
        g = (hand[0] + dx * 1.6, hand[1] + dy * 1.6)
        cv.capsule((g[0] - dy * 2.0, g[1] + dx * 2.0), (g[0] + dy * 2.0, g[1] - dx * 2.0), 0.8, 0.8,
                   self.m("gold"), 2, grp=G_PROP)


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
            M("hair", (62, 66, 138)),
            M("iris", (110, 196, 255)),
            M("top", (48, 56, 98)),
            M("sleeve", (48, 56, 98)),
            M("trim", (214, 220, 240), value_span=0.2),
            M("bottom", (72, 78, 112)),
            M("sash", (30, 32, 58)),
            M("legwear", (72, 78, 112)),
            M("shoe", (150, 110, 80)),
            M("scarf", (222, 46, 64)),
            M("sheath", (34, 30, 52)),
            M("hilt", (60, 44, 84)),
            M("gold", (240, 196, 90)),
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
