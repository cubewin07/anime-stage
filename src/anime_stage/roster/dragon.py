"""Pocket Dragon — a quadruped jade whelp: stubby legs, bat wings, bubble-fire breath."""

from __future__ import annotations

import math

import numpy as np

from anime_stage.engine import motion as mo
from anime_stage.engine.figure import (
    G_ARM_N, G_BACK, G_EXTRA, G_HAT, G_HEAD, G_LEG_F, G_LEG_N, G_PROP, G_TAIL, G_TORSO, Frame, Humanoid, Rig,
)
from anime_stage.engine.pose import REST, Pose, wave
from anime_stage.engine.raster import Canvas, quad, spline
from anime_stage.roster import M, CharacterDef, Traits, ramp, register, soft


class Dragon(Humanoid):
    eye_w = 4.9
    eye_h = 6.0
    brow = "skin"
    rest_brows = False
    default_expression = "happy"
    scale = 1.24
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
        by = 14.0 - 5.0 * curl - 2.6 * crouch + pose.dy + 0.4 * pose.breath + lift
        self._body = Frame((pose.dx - 4.0, by), -pose.lean * 0.45)
        chase = pose.ch("chase")
        hx = pose.dx + 9.5 + pose.head_dx - 1.0 * curl - 8.0 * chase
        hy = by + 20.5 + pose.head_dy - 11.0 * curl - 1.0 * chase - pose.lean * 6.0
        rig.head = Frame((hx, hy), -pose.head_tilt - 0.16 * curl + 0.3 * chase)
        rig.fx = 0.0
        self._wing = max(pose.ch("wing"), min(1.0, (abs(pose.arm_n[0]) + abs(pose.arm_f[0])) / 4.4))
        self._chase = chase
        return rig

    def eye_centres(self, rig: Rig):
        return (-4.4, -0.6, self.eye_w), (10.2, -0.6, self.eye_w * 0.82)

    # ------------------------------------------------------------ drawing
    def draw(self, cv: Canvas, rig: Rig) -> None:
        self.tail(cv, rig)
        self.wing(cv, rig, far=True)
        self.legs(cv, rig, far=True)
        self.body(cv, rig)
        self.legs(cv, rig, far=False)
        self.wing(cv, rig, far=False)
        self.skull(cv, rig)
        self.face(cv, rig)
        self.brows(cv, rig)
        self.horns(cv, rig)
        self.fire(cv, rig)
        self.face_fx(cv, rig)

    def tail(self, cv: Canvas, rig: Rig) -> None:
        b = self._body
        k = self._chase
        wag = rig.pose.ch("wag") * 3.0 + rig.sway * 1.4
        a = b.pt(-8.0, -1.0)
        pts = spline([a, (a[0] - 12.0 + 4.0 * k, a[1] - 6.5 + 9.0 * k), (a[0] - 22.0 + wag * 0.4 + 14.0 * k, a[1] - 2.0 + 14.0 * k),
                      (a[0] - 23.0 + wag + 24.0 * k, a[1] + 10.0 + rig.bounce + 10.0 * k)], n=5)
        arr = np.asarray(pts, dtype=np.float32)
        skin = self.m("skin")
        radii = np.maximum(np.linspace(6.4, 1.6, len(arr)), 0.05)
        cv.ribbon(arr, radii, skin, 2, grp=G_TAIL, form=1.0, bevel=3.6, lo=-0.24, hi=0.8)
        for i in (4, 8, 12):  # back spines running down the tail
            d = arr[i + 1] - arr[i - 1]
            n = math.hypot(float(d[0]), float(d[1])) or 1.0
            nx, ny = float(-d[1]) / n, float(d[0]) / n
            if ny < 0:
                nx, ny = -nx, -ny
            c = (float(arr[i][0]) + nx * radii[i] * 0.7, float(arr[i][1]) + ny * radii[i] * 0.7)
            ux, uy = float(d[0]) / n, float(d[1]) / n
            cv.poly([(c[0] - ux * 2.0, c[1] - uy * 2.0), (c[0] + nx * 4.0 + ux, c[1] + ny * 4.0 + uy), (c[0] + ux * 2.0, c[1] + uy * 2.0)],
                    self.m("fin"), 2, r=0.4, grp=G_EXTRA)
        d = arr[-1] - arr[-3]
        n = math.hypot(float(d[0]), float(d[1])) or 1.0
        f = Frame((float(arr[-1][0]), float(arr[-1][1])), math.atan2(float(d[1]), float(d[0])) - math.pi / 2)
        leaf = quad(f.pt(0, -1.0), f.pt(-8.0, 3.0), f.pt(0, 12.0), 6) + quad(f.pt(0, 12.0), f.pt(8.0, 3.0), f.pt(0, -1.0), 6)
        cv.shape(leaf, self.m("fin"), 2, grp=G_EXTRA, form=1.0, bevel=2.0)

    def wing(self, cv: Canvas, rig: Rig, far: bool) -> None:
        b = self._body
        up = self._wing
        root = b.pt(1.5 if far else -3.0, 6.5)
        base = 2.45 - 0.85 * up - (0.35 if far else 0.0)  # folded back .. raised
        ln = 17.0 + 8.0 * up
        tips = []
        for i, da in enumerate((0.0, 0.52, 1.00)):
            a = base + da * (0.60 + 0.5 * up)
            r = ln * (1.0 - 0.16 * i)
            tips.append((root[0] + math.cos(a) * r + rig.sway * 0.3, root[1] + math.sin(a) * r))
        edge = quad(root, (root[0] + (tips[0][0] - root[0]) * 0.4 + 2.0, root[1] + (tips[0][1] - root[1]) * 0.75 + 2.0), tips[0], 5)
        for p, q in zip(tips, tips[1:]):
            mid = ((p[0] + q[0]) * 0.33 + root[0] * 0.34, (p[1] + q[1]) * 0.33 + root[1] * 0.34)
            edge += quad(p, mid, q, 5)
        edge += [tips[-1]]
        g = G_BACK if far else G_ARM_N
        cv.shape(edge, self.m("wing"), 1 if far else 2, grp=g, form=1.0, bevel=2.6, cast=0.0 if far else 1.0, hi=0.9)
        for t in tips:
            cv.lock(root, ((root[0] + t[0]) * 0.5, (root[1] + t[1]) * 0.5 + 0.8), t, 1.3, 0.5, self.m("skin"), 1 if far else 2,
                    n=4, grp=g)

    def legs(self, cv: Canvas, rig: Rig, far: bool) -> None:
        b = self._body
        p = rig.pose
        g = G_LEG_F if far else G_LEG_N
        shade = 1 if far else 2
        m = self.m("skin")
        pairs = (  # (hip x on body, stride source)
            (7.0 + (2.6 if far else 0.0), p.leg_f if far else p.leg_n),
            (-7.5 + (3.0 if far else 0.0), p.leg_n if far else p.leg_f),
        )
        for i, (hx, (swing, knee)) in enumerate(pairs):
            hip = b.pt(hx, -4.5)
            if self._curl > 0.5:
                paw = (hip[0] + 4.0, max(2.0, hip[1] - 3.0))
            elif self._air:
                paw = (hip[0] + swing * 4.0 + 1.0, hip[1] - 6.0 + min(1.5, knee) * 2.0)
            else:
                paw = (hip[0] + swing * 8.0, 2.2 + max(0.0, knee - 0.15) * 3.2)
            if i:  # round haunch
                cv.ellipse(hip[0] - 0.4, hip[1] + 1.4, 6.2, 6.4, m, shade, grp=g, form=1.0, bevel=3.6, hi=0.85)
            cv.capsule(hip, paw, 4.4, 3.5, m, shade, grp=g, form=1.0, bevel=2.8, hi=0.85)
            cv.ellipse(paw[0] + 1.4, paw[1] + 0.2, 4.6, 2.6, m, shade, grp=g, form=1.0, bevel=1.8)
            if cv.scale >= 0.6:
                for dx in (1.2, 3.2, 5.0):
                    cv.dot(paw[0] + dx, paw[1] - 1.3 + 0.12 * dx, self.m("horn"), 2, r=0.75)

    def body(self, cv: Canvas, rig: Rig) -> None:
        b = self._body
        m = self.m("skin")
        sq = 1.5 * self._crouch
        for i, x in enumerate((-9.0, -4.6, -0.2)):  # spines first, so they grow out of the back
            y = 9.0 - 0.05 * x * x
            cv.poly(b.pts([(x - 2.6, y - 1.4), (x - 1.4, y + 4.4 - 0.3 * i), (x + 2.4, y - 1.4)]), self.m("fin"), 2, r=0.6,
                    grp=G_EXTRA, form=1.0, bevel=1.4)
        pts = spline([b.pt(-14.0, -1.0), b.pt(-9.0, 8.0 - sq), b.pt(0.0, 9.6 - sq), b.pt(9.5, 11.0), b.pt(14.0, 3.0),
                      b.pt(11.0, -6.5), b.pt(0.0, -9.2), b.pt(-10.0, -8.0)], closed=True, n=5)
        cv.shape(pts, m, 2, grp=G_TORSO, form=1.0, bevel=5.0, lo=-0.28, hi=0.85)
        belly = self.m("belly")
        bib = spline([b.pt(5.0, 10.0), b.pt(14.5, 6.0), b.pt(14.0, -4.0), b.pt(7.0, -9.4), b.pt(-6.0, -9.6), b.pt(-2.0, -6.0),
                      b.pt(4.5, -2.0)], closed=True, n=4)
        cv.shape(bib, belly, 2, only_grp=G_TORSO)
        for v in (4.0, 0.4, -3.2, -6.4):
            cv.tone_curve(b.pt(2.0, v - 0.8), b.pt(9.0, v - 1.6), b.pt(15.0, v + 0.6), -1, width=0.4, mats=belly)

    def skull(self, cv: Canvas, rig: Rig) -> None:
        h = rig.head
        m = self.m("skin")
        # Ear fins, behind the cheeks.
        fin = self.m("fin")
        sw = rig.sway * 0.4
        for x, s, sh in ((14.0, 1, 1), (-13.5, -1, 2)):
            tips_ = [h.pt(x + s * 11.0 - sw, 9.0), h.pt(x + s * 12.0 - sw, 2.6), h.pt(x + s * 9.0 - sw, -3.2)]
            root_a, root_b = h.pt(x - s * 1.0, 6.0), h.pt(x - s * 1.0, -4.0)
            e = quad(root_a, h.pt(x + s * 5.0, 9.0), tips_[0], 4)
            for p, q in zip(tips_, tips_[1:]):
                e += quad(p, (0.5 * (p[0] + q[0]) - s * 3.4, 0.5 * (p[1] + q[1])), q, 4)
            e += [tips_[-1], root_b]
            cv.shape(e, fin, sh, grp=G_HAT, form=1.0, bevel=1.8, hi=0.85)
            for t in tips_[:2]:
                cv.tone_curve(h.pt(x, 1.0), (0.5 * (t[0] + h.pt(x, 1.0)[0]), 0.5 * (t[1] + h.pt(x, 1.0)[1]) + 0.6), t, -1, width=0.4,
                              mats=fin, grps=G_HAT)
        pts = spline([h.pt(-15.6, 1.0), h.pt(-12.0, 11.0), h.pt(-1.0, 16.0), h.pt(11.0, 11.8), h.pt(15.6, 2.0), h.pt(15.4, -6.0),
                      h.pt(11.0, -11.2), h.pt(3.0, -12.8), h.pt(-7.0, -11.6), h.pt(-14.0, -6.6)], closed=True, n=6)
        cv.shape(pts, m, 2, grp=G_HEAD, form=1.0, bevel=5.0, cast=2.0, lo=-0.34, hi=0.80)
        muzzle = h.pt(4.6, -9.6)
        cv.ellipse(muzzle[0], muzzle[1], 8.6, 4.6, self.m("belly"), 2, rot=h.rot, only_grp=G_HEAD)
        for x, y, r in ((-9.0, 8.6, 1.3), (-6.0, 11.0, 1.0), (-11.4, 5.4, 0.9)):  # freckled scales
            c = h.pt(x, y)
            cv.tone_ellipse(c[0], c[1], r * 1.2, r, -1, mats=m, grps=G_HEAD)

    def nose(self, cv: Canvas, rig: Rig) -> None:
        for x in (3.6, 6.6):
            p = rig.head.pt(x, -6.9)
            cv.dot(p[0], p[1], self.m("skin"), 0, r=0.4)

    def mouth(self, cv: Canvas, rig: Rig, kind: str) -> None:
        kept = rig.head, rig.fx
        rig.head, rig.fx = Frame(rig.head.pt(5.0, 4.2), rig.head.rot), 0.0
        super().mouth(cv, rig, "cat" if kind in ("small", "smile") else kind)
        rig.head, rig.fx = kept
        if cv.scale >= 0.6 and kind != "sleep":
            f = rig.head
            cv.poly([f.pt(7.0, -10.2), f.pt(8.6, -10.0), f.pt(7.9, -12.0)], self.m("white"), 4, r=0.1)

    def horns(self, cv: Canvas, rig: Rig) -> None:
        h = rig.head
        horn = self.m("horn")
        for x0, s, sh in ((8.0, 1, 1), (-7.0, -1, 2)):
            tip = h.pt(x0 + s * 6.0 - 4.0, 28.0)
            a, b_ = h.pt(x0 - 3.0, 12.4), h.pt(x0 + 3.0, 12.4)
            out, in_ = (a, b_) if s < 0 else (b_, a)
            pts = quad(out, h.pt(x0 + s * 6.4, 18.0), tip, 6) + quad(tip, h.pt(x0 + s * 1.0, 19.0), in_, 6) + [in_]
            cv.shape(pts, horn, sh, grp=G_HAT, form=1.0, bevel=1.8, cast=0.8, hi=0.7)
            for v in (15.6, 18.8):
                cv.tone_curve(h.pt(x0 - 4.0, v), h.pt(x0 + s * 1.4, v - 1.2), h.pt(x0 + 5.0, v), -1, width=0.4, mats=horn, grps=G_HAT)
        # A tuft of mane between the horns.
        for dx, tx, ty, w in ((-2.6, -7.0, 21.0, 2.2), (2.6, 5.0, 21.4, 2.2), (0.0, -2.0, 24.0, 2.8)):
            cv.lock(h.pt(dx, 13.6), h.pt(dx, 19.0), h.pt(tx + rig.sway * 0.5, ty), w, 0.3, self.m("fin"), 2, n=6, grp=G_EXTRA,
                    form=1.0, bevel=1.4, lo=-0.2)

    def fire(self, cv: Canvas, rig: Rig) -> None:
        f = rig.pose.ch("fire")
        if f <= 0.05:
            return
        a = rig.head.pt(9.0, -11.6)
        ln = 12.0 + 16.0 * f
        tip = (a[0] + ln, a[1] + 1.0 + 2.0 * math.sin(f * 9.0))
        flame = self.m("flame")
        cv.lock(a, (a[0] + ln * 0.5, a[1] - 2.0), tip, 0.8, 0.5, flame, 1, n=8, belly=2.6 + 3.4 * f, grp=G_PROP)
        cv.lock(a, (a[0] + ln * 0.45, a[1] - 1.8), (tip[0] - ln * 0.14, tip[1]), 0.6, 0.4, flame, 2, n=8, belly=1.8 + 2.4 * f)
        cv.lock(a, (a[0] + ln * 0.4, a[1] - 1.4), (tip[0] - ln * 0.34, tip[1]), 0.4, 0.3, flame, 4, n=6, belly=0.9 + 1.4 * f)
        bub = self.m("bubble")
        for i, (dx, dy, r) in enumerate(((0.75, 8.0, 2.8), (1.06, -5.0, 2.1), (1.22, 6.0, 1.7))):
            wob = math.sin(f * 7.0 + i * 2.1) * 1.5
            c = (a[0] + ln * dx, a[1] + dy + wob)
            r *= 0.6 + 0.4 * f
            cv.dot(c[0], c[1], bub, 2, r=r, grp=G_PROP)
            cv.dot(c[0], c[1], bub, 1, r=r * 0.62, only=bub)
            cv.dot(c[0] + r * 0.35 * cv.light_dir, c[1] + r * 0.4, bub, 4, r=r * 0.24)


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
            soft("skin", (118, 222, 172), (62, 168, 152), shine=(222, 255, 226)),
            ramp("blush", [(244, 120, 128), (250, 146, 146), (252, 168, 160), (236, 186, 160), (196, 206, 168)]),
            ramp("iris", [(110, 34, 40), (190, 74, 38), (250, 150, 50), (255, 208, 98), (255, 246, 190)]),
            soft("belly", (255, 246, 214), (240, 208, 180)),
            soft("fin", (255, 166, 122), (232, 108, 112)),
            soft("wing", (255, 192, 140), (238, 130, 122)),
            soft("horn", (255, 246, 222), (232, 200, 186)),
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
