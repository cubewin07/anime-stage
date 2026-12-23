"""Lantern Yurei — shy floating ghost girl: long pale hair, white kimono, hitodama flame."""

from __future__ import annotations

import math

from anime_stage.engine import motion as mo
from anime_stage.engine.figure import G_EXTRA, G_HAT, G_LOWER, G_PROP, Humanoid, Rig
from anime_stage.engine.pose import REST, Pose, wave
from anime_stage.engine.raster import Canvas, quad
from anime_stage.roster import M, CharacterDef, Traits, ramp, register, soft


class Yurei(Humanoid):
    lower = "none"
    sleeve_drop = 12.0
    sleeve_trim = "trim"
    eye_slant = -0.5
    default_expression = "timid"
    fringe_line = (
        (-21.0, 1.0), (-19.5, -10.0), (-15.0, 4.5), (-13.5, -0.5), (-9.5, 6.5), (-8.5, 0.0), (-4.5, 7.0), (-3.5, -0.5),
        (0.5, 7.5), (2.5, -0.5), (6.0, 7.0), (8.0, 0.0), (11.0, 6.0), (13.5, -0.5), (15.5, 4.0), (19.5, -9.0), (21.0, 1.0),
    )

    def solve(self, pose: Pose, expr=None, blink=None) -> Rig:
        # A ghost never touches the ground: she hovers, bobbing with her breathing.
        hover = 5.0 + 1.2 * pose.breath + pose.lift
        return super().solve(pose.but(airborne=True, lift=hover), expr, blink)

    def leg(self, cv: Canvas, rig: Rig, far: bool) -> None:
        return

    def hair_back(self, cv: Canvas, rig: Rig) -> None:
        y = rig.head.oy
        cv.fade(self.m("hair"), y - 14.0, y - 56.0)
        self.mane(cv, rig, length=56.0, top=20.5, mid=25.0, bottom=20.0, tips=8, depth=12.0, wave=1.8)

    def hair_front(self, cv: Canvas, rig: Rig) -> None:
        self.fringe(cv, rig, part=0.0, spikes=((30, 3.0, -10), (140, 3.4, 10)))
        self.ahoge(cv, rig, x=5.0, size=6.0, lean=1.0)
        self.side_locks(cv, rig, length=36.0, width=5.4, curl=1.4)

    def lower_garment(self, cv: Canvas, rig: Rig) -> None:
        # The kimono trails off into a wisp instead of legs.
        t, sw = rig.torso, rig.sway
        a = t.pt(0.3, 4.0)
        base = max(1.2, a[1] - 31.0 + rig.bounce)
        robe = self.m("robe")
        tip = (a[0] - 15.0 + sw * 2.0, base)
        knee = (a[0] - 1.0 + sw * 0.8, a[1] - 15.0)
        left = quad(t.pt(-5.4, 6.0), (knee[0] - 10.5, knee[1] + 6.0), (knee[0] - 7.6, knee[1] - 3.0), 7) \
            + quad((knee[0] - 7.6, knee[1] - 3.0), (tip[0] + 5.5, tip[1] + 6.0), tip, 6)
        second = (tip[0] + 14.0 + sw * 0.4, base + 5.4)
        notch = (knee[0] - 1.4, base + 8.6)
        right = quad(tip, (notch[0] - 6.0, base + 2.0), notch, 5) + quad(notch, (second[0] - 3.0, base + 3.4), second, 4) \
            + quad(second, (knee[0] + 10.5, knee[1] - 4.0), (knee[0] + 8.4, knee[1] + 4.0), 6) \
            + quad((knee[0] + 8.4, knee[1] + 4.0), (a[0] + 7.4, a[1] - 2.0), t.pt(5.2 * rig.far, 6.0), 5) + [t.pt(5.2 * rig.far, 6.0)]
        cv.fade(robe, a[1] - 9.0, base + 2.0)
        cv.shape(left + right, robe, 2, grp=G_LOWER, form=1.0, bevel=4.0, cast=1.2)
        cv.tone_curve(t.pt(1.5, 4.0), (knee[0] + 4.0, knee[1] + 4.0), (notch[0] + 1.0, notch[1] + 1.0), -1, width=1.2, mats=robe)
        cv.tone_curve(t.pt(-2.5, 4.0), (knee[0] - 5.0, knee[1] + 3.0), (tip[0] + 5.0, tip[1] + 4.0), -1, width=0.7, mats=robe)

    def outfit(self, cv: Canvas, rig: Rig) -> None:
        self.collar_cross(cv, rig, "trim", depth=8.5)
        self.band(cv, rig, 5.0, 9.6, "obi", 2)
        self.band(cv, rig, 6.9, 7.7, "cloth", 2)
        self.bow(cv, rig.torso.pt(0.6, 7.3), 2.6, "cloth", tails=6.0)

    def headwear(self, cv: Canvas, rig: Rig) -> None:
        h = rig.head
        # Spider lilies tucked into her hair, and the small white headcloth.
        x = rig.fx * 0.7
        cloth = self.m("cloth")
        cv.poly([h.pt(x - 5.6, 14.0), h.pt(x + 5.6, 14.0), h.pt(x, 25.0)], cloth, 2, r=0.8, grp=G_HAT, form=1.0, bevel=2.0,
                cast=1.0)
        for side in (-1, 1):
            cv.stroke([h.pt(x + side * 5.6, 14.6), h.pt(x * 0.6 + side * 14.0, 13.2), h.pt(side * 21.5, 8.0)], cloth, 2,
                      width=1.1, only=self.m("hair"))
        c = h.pt(-16.5 + rig.fx * 0.3, 9.5)
        petal = self.m("lily")
        for i in range(6):
            a = 0.3 + i * math.pi / 3
            tip = (c[0] + math.cos(a) * 5.2, c[1] + math.sin(a) * 5.2)
            cv.lock(c, (c[0] + math.cos(a + 0.35) * 3.4, c[1] + math.sin(a + 0.35) * 3.4), tip, 0.7, 0.35, petal,
                    2 if i % 2 else 3, n=4, belly=0.7, grp=G_EXTRA)
        cv.dot(c[0], c[1], self.m("flame"), 3, r=1.0)

    def front(self, cv: Canvas, rig: Rig) -> None:
        # Hitodama: a cold flame drifting beside her leading hand.
        fl = rig.pose.ch("flicker")
        c = (rig.hand_f[0] + 11.0 + rig.pose.ch("orbit_x"), rig.hand_f[1] + 4.0 + 1.2 * fl + rig.pose.ch("orbit_y"))
        m = self.m("flame")
        s = rig.sway * 0.4
        cv.lock((c[0] - 2.4 - s, c[1] + 11.5 + fl), (c[0] + 4.4, c[1] + 5.0), (c[0], c[1] - 2.6), 0.3, 4.4, m, 1, n=8,
                belly=1.4, grp=G_PROP)
        cv.lock((c[0] - 0.6 - s, c[1] + 7.0 + fl), (c[0] + 2.6, c[1] + 3.0), (c[0], c[1] - 2.6), 0.3, 3.2, m, 2, n=7, belly=0.9)
        cv.ellipse(c[0], c[1] - 2.4, 2.3, 2.6, m, 4)


def _ghost(pose: Pose, p: float) -> Pose:
    s = wave(p)
    return pose.but(
        arm_n=(0.62 + 0.04 * s, 1.20), arm_f=(0.86 - 0.04 * s, 1.05), arm_f_front=True,
        x={"flicker": wave(p * 2.0)},
    )


@mo.motion(period=1.8, steps=16, expression="surprised")
def signature(p: float) -> Pose:
    s = wave(p)
    return REST.but(
        turn=0.3, lift=2.5 + 2.0 * s, lean=-0.05, head_tilt=-0.08,
        arm_n=(-1.85, -0.50), arm_f=(2.05, 0.45), arm_f_front=True,
        sway=2.2 * s, bounce=-1.5,
        x={"flicker": wave(p * 3.0), "orbit_x": -14.0 + 20.0 * math.cos(p * 6.283) - 8.0,
           "orbit_y": 9.0 * math.sin(p * 6.283) + 4.0},
    )


@mo.motion(period=2.6, steps=12, expression="shy")
def quirk(p: float) -> Pose:
    s = wave(p)
    return REST.but(
        turn=0.6, lean=0.10, head_tilt=0.20, head_dy=-0.6, dx=-1.5 * s,
        arm_n=(1.25, 1.55), arm_f=(1.45, 1.40), arm_f_front=True,  # hiding behind her sleeves
        sway=1.0 * s, x={"flicker": wave(p * 2.0)},
    )


register(
    CharacterDef(
        id="yurei",
        name="Lantern Yurei",
        tagline="Shy floating ghost girl who drifts behind friends with a pale hitodama lantern",
        home_scene="bamboo",
        figure=Yurei,
        materials=[
            ramp("skin", [(140, 124, 190), (206, 200, 238), (240, 240, 254), (248, 249, 255), (255, 255, 255)]),
            ramp("blush", [(190, 140, 214), (212, 160, 224), (226, 184, 234), (234, 202, 242), (238, 218, 246)]),
            soft("hair", (208, 222, 252), (158, 166, 226), tip=(140, 226, 232), tip_shadow=(104, 164, 214)),
            ramp("iris", [(28, 62, 110), (44, 122, 150), (92, 206, 204), (160, 242, 224), (234, 255, 248)]),
            soft("top", (244, 246, 255), (198, 200, 236)),
            soft("sleeve", (244, 246, 255), (198, 200, 236)),
            soft("robe", (244, 246, 255), (198, 200, 236), tip=(122, 208, 232), tip_shadow=(98, 150, 214)),
            soft("trim", (150, 172, 236), (108, 118, 200)),
            soft("obi", (110, 116, 198), (76, 74, 156)),
            soft("cloth", (255, 255, 255), (212, 208, 238)),
            soft("lily", (240, 92, 128), (184, 46, 110)),
            M("flame", (110, 250, 226), emissive=True),
        ],
        motions={
            "idle": mo.extend(mo.idle, _ghost),
            "walk": mo.extend(mo.walk, _ghost),
            "dash": mo.extend(mo.dash, lambda pose, p: pose.but(x={"flicker": wave(p)})),
            "sleep": mo.extend(mo.idle, lambda pose, p: _ghost(pose, p).but(
                head_tilt=0.26, head_dy=-1.0, lift=-1.5, expression="asleep"), period=4.2, expression="asleep"),
            "signature": signature,
            "quirk": quirk,
        },
        traits=Traits(energy=0.35, sociability=0.2, playfulness=0.35, focus=0.55, shyness=0.95),
        accent=(120, 242, 224),
        vfx="wisps",
        levitates=True,
        quirk="fades into thin air and peeks out shyly",
        signature="Hitodama Wisp Swirl",
        chatter=("U-um... boo...", "D-don't look at me...", "*floats quietly*", "Cold lantern...", "Eep?!"),
    )
)
