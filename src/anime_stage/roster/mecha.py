"""Chibi Mecha — pocket super-robot: gold V-fin, LED visor, jet boosters, beam saber."""

from __future__ import annotations

import math

from anime_stage.engine import motion as mo
from anime_stage.engine.figure import (
    G_ARM_F, G_ARM_N, G_BACK, G_EXTRA, G_HAND, G_HAT, G_HEAD, G_LOWER, G_NECK, G_PROP, G_TAIL, G_TORSO, Humanoid, Rig,
)
from anime_stage.engine.pose import REST, Pose, keyed, wave
from anime_stage.engine.raster import Canvas, Point, quad, spline
from anime_stage.roster import M, CharacterDef, Traits, register, soft


class Mecha(Humanoid):
    lower = "none"
    sleeve = "long"
    sh_w = 8.4
    chest_w = 7.6
    waist_w = 4.4
    hip_w = 6.0
    arm_r = (2.6, 2.4, 3.2)
    leg_r = (3.2, 3.0, 4.2)
    hand_r = 2.6
    shoe_len = 4.6
    foot_h = 3.4
    default_expression = "neutral"

    def leg_materials(self, far: bool):
        return ("joint", "armor", "red")

    def back(self, cv: Canvas, rig: Rig) -> None:
        t = rig.torso
        thrust = rig.pose.ch("thrust")
        for side in (1, -1):
            k = 1.0 if side < 0 else rig.far
            # Swept wing binders with a thruster bell underneath.
            a = t.pt(side * 4.0 * k, 15.0)
            wing = [a, (a[0] + side * 15.0 * k, a[1] + 13.0), (a[0] + side * 18.5 * k, a[1] + 11.0),
                    (a[0] + side * 11.0 * k, a[1] - 5.0), (a[0] + side * 5.0 * k, a[1] - 7.0)]
            cv.poly(wing, self.m("blue"), 2 if side < 0 else 1, r=0.6, grp=G_BACK, form=1.0, bevel=2.0)
            cv.poly([(a[0] + side * 12.0 * k, a[1] + 9.0), wing[1], wing[2], (a[0] + side * 14.6 * k, a[1] + 4.0)],
                    self.m("armor"), 2 if side < 0 else 1, r=0.4, only=self.m("blue"), only_grp=G_BACK)
            bot = (a[0] + side * 7.0 * k, a[1] - 7.0)
            cv.capsule((bot[0], bot[1] + 3.0), bot, 1.8, 2.6, self.m("joint"), 1, grp=G_TAIL, form=1.0, bevel=1.6)
            if thrust > 0.0:
                tip = (bot[0] - 2.0, bot[1] - 7.0 - 9.0 * thrust)
                mid = ((bot[0] + tip[0]) * 0.5 + 1.0, (bot[1] + tip[1]) * 0.5)
                cv.lock((bot[0], bot[1] - 2.0), mid, tip, 2.6, 0.3, self.m("flame"), 2, n=6, grp=G_BACK)
                cv.lock((bot[0], bot[1] - 2.0), mid, (tip[0], tip[1] + 4.0), 1.3, 0.2, self.m("flame"), 4, n=6)

    def hair_back(self, cv: Canvas, rig: Rig) -> None:
        return

    def hair_front(self, cv: Canvas, rig: Rig) -> None:
        return

    def brows(self, cv: Canvas, rig: Rig) -> None:
        return

    def neck(self, cv: Canvas, rig: Rig) -> None:
        top = rig.head.pt(rig.fx * 0.15, -self.head_r + 7.0)
        cv.capsule((rig.neck[0], rig.neck[1] - 1.0), top, 2.8, 2.8, self.m("joint"), 1)

    def torso(self, cv: Canvas, rig: Rig) -> None:
        cv.shape(self.torso_poly(rig, grow=0.4), self.m("joint"), 2, grp=G_TORSO, form=0.9, bevel=3.0, cast=1.0)

    def lower_garment(self, cv: Canvas, rig: Rig) -> None:
        t, f = rig.torso, rig.far
        for side, k in ((-1, 1.0), (1, f)):  # skirt armour
            cv.poly([t.pt(side * 1.6 * k, 4.6), t.pt(side * 6.4 * k, 4.6), t.pt(side * 7.6 * k, -3.4), t.pt(side * 3.0 * k, -4.4)],
                    self.m("armor"), 2, r=0.6, grp=G_LOWER, form=1.0, bevel=1.8, cast=0.9)
        cv.poly([t.pt(-1.8, 4.6), t.pt(2.0 * f, 4.6), t.pt(1.2 * f, -4.4), t.pt(-1.0, -4.4)], self.m("red"), 2, r=0.5,
                grp=G_EXTRA, form=1.0, bevel=1.4)

    def outfit(self, cv: Canvas, rig: Rig) -> None:
        t = rig.torso
        f = rig.far
        # Chest block with cockpit gem, intakes and a gold collar.
        cv.poly([t.pt(-7.2, 18.0), t.pt(7.2 * f, 18.0), t.pt(6.4 * f, 10.4), t.pt(2.2 * f, 7.6), t.pt(-2.0, 7.6),
                 t.pt(-6.4, 10.4)], self.m("blue"), 2, r=0.9, grp=G_EXTRA, form=1.0, bevel=3.0, cast=1.0, hi=0.75)
        for side, k in ((-1, 1.0), (1, f)):
            cv.poly([t.pt(side * 6.4 * k, 16.6), t.pt(side * 3.0 * k, 16.6), t.pt(side * 3.2 * k, 14.0), t.pt(side * 6.2 * k, 14.0)],
                    self.m("gold"), 2, r=0.2, only=self.m("blue"), only_grp=G_EXTRA)
            for v in (15.8, 14.8):
                cv.stroke([t.pt(side * 6.4 * k, v), t.pt(side * 3.0 * k, v)], self.m("gold"), 0, width=0.0, only=self.m("gold"))
        cv.poly([t.pt(-2.4, 12.8), t.pt(2.6 * f, 12.8), t.pt(0.2, 8.6)], self.m("armor"), 3, r=0.5, only_grp=G_EXTRA)
        c = t.pt(0.2 * f, 11.4)
        cv.ellipse(c[0], c[1], 1.4, 1.4, self.m("visor"), 3)

    def shoe(self, cv, rig, far, ank, ang, mat, g, base) -> None:
        super().shoe(cv, rig, far, ank, ang, mat, g, base)
        knee = rig.knee_f if far else rig.knee_n
        k = (knee[0] + 0.6 + rig.turn, knee[1])
        cv.poly([(k[0] - 2.4, k[1] + 1.6), (k[0], k[1] + 3.0), (k[0] + 2.4, k[1] + 1.6), (k[0] + 1.8, k[1] - 1.8), (k[0] - 1.8, k[1] - 1.8)],
                self.m("blue"), base, r=0.3, grp=g, form=1.0, bevel=1.4)
        top = (ank[0] + 0.4, ank[1] + 1.6)
        cv.stroke([(top[0] - 5.0, top[1]), (top[0] + 5.0, top[1])], self.m("armor"), 0, width=0.4, only=self.m("armor"), only_grp=g)

    def arm_materials(self, far: bool):
        return ("joint", "joint")

    def arm_detail(self, cv, rig, far, sh, el, hand, base) -> None:
        g = G_ARM_F if far else G_ARM_N
        a = (el[0] + (hand[0] - el[0]) * 0.12, el[1] + (hand[1] - el[1]) * 0.12)
        b = (el[0] + (hand[0] - el[0]) * 0.80, el[1] + (hand[1] - el[1]) * 0.80)
        cv.capsule(a, b, 2.9, 3.6, self.m("armor"), base, grp=g, form=1.0, bevel=2.2, hi=0.75)
        c = (el[0] + (hand[0] - el[0]) * 0.62, el[1] + (hand[1] - el[1]) * 0.62)
        cv.capsule(c, b, 4.0, 4.0, self.m("blue"), base, only=self.m("armor"), only_grp=g, form=1.0, bevel=2.0)
        k = 1.0 if not far else rig.far * 0.3 + 0.7
        s = 1.0 if far else -1.0
        cv.shape(spline([(sh[0] - 5.0 * k, sh[1] - 1.8), (sh[0] - 4.4 * k, sh[1] + 3.6), (sh[0] + s * 1.0, sh[1] + 5.4),
                         (sh[0] + 4.4 * k, sh[1] + 3.6), (sh[0] + 5.0 * k, sh[1] - 1.8), (sh[0], sh[1] - 2.8)], closed=True, n=4),
                 self.m("armor"), 2, grp=G_HAND, form=1.0, bevel=2.8, cast=1.0, hi=0.7)
        cv.stroke([(sh[0] - 5.4 * k, sh[1] - 0.8), (sh[0], sh[1] - 1.8), (sh[0] + 5.4 * k, sh[1] - 0.8)], self.m("red"), 2, width=1.2,
                  only=self.m("armor"), only_grp=G_HAND)

    def head(self, cv: Canvas, rig: Rig) -> None:
        h = rig.head
        fx = rig.fx
        # Helmet: a rounded shell with cheek guards around a dark face plate.
        shell = spline([h.pt(-21.0, 3.0), h.pt(-17.0, 16.0), h.pt(0.0, 22.5), h.pt(17.4, 16.0), h.pt(21.0, 3.0), h.pt(19.6, -9.0),
                        h.pt(11.0, -17.0), h.pt(0.0, -18.6), h.pt(-11.0, -17.0), h.pt(-19.6, -9.0)], closed=True, n=6)
        cv.shape(shell, self.m("armor"), 2, grp=G_HEAD, form=1.0, bevel=7.0, cast=2.0, lo=-0.36, hi=0.76)
        plate = spline([h.pt(fx - 17.4, 3.0), h.pt(fx - 8.0, 5.6), h.pt(fx, 3.4), h.pt(fx + 8.0, 5.6), h.pt(fx + 15.6, 3.0),
                        h.pt(fx + 15.4, -7.0), h.pt(fx + 8.6, -13.4), h.pt(fx - 0.4, -14.6), h.pt(fx - 9.4, -13.4),
                        h.pt(fx - 17.0, -7.0)], closed=True, n=5)
        cv.shape(plate, self.m("gear"), 2, grp=G_NECK, only_grp=G_HEAD, form=1.0, bevel=2.0, hi=9.0)
        # Glass reflection across the visor.
        cv.tone_shape([h.pt(fx - 12.0, 5.0), h.pt(fx - 7.0, 5.0), h.pt(fx - 13.0, -11.0), h.pt(fx - 17.0, -8.0)], 1,
                      mats=self.m("gear"))
        cv.stroke([h.pt(fx - 4.0, 21.8), h.pt(fx - 3.4, 6.4)], self.m("armor"), 1, width=0.4, only=self.m("armor"))
        cv.stroke([h.pt(fx + 4.0, 21.8), h.pt(fx + 3.4, 6.4)], self.m("armor"), 1, width=0.4, only=self.m("armor"))

    def face(self, cv: Canvas, rig: Rig, over_hair: bool = False) -> None:
        if over_hair:
            return
        h = rig.head
        fx = rig.fx
        ex = rig.expr.eyes
        vis = self.m("visor")
        blink = rig.blink in ("closed", "half")
        for x, w, O in ((fx - 7.6, 4.0, -1), (fx + 7.0, 4.0 * (1.0 - 0.2 * rig.turn), 1)):
            y = -3.4
            if ex in ("closed", "asleep") or blink:
                cv.curve(h.pt(x - w, y), h.pt(x, y - 2.4), h.pt(x + w, y), vis, 2, width=1.2)
            elif ex == "happy" or (ex == "wink" and O < 0):
                cv.curve(h.pt(x - w, y - 1.8), h.pt(x, y + 4.6), h.pt(x + w, y - 1.8), vis, 3, width=1.6)
            elif ex in ("angry", "focused"):
                cv.poly([h.pt(x - w, y + (3.4 if O < 0 else 0.4)), h.pt(x + w, y + (0.4 if O < 0 else 3.4)), h.pt(x + w * 0.8, y - 3.4),
                         h.pt(x - w * 0.8, y - 3.4)], vis, 2, r=0.6)
            else:
                tall = {"wide": 5.6, "star": 5.6, "half": 3.2, "sleepy": 2.4, "teary": 4.4}.get(ex, 4.9)
                c = h.pt(x + rig.pose.look, y)
                cv.ellipse(c[0], c[1], w * 0.86, tall, vis, 2, rot=h.rot)
                cv.ellipse(c[0], c[1] - tall * 0.25, w * 0.58, tall * 0.55, vis, 3, rot=h.rot)
                cv.ellipse(*h.pt(x + 1.0 * cv.light_dir + rig.pose.look, y + tall * 0.40), w * 0.30, tall * 0.24, vis, 4, rot=h.rot)
        m = rig.expr.mouth
        if cv.scale >= 0.6:
            up = -1.0 if m == "frown" else 1.0
            if m in ("open", "sing", "grin", "o"):
                cv.poly([h.pt(fx - 2.2, -9.6), h.pt(fx + 1.8, -9.6), h.pt(fx + 0.8, -12.0), h.pt(fx - 1.2, -12.0)], vis, 2, r=0.3)
            else:
                cv.curve(h.pt(fx - 2.0, -10.6 + 0.5 * up), h.pt(fx - 0.2, -10.6 - 1.2 * up), h.pt(fx + 1.6, -10.6 + 0.5 * up), vis, 2,
                         width=0.5)
        if rig.expr.cheek:
            for x in (fx - 12.6, fx + 11.4):
                for dx in (-1.0, 0.8):
                    cv.stroke([h.pt(x + dx + 0.4, -8.0), h.pt(x + dx - 0.4, -9.8)], self.m("beam"), 1, width=0.5)

    def headwear(self, cv: Canvas, rig: Rig) -> None:
        h = rig.head
        gold = self.m("gold")
        x0 = rig.fx * 0.8
        for side in (-1, 1):
            k = 1.0 if side < 0 else 1.0 - 0.16 * rig.turn
            # Side intakes with fins.
            e = h.pt(side * 21.0 + rig.fx * 0.2, 0.0)
            cv.poly([(e[0] - side * 1.0, e[1] + 4.0), (e[0] + side * 5.6, e[1] + 14.0), (e[0] + side * 4.0, e[1] - 1.0)], self.m("blue"),
                    2, r=0.4, grp=G_HAT, form=1.0, bevel=1.6)
            cv.ellipse(e[0], e[1], 4.2 * k, 6.0, self.m("blue"), 2, rot=h.rot, grp=G_HAT, form=1.0, bevel=2.2, cast=1.0)
            cv.ellipse(e[0], e[1], 2.0 * k, 3.4, self.m("visor"), 2, rot=h.rot)
            # V-fin.
            a, b = h.pt(x0 + side * 0.6, 11.4), h.pt(x0 + side * 4.0 * k, 9.4)
            tip = h.pt(x0 + side * 22.0 * k, 32.0)
            cv.shape(quad(a, h.pt(x0 + side * 7.0 * k, 18.0), tip, 5) + quad(tip, h.pt(x0 + side * 12.0 * k, 15.0), b, 5) + [b], gold, 2,
                     grp=G_HAT, form=1.0, bevel=1.4, cast=1.2, hi=0.5)
        cv.poly([h.pt(x0 - 3.0, 14.4), h.pt(x0 + 3.0, 14.4), h.pt(x0 + 1.6, 6.6), h.pt(x0 - 1.6, 6.6)], self.m("red"), 2, r=0.6,
                grp=G_HAT, form=1.0, bevel=1.6)
        cv.poly([h.pt(x0 - 1.2, 12.6), h.pt(x0 + 1.2, 12.6), h.pt(x0, 9.6)], self.m("visor"), 3, r=0.2)

    def held(self, cv: Canvas, rig: Rig, name: str, hand: Point, ang: float, far: bool) -> None:
        if name != "saber":
            return
        direction = rig.pose.ch("blade", 0.3)
        self.rod(cv, hand, direction, 3.6, 4.0, "gear", r=1.5)
        dx, dy = math.sin(direction), math.cos(direction)
        a = (hand[0] + dx * 4.4, hand[1] + dy * 4.4)
        b = (hand[0] + dx * 38.0, hand[1] + dy * 38.0)
        cv.capsule(a, b, 2.2, 1.4, self.m("beam"), 1, grp=G_PROP)
        cv.capsule(a, b, 1.1, 0.7, self.m("beam"), 4)
        self.grip(cv, hand)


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
            soft("skin", (188, 194, 224), (136, 138, 186)),
            soft("armor", (248, 248, 255), (196, 198, 232)),
            soft("blue", (86, 132, 244), (54, 80, 194)),
            soft("red", (244, 84, 98), (182, 44, 84)),
            soft("gold", (255, 216, 112), (224, 154, 84)),
            soft("joint", (112, 114, 160), (76, 74, 120)),
            soft("gear", (46, 44, 82), (32, 28, 60)),
            soft("top", (86, 132, 244), (54, 80, 194)),
            soft("sleeve", (248, 248, 255), (196, 198, 232)),
            M("visor", (90, 255, 214), emissive=True),
            M("beam", (255, 120, 190), emissive=True),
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
