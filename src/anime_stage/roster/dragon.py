"""Pocket Dragon — a quadruped jade whelp: stubby legs, bat wings, bubble-fire breath."""

from __future__ import annotations

import math

import numpy as np

from anime_stage.engine import motion as mo
from anime_stage.engine.figure import (
    G_BACK, G_EXTRA, G_HAT, G_HEAD, G_LEG_F, G_LEG_N, G_NECK, G_PROP, G_TAIL, G_TORSO, Frame, Humanoid, Rig,
)
from anime_stage.engine.pose import REST, Pose, keyed, wave
from anime_stage.engine.raster import Canvas, Point, bezier, sd_circle, sd_ellipse, smin, taper
from anime_stage.roster import M, CharacterDef, Traits, ramp, register


class Dragon(Humanoid):
    eye_w = 3.5
    eye_h = 4.7
    blush_always = True
    default_expression = "happy"
    scale = 1.3
    aspect = 1.45

    # ------------------------------------------------------------ pose mapping
    def solve(self, pose: Pose, expr=None, blink=None) -> Rig:
        rig = super().solve(pose, expr, blink)
        curl = pose.ch("curl")
        knee = 0.5 * (pose.leg_n[1] + pose.leg_f[1])
        crouch = min(1.0, knee / 1.4)
        lift = (pose.lift * 1.5 + 1.0) if pose.airborne else 0.0
        self._air = pose.airborne
        self._curl = curl
        self._crouch = crouch
        by = 15.0 - 6.5 * curl - 2.6 * crouch + pose.dy + 0.4 * pose.breath + lift
        self._body = Frame((pose.dx, by), -pose.lean * 0.45)
        chase = pose.ch("chase")
        hx = pose.dx + 17.0 + pose.head_dx - 3.0 * curl - 13.0 * chase
        hy = by + 15.5 + pose.head_dy - 15.0 * curl - 2.0 * chase - pose.lean * 6.0
        rig.head = Frame((hx, hy), -pose.head_tilt - 0.25 * curl + 0.5 * chase)
        rig.fx = 0.0
        self._wing = max(pose.ch("wing"), min(1.0, (abs(pose.arm_n[0]) + abs(pose.arm_f[0])) / 4.4))
        self._chase = chase
        return rig

    def eye_centres(self, rig: Rig):
        return (2.2, 5.0, self.eye_w), (10.2, 5.4, self.eye_w * 0.62)

    # ------------------------------------------------------------ drawing
    def draw(self, cv: Canvas, rig: Rig) -> None:
        self.tail(cv, rig)
        self.wing(cv, rig, far=True)
        self.legs(cv, rig, far=True)
        self.body(cv, rig)
        self.legs(cv, rig, far=False)
        self.wing(cv, rig, far=False)
        self.neck_head(cv, rig)
        self.face(cv, rig)
        self.horns(cv, rig)
        self.fire(cv, rig)
        self.face_fx(cv, rig)

    def tail(self, cv: Canvas, rig: Rig) -> None:
        b = self._body
        a = b.pt(-12.0, -1.0)
        k = self._chase
        tip = (a[0] - 20.0 + rig.sway * 1.6 + 30.0 * k, a[1] + 9.0 + rig.bounce + rig.pose.ch("wag") * 4.0 + 6.0 * k)
        ctrl = (a[0] - 17.0 + 6.0 * k, a[1] - 7.0 + 16.0 * k - 4.0 * self._curl)
        pts = bezier(a, ctrl, tip, 9)
        cv.ribbon(pts, np.maximum(taper(5.6, 1.3, 9, belly=0.6), 0.05), self.m("skin"), 2, grp=G_TAIL, form=1.0,
                  bevel=3.0, lo=-0.3, hi=0.7)
        d = (pts[-1][0] - pts[-2][0], pts[-1][1] - pts[-2][1])
        n = math.hypot(*d) or 1.0
        ux, uy = d[0] / n, d[1] / n
        t = (float(pts[-1][0]), float(pts[-1][1]))
        cv.poly([(t[0] - ux * 1.0, t[1] - uy * 1.0), (t[0] + ux * 2.5 - uy * 3.6, t[1] + uy * 2.5 + ux * 3.6),
                 (t[0] + ux * 6.5, t[1] + uy * 6.5), (t[0] + ux * 2.5 + uy * 3.6, t[1] + uy * 2.5 - ux * 3.6)],
                self.m("fin"), 2, r=0.6, grp=G_TAIL, form=1.0, bevel=1.6)

    def wing(self, cv: Canvas, rig: Rig, far: bool) -> None:
        b = self._body
        up = self._wing
        root = b.pt(1.0 if far else -2.5, 7.5)
        base = 2.25 - 0.9 * up  # folded back .. raised
        ln = 11.0 + 6.0 * up
        tips = []
        for i, da in enumerate((0.0, 0.55, 1.05)):
            a = base + da * (0.55 + 0.6 * up)
            L = ln * (1.0 - 0.14 * i)
            tips.append((root[0] + math.cos(a) * L, root[1] + math.sin(a) * L))
        mids = [((tips[i][0] + tips[i + 1][0]) * 0.5 * 0.72 + root[0] * 0.28,
                 (tips[i][1] + tips[i + 1][1]) * 0.5 * 0.72 + root[1] * 0.28) for i in range(2)]
        pts = [root, tips[0], mids[0], tips[1], mids[1], tips[2]]
        g = G_BACK if far else G_EXTRA
        cv.poly(pts, self.m("fin"), 1 if far else 2, r=0.5, grp=g, form=0.8, bevel=2.0, cast=0.0 if far else 1.0)
        for t in tips:
            cv.stroke([root, t], self.m("skin"), 1 if far else 2, width=1.1, grp=g)

    def legs(self, cv: Canvas, rig: Rig, far: bool) -> None:
        b = self._body
        p = rig.pose
        g = G_LEG_F if far else G_LEG_N
        shade = 1 if far else 2
        m = self.m("skin")
        pairs = (  # (hip x on body, stride source, knee source)
            (8.5 + (2.0 if far else 0.0), p.leg_f if far else p.leg_n),
            (-9.0 + (2.5 if far else 0.0), p.leg_n if far else p.leg_f),
        )
        for hx, (swing, knee) in pairs:
            hip = b.pt(hx, -5.5)
            if self._curl > 0.5:
                paw = (hip[0] + 3.0, max(1.6, hip[1] - 3.0))
            elif self._air:
                paw = (hip[0] + swing * 4.0 + 1.0, hip[1] - 6.0 + min(1.5, knee) * 2.0)
            else:
                paw = (hip[0] + swing * 8.0, 2.0 + max(0.0, knee - 0.15) * 3.2)
            cv.capsule(hip, paw, 4.2, 3.2, m, shade, grp=g, form=1.0, bevel=2.6)
            cv.ellipse(paw[0] + 1.2, paw[1] - 0.2, 4.0, 2.4, m, shade, grp=g, form=1.0, bevel=1.8)
            if cv.scale >= 0.5:
                for dx in (1.6, 3.6):
                    cv.dot(paw[0] + dx, paw[1] - 1.2, self.m("horn"), 3, r=0.5)

    def body(self, cv: Canvas, rig: Rig) -> None:
        b = self._body
        m = self.m("skin")
        cv.ellipse(b.ox, b.oy, 15.5, 10.6 - 1.5 * self._crouch, m, 2, rot=b.rot, grp=G_TORSO, form=1.0, bevel=6.0,
                   lo=-0.34, hi=0.7)
        c = b.pt(1.5, -5.6)
        cv.ellipse(c[0], c[1], 12.0, 6.0, self.m("belly"), 2, rot=b.rot, only_grp=G_TORSO)
        for i, x in enumerate((-9.5, -4.5, 0.5, 5.5)):
            y = 10.0 - 0.045 * x * x
            cv.poly(b.pts([(x - 2.2, y - 1.0), (x - 0.6, y + 3.6 - 0.3 * i), (x + 2.2, y - 1.0)]), self.m("fin"), 2,
                    r=0.5, grp=G_EXTRA)

    def neck_head(self, cv: Canvas, rig: Rig) -> None:
        b, h = self._body, rig.head
        m = self.m("skin")
        cv.capsule(b.pt(10.0, 3.0), h.pt(-3.0, -6.0), 6.4, 5.6, m, 2, grp=G_NECK, form=1.0, bevel=3.5)
        reg = cv.region(h.ox - 16, h.oy - 14, h.ox + 22, h.oy + 15)
        if reg is None:
            return
        skull = h.pt(0.0, 1.5)
        snout = h.pt(10.5, -3.2)
        d = smin(sd_circle(reg.X, reg.Y, skull[0], skull[1], 11.2),
                 sd_ellipse(reg.X, reg.Y, snout[0], snout[1], 7.4, 5.4, h.rot), 4.5)
        cv.paint(reg, d, m, 2, grp=G_HEAD, form=1.0, bevel=4.5, cast=1.6, lo=-0.40, hi=0.72)
        j = h.pt(8.5, -6.4)
        cv.ellipse(j[0], j[1], 8.0, 2.6, self.m("belly"), 2, rot=h.rot, only_grp=G_HEAD)
        e = h.pt(-9.5, 1.0)
        cv.lock(h.pt(-6.0, 0.5), h.pt(-10.0, 3.5), (e[0] - 4.5 + rig.sway * 0.3, e[1] + 3.5), 2.6, 0.5, self.m("fin"),
                2, n=5, belly=0.8, grp=G_HAT)

    def nose(self, cv: Canvas, rig: Rig) -> None:
        p = rig.head.pt(15.0, -1.2)
        cv.dot(p[0], p[1], self.m("skin"), 0, r=0.5)

    def mouth(self, cv: Canvas, rig: Rig, kind: str) -> None:
        h = rig.head
        dark = self.m("mouth")
        if kind in ("open", "sing", "grin", "o", "sleep"):
            gape = {"sleep": 1.0, "o": 1.6}.get(kind, 2.8)
            cv.poly([h.pt(6.5, -5.4), h.pt(16.6, -4.6), h.pt(15.0, -4.6 - gape * 1.5), h.pt(8.5, -5.4 - gape)],
                    dark, 1, r=0.5, only_grp=G_HEAD)
            if kind != "sleep":
                cv.dot(*h.pt(14.2, -5.0), self.m("white"), 4, r=0.6)
        elif kind == "frown":
            cv.curve(h.pt(7.0, -6.6), h.pt(11.5, -4.4), h.pt(16.2, -6.0), dark, 1, width=0.0, only_grp=G_HEAD)
        else:
            cv.curve(h.pt(6.5, -4.6), h.pt(11.0, -7.0), h.pt(16.4, -4.2), dark, 1, width=0.0, only_grp=G_HEAD)

    def horns(self, cv: Canvas, rig: Rig) -> None:
        h = rig.head
        for x0, tip, sh in ((1.5, (-2.0, 20.5), 2), (-4.5, (-10.5, 17.5), 1)):
            cv.lock(h.pt(x0, 10.5), h.pt(x0 - 0.5, 15.0), h.pt(*tip), 2.5, 0.4, self.m("horn"), sh, n=5, grp=G_HAT,
                    form=1.0, bevel=1.3, cast=0.8)

    def fire(self, cv: Canvas, rig: Rig) -> None:
        f = rig.pose.ch("fire")
        if f <= 0.05:
            return
        h = rig.head
        a = h.pt(17.0, -6.0)
        ln = 9.0 + 12.0 * f
        tip = (a[0] + ln, a[1] + 1.0 + 2.0 * math.sin(f * 9.0))
        cv.lock(a, (a[0] + ln * 0.5, a[1] - 2.0), tip, 0.8, 0.6, self.m("flame"), 2, n=6, belly=2.2 + 2.4 * f,
                grp=G_PROP)
        cv.lock(a, (a[0] + ln * 0.4, a[1] - 1.2), (tip[0] - ln * 0.3, tip[1]), 0.5, 0.3, self.m("flame"), 4, n=5,
                belly=1.0 + 1.2 * f)
        for i, (dx, dy, r) in enumerate(((0.75, 5.0, 2.0), (1.05, -3.0, 1.5), (1.25, 4.0, 1.2))):
            wob = math.sin(f * 7.0 + i * 2.1) * 1.5
            cv.dot(a[0] + ln * dx, a[1] + dy + wob, self.m("bubble"), 3, r=r * (0.6 + 0.4 * f), grp=G_PROP)


def _idle(pose: Pose, p: float) -> Pose:
    return pose.but(x={"wag": wave(p * 2.0), "wing": 0.10 + 0.08 * mo.pulse(p, 0.7, 0.1)})


def _walk(pose: Pose, p: float) -> Pose:
    return pose.but(lean=0.0, head_dy=0.9 * wave(p * 2.0), x={"wag": wave(p * 2.0), "wing": 0.15})


@mo.motion(period=4.0, steps=12, expression="asleep")
def sleep(p: float) -> Pose:
    b = wave(p)
    return REST.but(breath=b, dy=0.3 * b, x={"curl": 1.0, "wing": 0.0}, sway=-1.0)


@mo.motion(period=1.3, steps=14, expression="sing")
def signature(p: float) -> Pose:
    s = wave(p)
    puff = max(0.0, s)
    return REST.but(
        lean=0.10 + 0.08 * puff, head_dx=1.5 + 2.0 * puff, head_dy=-1.5 + 2.5 * (1.0 - puff), head_tilt=0.06,
        leg_n=(0.30, 0.2), leg_f=(-0.30, 0.2),
        sway=-1.5 * puff, x={"fire": puff, "wing": 0.35 + 0.35 * puff, "wag": s},
        expression="sing" if puff > 0.1 else "happy",
    )


@mo.motion(period=1.0, steps=12, expression="joy")
def quirk(p: float) -> Pose:
    s, c = wave(p), wave(p * 2.0)
    return REST.but(
        dy=1.6 * max(0.0, c), lean=-0.10, head_tilt=0.10 * s,
        leg_n=(0.5 * s, 0.2 + 0.5 * max(0.0, c)), leg_f=(-0.5 * s, 0.2 + 0.5 * max(0.0, -c)),
        sway=2.0 * s, x={"chase": 0.75 + 0.2 * s, "wing": 0.3, "wag": c},
    )


@mo.motion(period=0.5, steps=8, expression="excited")
def special(p: float) -> Pose:
    s = wave(p)
    return REST.but(airborne=True, lift=3.0 + 1.5 * s, leg_n=(0.2, 0.9), leg_f=(-0.2, 0.9), head_tilt=-0.1,
                    sway=1.0 * s, bounce=-1.0, x={"wing": 0.6 + 0.4 * s, "fire": 0.5 + 0.5 * s},
                    expression="sing")


register(
    CharacterDef(
        id="dragon",
        name="Pocket Dragon",
        tagline="Cheeky jade dragon whelp who chases its tail and breathes bubble-fire",
        home_scene="alley",
        figure=Dragon,
        materials=[
            ramp("skin", [(22, 110, 100), (40, 160, 124), (84, 208, 150), (150, 236, 180), (216, 252, 220)]),
            ramp("blush", [(40, 170, 150), (70, 196, 170), (255, 168, 150), (255, 190, 170), (255, 214, 196)]),
            M("iris", (255, 176, 40)),
            M("belly", (255, 240, 200), value_span=0.2),
            M("fin", (255, 150, 96)),
            M("horn", (255, 244, 214), value_span=0.24),
            M("mouth", (150, 50, 70)),
            M("flame", (255, 150, 80), emissive=True),
            M("bubble", (150, 240, 255), emissive=True),
        ],
        motions={
            "idle": mo.extend(mo.idle, _idle),
            "walk": mo.extend(mo.walk, _walk),
            "sleep": sleep,
            "signature": signature,
            "quirk": quirk,
            "special": special,
        },
        traits=Traits(energy=0.85, sociability=0.7, playfulness=0.95, focus=0.25, shyness=0.1),
        accent=(86, 230, 152),
        vfx="bubblefire",
        quirk="chases its tail and curls up for a nap",
        signature="Bubble-Fire Breath",
        chatter=("Rawr!", "*sniffs ramen*", "Shiny?!", "Bloop-fwoosh!", "Tail caught!"),
    )
)
