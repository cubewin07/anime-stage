"""Chibi Mecha — pocket super-robot: gold V-fin, LED visor, jet boosters, beam saber."""

from __future__ import annotations

import math

from anime_stage.engine import motion as mo
from anime_stage.engine.figure import G_BACK, G_HAT, G_HEAD, G_LOWER, G_PROP, G_TORSO, Humanoid, Rig
from anime_stage.engine.pose import REST, Pose, keyed, wave
from anime_stage.engine.raster import Canvas, Point
from anime_stage.roster import M, CharacterDef, Traits, register


class Mecha(Humanoid):
    lower = "none"
    sleeve = "long"
    sh_w = 11.0
    chest_w = 9.4
    waist_w = 5.4
    hip_w = 7.4
    arm_r = (3.9, 3.2, 3.3)
    leg_r = (4.6, 3.6, 4.6)
    hand_r = 3.0
    shoe_len = 5.6
    foot_h = 3.6
    default_expression = "neutral"

    def leg_materials(self, far: bool):
        return ("joint", "armor", "red")

    def arm_materials(self, far: bool):
        return ("armor", "blue")

    def back(self, cv: Canvas, rig: Rig) -> None:
        t = rig.torso
        thrust = rig.pose.ch("thrust")
        for side in (-1, 1):
            x = side * 9.5 * (1.0 if side < 0 else rig.far)
            top, bot = t.pt(x - 2.0, 22.0), t.pt(x - 3.2, 9.0)
            cv.capsule(top, bot, 3.4, 2.6, self.m("blue"), 1, grp=G_BACK, form=1.0, bevel=2.4)
            if thrust > 0.0:
                tip = (bot[0] - 1.0, bot[1] - 5.0 - 7.0 * thrust)
                cv.lock((bot[0], bot[1] - 1.0), ((bot[0] + tip[0]) * 0.5 + 1.0, (bot[1] + tip[1]) * 0.5), tip,
                        2.2, 0.3, self.m("flame"), 3, n=5, grp=G_BACK)

    def hair_back(self, cv: Canvas, rig: Rig) -> None:
        return

    def hair_front(self, cv: Canvas, rig: Rig) -> None:
        return

    def brows(self, cv: Canvas, rig: Rig) -> None:
        return

    def neck(self, cv: Canvas, rig: Rig) -> None:
        top = rig.head.pt(rig.fx * 0.15, -self.head_r + 3.0)
        cv.capsule(rig.neck, top, 2.8, 2.8, self.m("joint"), 1)

    def torso(self, cv: Canvas, rig: Rig) -> None:
        cv.poly(self.torso_poly(rig), self.m("blue"), 2, r=1.2, grp=G_TORSO, form=0.9, bevel=5.0, cast=1.2)

    def lower_garment(self, cv: Canvas, rig: Rig) -> None:
        cv.poly(self.torso_poly(rig, grow=0.6, top=6.0), self.m("armor"), 2, r=1.2, grp=G_LOWER, form=0.8,
                bevel=4.0)

    def outfit(self, cv: Canvas, rig: Rig) -> None:
        t = rig.torso
        f = rig.far
        # Chest plate, red core vents, gold belt, shoulder pauldrons.
        cv.poly([t.pt(-8.0, 22.5), t.pt(8.0 * f, 22.5), t.pt(5.0 * f, 13.0), t.pt(-5.0, 13.0)], self.m("armor"), 2,
                r=1.0, only_grp=G_TORSO)
        cv.poly([t.pt(-3.4, 19.5), t.pt(3.4 * f, 19.5), t.pt(2.2 * f, 15.0), t.pt(-2.2, 15.0)], self.m("red"), 2,
                r=0.5, only_grp=G_TORSO)
        cv.ellipse(*t.pt(0.2 * f, 17.4), 1.3, 1.3, self.m("visor"), 3)
        self.band(cv, rig, 7.0, 9.4, "gold", 2)
        for sh, k in ((rig.sh_n, 1.0), (rig.sh_f, f)):
            cv.ellipse(sh[0], sh[1] + 1.0, 5.2 * k + 0.6, 4.6, self.m("armor"), 2, grp=G_TORSO, form=1.0, bevel=3.0,
                       cast=1.2)

    def head(self, cv: Canvas, rig: Rig) -> None:
        h = rig.head
        R = self.head_r - 1.5
        c = h.pt(0, 1.0)
        cv.ellipse(c[0], c[1], R + 0.5, R - 1.0, self.m("armor"), 2, rot=h.rot, grp=G_HEAD, form=1.0, bevel=7.0,
                   cast=2.0, lo=-0.38, hi=0.72)
        j = h.pt(rig.turn * 1.6, -10.0)
        cv.ellipse(j[0], j[1], 11.5, 7.0, self.m("joint"), 2, rot=h.rot, grp=G_HEAD, form=1.0, bevel=3.0)
        cv.stroke([h.pt(rig.fx - 3.0, -13.0), h.pt(rig.fx + 3.0, -13.0)], self.m("joint"), 0, width=0.0)

    def face(self, cv: Canvas, rig: Rig) -> None:
        h = rig.head
        fx = rig.fx
        ex = rig.expr.eyes
        cv.poly([h.pt(fx - 13.5, 1.5), h.pt(fx + 12.5, 1.5), h.pt(fx + 11.0, -7.0), h.pt(fx - 12.0, -7.0)],
                self.m("gear"), 1, r=1.2, only_grp=G_HEAD)
        vis = self.m("visor")
        blink = rig.blink in ("closed", "half")
        for x, w in ((fx - 6.2, 3.6), (fx + 6.0, 3.6 * (1.0 - 0.3 * rig.turn))):
            if ex in ("closed", "asleep") or blink:
                cv.stroke([h.pt(x - w, -2.8), h.pt(x + w, -2.8)], vis, 2, width=1.0)
            elif ex == "happy":
                cv.curve(h.pt(x - w, -4.4), h.pt(x, 0.6), h.pt(x + w, -4.4), vis, 3, width=1.3)
            elif ex == "angry":
                s = 1 if x < fx else -1
                cv.poly([h.pt(x - w, -0.4 - s * 1.2), h.pt(x + w, -0.4 + s * 1.2), h.pt(x + w, -4.8),
                         h.pt(x - w, -4.8)], vis, 3, r=0.3)
            else:
                tall = 2.9 if ex in ("wide", "star") else 2.2
                cv.ellipse(*h.pt(x, -2.8), w, tall, vis, 3, rot=h.rot)
                cv.ellipse(*h.pt(x + 0.8 * cv.light_dir, -2.0), w * 0.35, 0.8, vis, 4, rot=h.rot)

    def headwear(self, cv: Canvas, rig: Rig) -> None:
        h = rig.head
        R = self.head_r
        gold = self.m("gold")
        c = h.pt(rig.fx * 0.6, R - 8.5)
        for side in (-1, 1):
            k = 1.0 if side < 0 else rig.far
            tip = h.pt(rig.fx * 0.6 + side * 15.5 * k, R + 7.5)
            cv.lock(c, h.pt(rig.fx * 0.6 + side * 6.0 * k, R - 6.0), tip, 2.4, 0.4, gold, 2, n=5, grp=G_HAT,
                    form=1.0, bevel=1.4, cast=1.0)
        cv.poly([h.pt(rig.fx * 0.6 - 2.4, R - 5.0), h.pt(rig.fx * 0.6 + 2.4, R - 5.0), h.pt(rig.fx * 0.6, R - 11.5)],
                self.m("red"), 2, r=0.6, grp=G_HAT)
        # Side intakes.
        for side in (-1, 1):
            k = 1.0 if side < 0 else rig.far
            e = h.pt(side * (R - 1.5) * k - rig.turn, -1.0)
            cv.ellipse(e[0], e[1], 2.6 * k + 0.4, 4.4, self.m("blue"), 2, rot=h.rot, grp=G_HAT, form=1.0, bevel=1.6)

    def held(self, cv: Canvas, rig: Rig, name: str, hand: Point, ang: float, far: bool) -> None:
        if name != "saber":
            return
        direction = rig.pose.ch("blade", 0.3)
        self.rod(cv, hand, direction, 2.5, 3.0, "gear", r=1.3)
        dx, dy = math.sin(direction), math.cos(direction)
        a = (hand[0] + dx * 3.0, hand[1] + dy * 3.0)
        b = (hand[0] + dx * 27.0, hand[1] + dy * 27.0)
        cv.capsule(a, b, 1.7, 1.1, self.m("beam"), 2, grp=G_PROP)
        cv.capsule(a, b, 0.7, 0.4, self.m("beam"), 4)


def _stiff(pose: Pose, p: float) -> Pose:
    return pose.but(head_tilt=pose.head_tilt * 0.3, sway=0.0)


_GUARD = REST.but(
    turn=0.6, airborne=True, lift=2.0, lean=0.12,
    arm_n=(-0.70, 0.50), arm_f=(2.50, 0.20), arm_f_front=True, prop_f="saber",
    leg_n=(-0.40, 0.55), leg_f=(0.50, 0.80),
    x={"blade": -0.45, "thrust": 1.0},
)
_CUT = REST.but(
    turn=0.8, airborne=True, lift=3.5, lean=0.26, dx=3.0,
    arm_n=(-1.00, 0.30), arm_f=(1.10, 0.15), arm_f_front=True, prop_f="saber",
    leg_n=(-0.75, 0.35), leg_f=(0.70, 1.00),
    x={"blade": 1.55, "thrust": 0.6},
)


@mo.motion(period=1.1, steps=12, expression="angry")
def signature(p: float) -> Pose:
    return keyed(p, [(0.0, _GUARD), (0.3, _GUARD.but(lift=3.0)), (0.45, _CUT), (0.8, _CUT.but(lift=2.4))], loop=True)


@mo.motion(period=2.4, steps=12, expression="wide")
def quirk(p: float) -> Pose:
    s = wave(p)
    return REST.but(
        turn=0.2 + 0.25 * s, head_tilt=0.0, head_dx=1.5 * s,
        arm_n=(-0.30, 1.50), arm_f=(0.30, -1.50), arm_f_front=True,
        look=s,
    )


@mo.motion(period=0.5, steps=8, expression="star")
def special(p: float) -> Pose:
    return mo.special.fn(p).but(x={"thrust": 0.7 + 0.3 * wave(p)}, prop_f="saber", sway=0.0)


def _dash(pose: Pose, p: float) -> Pose:
    return pose.but(x={"thrust": 0.8 + 0.2 * wave(p)}, sway=0.0)


register(
    CharacterDef(
        id="mecha",
        name="Chibi Mecha",
        tagline="Pocket super-robot with a jet pack, LED visor and beam saber",
        home_scene="cyber",
        figure=Mecha,
        materials=[
            M("skin", (236, 240, 250), value_span=0.24),  # manipulators share the armour white
            M("armor", (240, 243, 252), value_span=0.26),
            M("blue", (56, 108, 220)),
            M("red", (226, 56, 70)),
            M("gold", (250, 204, 80)),
            M("joint", (110, 118, 150)),
            M("gear", (34, 38, 64)),
            M("top", (56, 108, 220)),
            M("sleeve", (240, 243, 252), value_span=0.26),
            M("visor", (90, 255, 200), emissive=True),
            M("beam", (255, 110, 190), emissive=True),
            M("flame", (120, 220, 255), emissive=True),
        ],
        motions={
            "idle": mo.extend(mo.idle, _stiff),
            "walk": mo.extend(mo.walk, _stiff),
            "dash": mo.extend(mo.dash, _dash),
            "signature": signature,
            "quirk": quirk,
            "special": special,
        },
        traits=Traits(energy=0.75, sociability=0.55, playfulness=0.5, focus=0.7, shyness=0.15),
        accent=(90, 210, 255),
        vfx="thrusters",
        quirk="runs a diagnostics scan",
        signature="Jet Boost Saber",
        chatter=("BEEP BOOP.", "Systems: OK!", "Target locked.", "Boost ready!", "01101000 01101001"),
    )
)
