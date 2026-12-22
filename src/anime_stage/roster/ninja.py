"""Shadow Ninja — silent scarf shinobi: silver hair, half mask, twin kunai."""

from __future__ import annotations

import math

from anime_stage.engine import motion as mo
from anime_stage.engine.figure import G_HAT, G_HEAD, G_PROP, Humanoid, Rig
from anime_stage.engine.pose import REST, Pose, keyed, wave
from anime_stage.engine.raster import Canvas, Point
from anime_stage.roster import M, CharacterDef, Traits, register


class Ninja(Humanoid):
    lower = "pants"
    sh_w = 9.6
    eye_h = 4.8
    eye_slant = 0.6
    default_expression = "focused"
    bang_locks = (
        (-10.0, -16.0, -4.0, 5.2),
        (9.5, 15.5, -5.5, 5.0),
        (-5.5, -10.0, 2.6, 5.6),
        (5.0, 9.0, 0.6, 5.4),
        (-1.0, -3.6, 4.0, 5.8),
    )

    def leg_materials(self, far: bool):
        return ("bottom", "legwear", "shoe")

    def back(self, cv: Canvas, rig: Rig) -> None:
        self.scarf_tails(cv, rig, "scarf", length=31.0, width=3.2, flap=rig.pose.ch("flap"))

    def hair_back(self, cv: Canvas, rig: Rig) -> None:
        self.back_hair_short(cv, rig, drop=3.0, extra=2.0)
        self.spikes(cv, rig, (70, 104, 136, 166, 196, 226), length=7.5, width=4.8)

    def hair_front(self, cv: Canvas, rig: Rig) -> None:
        self.hair_cap(cv, rig)
        self.bangs(cv, rig)
        self.side_locks(cv, rig, length=10.0, width=2.8, curl=1.4)
        self.hair_shine(cv, rig)

    def nose(self, cv: Canvas, rig: Rig) -> None:
        return

    def mouth(self, cv: Canvas, rig: Rig, kind: str) -> None:
        # Half mask over the nose and mouth; a crease hints at the expression underneath.
        h = rig.head
        fx = rig.fx
        mask = self.m("mask")
        cv.poly([h.pt(fx - 22.0, -9.2), h.pt(fx + 22.0, -9.2), h.pt(fx + 22.0, -24.0), h.pt(fx - 22.0, -24.0)],
                mask, 2, only=self.m("skin"), only_grp=G_HEAD)
        cv.curve(h.pt(fx - 9.0, -9.4), h.pt(fx + 1.0, -8.0), h.pt(fx + 11.0, -9.6), mask, 3, width=0.0,
                 only=mask)
        if kind in ("open", "sing", "grin", "o") and cv.scale >= 0.5:
            cv.curve(h.pt(fx - 1.6, -14.0), h.pt(fx + 0.6, -15.4), h.pt(fx + 2.8, -14.0), mask, 0, width=0.0,
                     only=mask)

    def outfit(self, cv: Canvas, rig: Rig) -> None:
        self.collar_cross(cv, rig, "trim", depth=8.0, width=1.0)
        self.band(cv, rig, 7.0, 10.0, "scarf", 1)
        self.scarf_wrap(cv, rig, "scarf", r=3.4)

    def arm_detail(self, cv, rig, far, sh, el, hand, base) -> None:
        a = (hand[0] + (el[0] - hand[0]) * 0.75, hand[1] + (el[1] - hand[1]) * 0.75)
        cv.capsule(a, hand, self.arm_r[1] + 0.3, self.arm_r[2] + 0.4, self.m("guard"), base,
                   only=self.m("sleeve"))

    def headwear(self, cv: Canvas, rig: Rig) -> None:
        h = rig.head
        R = self.head_r
        pts = [h.pt(math.cos(a) * (R + 1.2) - rig.turn, 0.4 + math.sin(a) * (R - 2.0))
               for a in [math.radians(d) for d in range(24, 157, 22)]]
        band = self.m("guard")
        cv.stroke(pts, band, 2, width=3.0, grp=G_HAT)
        p = h.pt(rig.fx * 0.9, R - 4.0)
        cv.poly([(p[0] - 3.6, p[1] + 1.5), (p[0] + 3.6, p[1] + 1.5), (p[0] + 3.6, p[1] - 1.5),
                 (p[0] - 3.6, p[1] - 1.5)], self.m("steel"), 3, r=0.4, only=band)

    def held(self, cv: Canvas, rig: Rig, name: str, hand: Point, ang: float, far: bool) -> None:
        if name != "kunai":
            return
        direction = rig.pose.ch("kunai_f" if far else "kunai_n", 2.6)
        dx, dy = math.sin(direction), math.cos(direction)
        self.rod(cv, hand, direction, 2.0, 2.4, "guard", r=0.8)
        a = (hand[0] + dx * 2.0, hand[1] + dy * 2.0)
        tip = (hand[0] + dx * 9.5, hand[1] + dy * 9.5)
        cv.lock(a, ((a[0] + tip[0]) * 0.5, (a[1] + tip[1]) * 0.5), tip, 0.5, 0.3, self.m("steel"), 3, n=4,
                belly=1.1, grp=G_PROP)
        ring = (hand[0] - dx * 3.4, hand[1] - dy * 3.4)
        cv.dot(ring[0], ring[1], self.m("steel"), 2, r=1.0)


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
            M("hair", (220, 226, 242), value_span=0.26),
            M("iris", (70, 224, 208)),
            M("top", (50, 52, 82)),
            M("sleeve", (50, 52, 82)),
            M("trim", (86, 90, 130)),
            M("bottom", (44, 46, 74)),
            M("legwear", (100, 104, 140)),
            M("shoe", (34, 34, 56)),
            M("mask", (54, 56, 90)),
            M("guard", (36, 38, 62)),
            M("scarf", (48, 206, 192)),
            M("steel", (210, 220, 236), value_span=0.3),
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
