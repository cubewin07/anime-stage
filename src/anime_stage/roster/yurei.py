"""Lantern Yurei — shy floating ghost girl: long pale hair, white kimono, hitodama flame."""

from __future__ import annotations

import math

from anime_stage.engine import motion as mo
from anime_stage.engine.figure import G_HAT, G_LOWER, G_PROP, Humanoid, Rig
from anime_stage.engine.pose import REST, Pose, wave
from anime_stage.engine.raster import Canvas
from anime_stage.roster import M, CharacterDef, Traits, ramp, register


class Yurei(Humanoid):
    lower = "none"
    sleeve_drop = 12.5
    sleeve_trim = "trim"
    eye_slant = -0.45
    blush_always = True
    default_expression = "timid"
    bang_locks = (
        (-10.0, -15.5, -9.0, 5.8),
        (9.5, 15.0, -8.0, 5.6),
        (-6.0, -9.5, -1.5, 6.2),
        (5.5, 9.0, -1.0, 6.0),
        (-0.5, -1.0, 1.0, 6.6),
    )

    def solve(self, pose: Pose, expr=None, blink=None) -> Rig:
        # A ghost never touches the ground: she hovers, bobbing with her breathing.
        hover = 3.0 + 1.2 * pose.breath + pose.lift
        return super().solve(pose.but(airborne=True, lift=hover), expr, blink)

    def leg(self, cv: Canvas, rig: Rig, far: bool) -> None:
        return

    def hair_back(self, cv: Canvas, rig: Rig) -> None:
        self.back_hair_long(cv, rig, length=47.0, width=23.0, n=7, flare=0.8, lock_w=6.6)

    def hair_front(self, cv: Canvas, rig: Rig) -> None:
        self.hair_cap(cv, rig)
        self.bangs(cv, rig)
        self.side_locks(cv, rig, length=28.0, width=3.8, curl=0.8)
        self.hair_shine(cv, rig)

    def lower_garment(self, cv: Canvas, rig: Rig) -> None:
        # The kimono trails off into a wisp instead of legs.
        a = rig.torso.pt(0.5, 5.0)
        sw = rig.sway
        mid = (a[0] - 2.0 + sw * 0.5, a[1] - 15.0)
        tip = (a[0] - 10.0 + sw * 1.4, max(1.5, a[1] - 27.0 + rig.bounce))
        cv.lock(a, mid, tip, 8.4, 0.5, self.m("top"), 2, n=9, belly=1.6, grp=G_LOWER, form=1.0, bevel=4.0,
                cast=1.4)
        cv.lock((a[0], a[1] - 9.0), (mid[0], mid[1] - 2.0), tip, 4.0, 0.3, self.m("trim"), 2, n=6, belly=0.6,
                only_grp=G_LOWER)

    def outfit(self, cv: Canvas, rig: Rig) -> None:
        self.collar_cross(cv, rig, "trim", depth=9.5)
        self.band(cv, rig, 6.5, 10.5, "obi", 2)

    def headwear(self, cv: Canvas, rig: Rig) -> None:
        h = rig.head
        R = self.head_r
        x = rig.fx * 0.7
        cloth = self.m("cloth")
        cv.poly([h.pt(x - 5.0, R - 6.5), h.pt(x + 5.0, R - 6.5), h.pt(x, R + 3.0)], cloth, 3, r=0.6, grp=G_HAT,
                cast=1.0)
        pts = [h.pt(math.cos(a) * (R + 1.5) - rig.turn, 2.4 + math.sin(a) * (R + 1.2))
               for a in [math.radians(d) for d in range(40, 141, 20)]]
        cv.stroke(pts, cloth, 2, width=1.4, only=self.m("hair"))

    def front(self, cv: Canvas, rig: Rig) -> None:
        # Hitodama: a cold flame drifting beside her leading hand.
        fl = rig.pose.ch("flicker")
        c = (rig.hand_f[0] + 5.0 + rig.pose.ch("orbit_x"), rig.hand_f[1] + 6.0 + 1.2 * fl + rig.pose.ch("orbit_y"))
        m = self.m("flame")
        cv.lock((c[0] - 1.5 - rig.sway * 0.4, c[1] + 8.5 + fl), (c[0] + 3.0, c[1] + 3.5), (c[0], c[1] - 3.2), 0.4, 3.6,
                m, 2, n=6, belly=1.4, grp=G_PROP)
        cv.ellipse(c[0], c[1] - 0.8, 2.1, 2.5, m, 4)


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
            ramp("skin", [(150, 160, 204), (200, 210, 238), (234, 240, 252), (246, 249, 255), (255, 255, 255)]),
            ramp("blush", [(170, 150, 220), (196, 170, 230), (214, 190, 240), (226, 208, 246), (238, 226, 250)]),
            M("hair", (168, 196, 236)),
            M("iris", (96, 214, 206)),
            M("top", (238, 243, 255), value_span=0.2),
            M("sleeve", (238, 243, 255), value_span=0.2),
            M("trim", (150, 190, 236)),
            M("obi", (110, 136, 200)),
            M("cloth", (250, 250, 255), value_span=0.16),
            M("legwear", (238, 243, 255)),
            M("shoe", (238, 243, 255)),
            M("bottom", (238, 243, 255)),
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
