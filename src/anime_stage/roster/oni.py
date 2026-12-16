"""Taiko Oni — horned festival drummer: wild red hair, happi coat, thunderous sticks."""

from __future__ import annotations

from anime_stage.engine import motion as mo
from anime_stage.engine.figure import G_HAT, G_PROP, G_TORSO, Humanoid, Rig
from anime_stage.engine.pose import REST, Pose, wave
from anime_stage.engine.raster import Canvas, Point
from anime_stage.roster import M, CharacterDef, Traits, ramp, register


class Oni(Humanoid):
    lower = "shorts"
    sleeve = "short"
    sh_w = 9.8
    chest_w = 8.0
    arm_r = (3.4, 2.9, 2.5)
    leg_r = (4.9, 3.9, 2.9)
    eye_slant = 0.4
    blush_always = True
    default_expression = "happy"
    bang_locks = (
        (-10.0, -16.0, -3.0, 5.6),
        (9.5, 15.5, -2.0, 5.4),
        (-6.0, -10.5, 3.5, 5.8),
        (5.5, 9.5, 4.0, 5.6),
        (-0.5, 0.5, 0.5, 6.0),
    )

    def leg_materials(self, far: bool):
        return ("skin", "legwear", "shoe")

    def hair_back(self, cv: Canvas, rig: Rig) -> None:
        self.back_hair_long(cv, rig, length=21.0, width=25.0, n=7, flare=1.9, lock_w=6.0)
        self.spikes(cv, rig, (60, 96, 128, 156, 184), length=6.5, width=5.2)

    def hair_front(self, cv: Canvas, rig: Rig) -> None:
        self.hair_cap(cv, rig)
        self.bangs(cv, rig)
        self.side_locks(cv, rig, length=14.0, width=3.6, curl=2.2)
        self.hair_shine(cv, rig)

    def outfit(self, cv: Canvas, rig: Rig) -> None:
        t = rig.torso
        f = rig.far
        # Open happi coat: bare collarbone, sarashi chest wrap, white lapels, red obi.
        cv.poly([t.pt(-3.4, 26.0), t.pt(3.4 * f, 26.0), t.pt(2.4 * f, 9.0), t.pt(-2.4, 9.0)], self.m("skin"), 2,
                only_grp=G_TORSO)
        cv.poly([t.pt(-3.2, 20.0), t.pt(3.2 * f, 20.0), t.pt(2.8 * f, 13.0), t.pt(-2.8, 13.0)], self.m("wrap"), 2,
                only_grp=G_TORSO)
        for v in (17.6, 15.4):
            cv.stroke([t.pt(-3.0, v), t.pt(3.0 * f, v)], self.m("wrap"), 1, width=0.0, only_grp=G_TORSO)
        for side, k in ((-1, 1.0), (1, f)):
            cv.stroke([t.pt(side * 3.6 * k, 26.0), t.pt(side * 2.7 * k, 9.0)], self.m("lapel"), 2, width=1.5,
                      only_grp=G_TORSO)
        self.band(cv, rig, 7.4, 10.2, "obi", 2)

    def arm_detail(self, cv, rig, far, sh, el, hand, base) -> None:
        w = (hand[0] + (el[0] - hand[0]) * 0.25, hand[1] + (el[1] - hand[1]) * 0.25)
        cv.capsule(w, (hand[0] + (el[0] - hand[0]) * 0.08, hand[1] + (el[1] - hand[1]) * 0.08),
                   self.arm_r[2] + 0.4, self.arm_r[2] + 0.4, self.m("obi"), base, only=self.m("skin"))

    def headwear(self, cv: Canvas, rig: Rig) -> None:
        h = rig.head
        R = self.head_r
        for side in (-1, 1):
            k = 1.0 if side < 0 else rig.far
            x = rig.fx * 0.7 + side * 7.5 * k
            cv.lock(h.pt(x, R - 6.0), h.pt(x + side * 1.5, R + 1.0), h.pt(x + side * 3.2, R + 6.5), 2.8, 0.4,
                    self.m("horn"), 2, n=5, grp=G_HAT, form=1.0, bevel=1.4, cast=1.0)

    def mouth(self, cv: Canvas, rig: Rig, kind: str) -> None:
        super().mouth(cv, rig, kind)
        if cv.scale >= 0.5:  # a little fang
            p = rig.head.pt(rig.fx + 1.0 * rig.turn + 1.5, -13.3)
            cv.dot(p[0], p[1], self.m("white"), 4, r=0.5)

    def held(self, cv: Canvas, rig: Rig, name: str, hand: Point, ang: float, far: bool) -> None:
        if name == "stick":
            self.rod(cv, hand, ang + 3.14159 + (0.5 if far else -0.5) * rig.pose.ch("twirl"), 9.5, 2.0, "wood",
                     r=1.0, shade=3)

    def front(self, cv: Canvas, rig: Rig) -> None:
        if rig.pose.ch("drum") <= 0.0:
            return
        cx, cy = rig.hip[0] + 17.0, 17.0
        body, skin_ = self.m("drum"), self.m("drumhead")
        for x in (-5.0, 5.0):
            cv.capsule((cx + x * 0.5, cy - 6.0), (cx + x, 1.5), 1.1, 1.1, self.m("wood"), 1, grp=G_PROP)
        cv.ellipse(cx, cy, 9.0, 10.5, body, 2, grp=G_PROP, form=1.0, bevel=5.0)
        cv.ellipse(cx - 2.2, cy + 0.6, 6.2, 9.4, skin_, 3 if rig.pose.ch("hit") < 0.5 else 4, rot=0.12, grp=G_PROP,
                   form=0.6, bevel=3.0)
        for a in (-0.8, 0.0, 0.8):
            cv.dot(cx + 4.6, cy + a * 8.0, self.m("lapel"), 3, r=0.7)


def _sticks(pose: Pose, p: float) -> Pose:
    return pose.but(prop_n="stick", prop_f="stick")


@mo.motion(period=0.62, steps=10, expression="excited")
def signature(p: float) -> Pose:
    s = wave(p)
    up_n, up_f = max(0.0, s), max(0.0, -s)
    return REST.but(
        turn=0.78, lean=0.16 + 0.03 * abs(s), head_tilt=-0.06, head_dy=-0.4 * abs(s),
        arm_n=(0.75 + 1.35 * up_n, 0.75 - 0.40 * up_n), prop_n="stick",
        arm_f=(0.95 + 1.35 * up_f, 0.65 - 0.40 * up_f), arm_f_front=True, prop_f="stick",
        leg_n=(-0.42, 0.32), leg_f=(0.50, 0.50),
        sway=1.4 * s, bounce=-0.8 * abs(s),
        x={"drum": 1.0, "hit": 1.0 - abs(s)},
    )


@mo.motion(period=1.0, steps=12, expression="grin")
def quirk(p: float) -> Pose:
    s = wave(p)
    return REST.but(
        turn=0.2, head_tilt=0.08 * s, lean=-0.03,
        arm_n=(-1.35, -1.20), prop_n="stick", arm_f=(1.40, 1.15), arm_f_front=True, prop_f="stick",
        leg_n=(-0.22, 0.0), leg_f=(0.26, 0.0),
        sway=0.8 * s, x={"twirl": p * 12.566},
        expression="wink",
    )


register(
    CharacterDef(
        id="oni",
        name="Taiko Oni",
        tagline="Horned festival taiko drummer whose thunderous beats shake the matsuri",
        home_scene="festival",
        figure=Oni,
        materials=[
            ramp("skin", [(150, 80, 86), (206, 128, 108), (240, 176, 138), (250, 202, 168), (255, 226, 200)]),
            M("hair", (232, 64, 60)),
            M("iris", (255, 196, 60)),
            M("top", (44, 76, 170)),
            M("sleeve", (44, 76, 170)),
            M("lapel", (244, 244, 250), value_span=0.2),
            M("wrap", (246, 240, 232), value_span=0.2),
            M("obi", (226, 60, 66)),
            M("bottom", (34, 34, 60)),
            M("legwear", (244, 240, 236), value_span=0.2),
            M("shoe", (150, 100, 66)),
            M("horn", (255, 236, 196), value_span=0.24),
            M("wood", (196, 150, 100)),
            M("drum", (150, 52, 50)),
            M("drumhead", (250, 236, 210), value_span=0.2),
        ],
        motions={
            "dance": mo.extend(mo.dance, _sticks),
            "special": mo.extend(mo.special, _sticks),
            "signature": signature,
            "quirk": quirk,
        },
        traits=Traits(energy=0.9, sociability=0.85, playfulness=0.75, focus=0.4, shyness=0.05),
        accent=(255, 110, 72),
        vfx="taiko",
        quirk="spins her drumsticks in a festival flourish",
        signature="Taiko Thunder Beat",
        chatter=("DON DON KA!", "Festival time!", "Feel that bass!", "Matsuri hype!", "One more beat!"),
    )
)
