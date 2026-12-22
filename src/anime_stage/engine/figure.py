"""Procedural anime figure: a posable humanoid drawn from smooth shapes.

`Humanoid.solve` turns a :class:`Pose` into joint positions (forward kinematics with
ground contact); `Humanoid.draw` paints the body back-to-front onto a :class:`Canvas`.
Characters subclass it, choosing materials and overriding the hair / outfit / accessory
hooks.  All coordinates are design units: the figure stands ~97 units tall on y = 0.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

from anime_stage.engine.face import Expression, expression
from anime_stage.engine.palette import MaterialTable
from anime_stage.engine.pose import Pose
from anime_stage.engine.raster import Canvas, Point, bezier, sd_circle, sd_ellipse, smin, taper

# Part groups (separation lines are drawn between different non-zero groups).
G_NONE = 0
G_BACK = 1
G_HAIR_B = 2
G_ARM_F = 3
G_LEG_F = 4
G_LEG_N = 5
G_TORSO = 6
G_LOWER = 7
G_NECK = 8
G_HEAD = 9
G_HAIR_F = 10
G_HAT = 11
G_ARM_N = 12
G_PROP = 13
G_TAIL = 14
G_HAND = 15
G_EXTRA = 16


_EMOTIVE_BROWS = ("angry", "teary", "wide")


class Frame:
    """A local coordinate frame (origin + counter-clockwise rotation)."""

    __slots__ = ("ox", "oy", "rot", "c", "s")

    def __init__(self, origin: Point, rot: float = 0.0) -> None:
        self.ox, self.oy = origin
        self.rot = rot
        self.c, self.s = math.cos(rot), math.sin(rot)

    def pt(self, x: float, y: float) -> Point:
        return (self.ox + x * self.c - y * self.s, self.oy + x * self.s + y * self.c)

    def pts(self, pts: Sequence[Point]) -> List[Point]:
        return [self.pt(x, y) for x, y in pts]


def limb(a: Point, ang1: float, l1: float, ang2: float, l2: float) -> Tuple[Point, Point]:
    j = (a[0] + math.sin(ang1) * l1, a[1] - math.cos(ang1) * l1)
    e = (j[0] + math.sin(ang2) * l2, j[1] - math.cos(ang2) * l2)
    return j, e


def hang(anchor: Point, length: float, n: int = 6, sway: float = 0.0, bounce: float = 0.0,
         spread: float = 0.0, curl: float = 0.0, angle: float = 0.0) -> np.ndarray:
    """Polyline for a soft hanging strand: gravity, trailing sway, lift, and an end curl."""
    t = np.linspace(0.0, 1.0, n + 1, dtype=np.float32)
    x = spread * t + sway * t * t + curl * np.sin(t * math.pi) + math.sin(angle) * length * t
    y = -length * t * (math.cos(angle) if angle else 1.0) + bounce * t * t
    return np.stack([anchor[0] + x, anchor[1] + y], axis=1)


@dataclass
class Rig:
    """Solved joint positions for one pose (design units)."""

    pose: Pose
    turn: float
    far: float  # foreshortening of the far side (1 = none)
    hip: Point
    chest: Point
    u: Point  # torso up
    r: Point  # torso right (toward the far side)
    neck: Point
    head: Frame
    fx: float  # face-feature shift inside the head from turning
    sh_n: Point
    sh_f: Point
    el_n: Point
    el_f: Point
    hand_n: Point
    hand_f: Point
    hip_n: Point
    hip_f: Point
    knee_n: Point
    knee_f: Point
    ank_n: Point
    ank_f: Point
    arm_n_ang: float  # forearm direction (for held props)
    arm_f_ang: float
    shin_n_ang: float
    shin_f_ang: float
    torso: Frame
    sway: float
    bounce: float
    expr: Expression
    blink: Optional[str]


class Humanoid:
    """Base chibi-proportioned anime figure. Override hooks to make a character."""

    # ---- proportions (design units)
    head_r = 18.5
    foot_h = 3.0
    shin = 12.5
    thigh = 12.5
    torso_len = 24.5
    neck_len = 2.6
    sh_w = 9.0
    hip_w = 7.0
    arm_u = 11.0
    arm_l = 10.0
    arm_r = (3.0, 2.6, 2.2)  # shoulder, elbow, wrist radii
    leg_r = (4.5, 3.6, 2.5)  # hip, knee, ankle radii
    hand_r = 2.6
    waist_w = 5.8
    chest_w = 7.6

    # ---- look
    sleeve = "long"  # long | short | none
    lower = "skirt"  # skirt | pants | shorts | robe | none
    skirt_len = 13.0
    skirt_flare = 11.5
    eye_w = 4.7
    eye_h = 5.7
    eye_slant = 0.0  # + = sharper (outer corner up), - = droopy
    lash = "ink"
    brow = "hair"
    blush_always = False
    shoe_len = 4.6
    stocking_cover = 0.0  # 0 = none; >0 = legwear reaches this far up the thigh from the knee
    stocking_band: Optional[str] = None
    sleeve_drop = 0.0  # >0 = hanging kimono sleeves
    sleeve_trim: Optional[str] = None
    default_expression = "neutral"
    aspect = 1.25  # sprite canvas width / height
    scale = 1.0  # overall size relative to the standard figure

    def __init__(self, table: MaterialTable) -> None:
        self.table = table
        self._ids: Dict[str, int] = {}

    def m(self, name: str) -> int:
        mid = self._ids.get(name)
        if mid is None:
            mid = self._ids[name] = self.table.id_of(name)
        return mid

    # ================================================================== kinematics
    def stand_height(self) -> float:
        return self.thigh + self.shin + self.foot_h

    def solve(self, pose: Pose, expr: Optional[Expression] = None, blink: Optional[str] = None) -> Rig:
        turn = max(0.0, min(1.0, pose.turn))
        far = 1.0 - 0.30 * turn
        lean = pose.lean
        u = (math.sin(lean), math.cos(lean))
        r = (math.cos(lean), -math.sin(lean))

        jx = self.hip_w * 0.56
        hn_rel = (-jx, 0.0)
        hf_rel = (jx * far, 0.0)
        kn, an = limb(hn_rel, pose.leg_n[0], self.thigh, pose.leg_n[0] - pose.leg_n[1], self.shin)
        kf, af = limb(hf_rel, pose.leg_f[0], self.thigh, pose.leg_f[0] - pose.leg_f[1], self.shin)
        if pose.airborne:
            hip_y = self.stand_height() + pose.lift
        else:
            hip_y = max(-(min(an[1], af[1]) - self.foot_h), self.leg_r[0] + 1.6)
        hip = (pose.dx, hip_y + pose.dy)

        def off(p: Point) -> Point:
            return (p[0] + hip[0], p[1] + hip[1])

        tl = self.torso_len * (1.0 + 0.010 * pose.breath)
        chest = (hip[0] + u[0] * tl, hip[1] + u[1] * tl)
        rise = 0.45 * pose.breath
        sh_n = (chest[0] - r[0] * self.sh_w + u[0] * rise, chest[1] - r[1] * self.sh_w + u[1] * rise - 1.6)
        sh_f = (chest[0] + r[0] * self.sh_w * far + u[0] * rise,
                chest[1] + r[1] * self.sh_w * far + u[1] * rise - 1.6)
        el_n, hand_n = limb(sh_n, pose.arm_n[0], self.arm_u, pose.arm_n[0] + pose.arm_n[1], self.arm_l)
        el_f, hand_f = limb(sh_f, pose.arm_f[0], self.arm_u, pose.arm_f[0] + pose.arm_f[1], self.arm_l)

        neck = (chest[0] + u[0] * 1.2 + 0.8 * turn, chest[1] + u[1] * 1.2)
        tilt = pose.head_tilt + lean * 0.35
        hx = neck[0] + math.sin(tilt) * (self.neck_len + self.head_r - 1.0) + pose.head_dx
        hy = neck[1] + math.cos(tilt) * (self.neck_len + self.head_r - 1.0) + pose.head_dy
        head = Frame((hx, hy), -tilt)

        return Rig(
            pose=pose, turn=turn, far=far, hip=hip, chest=chest, u=u, r=r, neck=neck, head=head,
            fx=5.2 * turn, sh_n=sh_n, sh_f=sh_f, el_n=el_n, el_f=el_f, hand_n=hand_n, hand_f=hand_f,
            hip_n=off(hn_rel), hip_f=off(hf_rel), knee_n=off(kn), knee_f=off(kf), ank_n=off(an), ank_f=off(af),
            arm_n_ang=pose.arm_n[0] + pose.arm_n[1], arm_f_ang=pose.arm_f[0] + pose.arm_f[1],
            shin_n_ang=pose.leg_n[0] - pose.leg_n[1], shin_f_ang=pose.leg_f[0] - pose.leg_f[1],
            torso=Frame(hip, -lean), sway=pose.sway, bounce=pose.bounce,
            expr=expr or expression(pose.expression or self.default_expression), blink=blink,
        )

    # ================================================================== draw order
    def draw(self, cv: Canvas, rig: Rig) -> None:
        self.back(cv, rig)
        self.hair_back(cv, rig)
        if not rig.pose.arm_f_front:
            self.arm(cv, rig, far=True)
        self.leg(cv, rig, far=True)
        self.leg(cv, rig, far=False)
        self.torso(cv, rig)
        self.lower_garment(cv, rig)
        self.outfit(cv, rig)
        self.neck(cv, rig)
        self.head(cv, rig)
        self.face(cv, rig)
        emotive = rig.expr.eyes in _EMOTIVE_BROWS
        if not emotive:
            self.brows(cv, rig)  # relaxed brows sit under the fringe
        self.hair_front(cv, rig)
        if emotive:
            self.brows(cv, rig)  # strong emotions read through the hair, anime-style
        self.headwear(cv, rig)
        if rig.pose.arm_f_front:
            self.arm(cv, rig, far=True)
        if rig.pose.arm_n_front:
            self.arm(cv, rig, far=False)
        self.front(cv, rig)
        self.face_fx(cv, rig)

    # ---- hooks -------------------------------------------------------------
    def back(self, cv: Canvas, rig: Rig) -> None:
        """Things behind the whole figure (wings, tails, capes)."""

    def hair_back(self, cv: Canvas, rig: Rig) -> None:
        self.back_hair_long(cv, rig, length=30.0)

    def hair_front(self, cv: Canvas, rig: Rig) -> None:
        self.hair_cap(cv, rig)
        self.bangs(cv, rig)
        self.side_locks(cv, rig)
        self.hair_shine(cv, rig)

    def outfit(self, cv: Canvas, rig: Rig) -> None:
        """Collars, belts, ribbons, patterns over the torso."""

    def headwear(self, cv: Canvas, rig: Rig) -> None:
        """Hats, ears, horns."""

    def front(self, cv: Canvas, rig: Rig) -> None:
        """Things in front of everything."""

    def held(self, cv: Canvas, rig: Rig, name: str, hand: Point, ang: float, far: bool) -> None:
        """Draw a held prop `name` at `hand`; `ang` is the forearm direction."""

    # ================================================================== body
    def leg_materials(self, far: bool) -> Tuple[str, str, str]:
        """(thigh, shin, shoe) material names."""
        if self.lower == "pants":
            return ("bottom", "bottom", "shoe")
        return ("skin", "legwear", "shoe")

    def leg(self, cv: Canvas, rig: Rig, far: bool) -> None:
        hipj, knee, ank = (rig.hip_f, rig.knee_f, rig.ank_f) if far else (rig.hip_n, rig.knee_n, rig.ank_n)
        ang = rig.shin_f_ang if far else rig.shin_n_ang
        g = G_LEG_F if far else G_LEG_N
        thigh_m, shin_m, shoe_m = self.leg_materials(far)
        r0, r1, r2 = self.leg_r
        base = 1 if far else 2  # the far leg sits in the body's own shadow
        cv.capsule(hipj, knee, r0, r1, self.m(thigh_m), base, grp=g, form=1.0, bevel=r0 * 0.9)
        cv.capsule(knee, ank, r1, r2, self.m(shin_m), base, grp=g, form=1.0, bevel=r1 * 0.9)
        self.leg_detail(cv, rig, far, hipj, knee, ank)
        self.shoe(cv, rig, far, ank, ang, shoe_m, g, base)

    def leg_detail(self, cv: Canvas, rig: Rig, far: bool, hipj: Point, knee: Point, ank: Point) -> None:
        """Stocking tops, boot cuffs, knee guards."""
        if self.stocking_cover > 0.0:
            self.stocking(cv, far, hipj, knee, self.stocking_cover, band=self.stocking_band)

    def shoe(self, cv: Canvas, rig: Rig, far: bool, ank: Point, ang: float, mat: str, g: int,
             base: int) -> None:
        fwd = 0.5 + 2.4 * rig.turn
        pitch = -0.55 if rig.pose.airborne else max(-0.9, min(0.3, -ang * 0.45))
        c, s = math.cos(pitch), math.sin(pitch)
        cx = ank[0] + fwd * c
        cy = ank[1] - self.foot_h * 0.42 + fwd * s
        cv.ellipse(cx, cy, self.shoe_len, self.foot_h * 0.86, self.m(mat), base, rot=pitch, grp=g,
                   form=1.0, bevel=2.0)

    def torso_profile(self) -> List[Tuple[float, float]]:
        """Half-widths up the torso axis: (half_width, height above the hip line)."""
        return [
            (self.hip_w - 1.6, -2.4),
            (self.hip_w, 1.5),
            (self.waist_w + 0.3, 8.0),
            (self.waist_w, 11.5),
            (self.chest_w, 18.0),
            (self.sh_w - 0.6, 22.0),
            (self.sh_w - 2.8, 24.6),
            (2.6, 25.6),
        ]

    def torso_poly(self, rig: Rig, grow: float = 0.0, top: float = 99.0, bottom: float = -99.0) -> List[Point]:
        prof = [(w, v) for w, v in self.torso_profile() if bottom <= v <= top]
        left = [(-(w + grow), v) for w, v in prof]
        right = [((w + grow) * rig.far, v) for w, v in reversed(prof)]
        return rig.torso.pts(left + right)

    def torso(self, cv: Canvas, rig: Rig) -> None:
        cv.poly(self.torso_poly(rig), self.m("top"), 2, r=1.0, grp=G_TORSO, form=0.9, bevel=5.0, cast=1.2)

    def lower_garment(self, cv: Canvas, rig: Rig) -> None:
        if self.lower == "skirt":
            self.skirt(cv, rig, self.skirt_len, self.skirt_flare)
        elif self.lower in ("pants", "shorts"):
            pts = self.torso_poly(rig, grow=0.3, top=7.0)
            cv.poly(pts, self.m("bottom"), 2, r=1.0, grp=G_LOWER, form=0.8, bevel=4.0)

    def skirt(self, cv: Canvas, rig: Rig, length: float, flare: float, mat: str = "bottom",
              pleats: int = 4, waist_v: float = 8.5, shade: int = 2) -> None:
        """A flared skirt hanging from the waist, swinging with the legs and sway."""
        t = rig.torso
        wl = t.pt(-(self.waist_w + 1.2), waist_v)
        wr = t.pt((self.waist_w + 1.2) * rig.far, waist_v)
        legs_x = 0.5 * (rig.knee_n[0] + rig.knee_f[0])
        cx = 0.5 * (wl[0] + wr[0])
        hem_x = cx + (legs_x - cx) * 0.55 + rig.sway * 0.45
        hem_y = max(1.5, min(wl[1], wr[1]) - length + abs(rig.bounce) * 0.25)
        spread = flare + 0.9 * abs(rig.knee_n[0] - rig.knee_f[0]) * 0.35
        hl = (hem_x - spread, hem_y)
        hr = (hem_x + spread * (0.86 + 0.14 * rig.far), hem_y)
        n = 6
        hem: List[Point] = []
        for i in range(n + 1):
            k = i / n
            wob = 0.9 if i % 2 else -0.4
            hem.append((hl[0] + (hr[0] - hl[0]) * k, hem_y + wob + 1.4 * math.sin(k * math.pi)))
        pts = [wl, (hl[0] + 1.2, hem_y + length * 0.45)] + hem + [(hr[0] - 1.2, hem_y + length * 0.45), wr]
        m = self.m(mat)
        cv.poly(pts, m, shade, r=0.8, grp=G_LOWER, form=0.9, bevel=4.5, cast=1.6)
        for i in range(1, pleats + 1):
            k = i / (pleats + 1)
            top = (wl[0] + (wr[0] - wl[0]) * k, wl[1] - 0.5)
            bot = (hl[0] + (hr[0] - hl[0]) * k, hem_y + 0.5)
            mid = ((top[0] + bot[0]) * 0.5 + (k - 0.5) * 1.2, (top[1] + bot[1]) * 0.5)
            cv.tone_curve(top, mid, bot, -1, width=0.0, mats=m, grps=G_LOWER)

    def arm_materials(self, far: bool) -> Tuple[str, str]:
        if self.sleeve == "long":
            return ("sleeve", "sleeve")
        if self.sleeve == "short":
            return ("sleeve", "skin")
        return ("skin", "skin")

    def arm(self, cv: Canvas, rig: Rig, far: bool) -> None:
        sh, el, hand = (rig.sh_f, rig.el_f, rig.hand_f) if far else (rig.sh_n, rig.el_n, rig.hand_n)
        ang = rig.arm_f_ang if far else rig.arm_n_ang
        front = rig.pose.arm_f_front if far else rig.pose.arm_n_front
        g = G_ARM_F if far else G_ARM_N
        up_m, lo_m = self.arm_materials(far)
        r0, r1, r2 = self.arm_r
        base = 2 if front else 1
        cast = 1.4 if front else 0.0
        prop = rig.pose.prop_f if far else rig.pose.prop_n
        if prop and not front:
            self.held(cv, rig, prop, hand, ang, far)
        cv.capsule(sh, el, r0, r1, self.m(up_m), base, grp=g, form=1.0, bevel=r0 * 0.9, cast=cast)
        cv.capsule(el, hand, r1, r2, self.m(lo_m), base, grp=g, form=1.0, bevel=r1 * 0.9, cast=cast)
        self.arm_detail(cv, rig, far, sh, el, hand, base)
        cv.ellipse(hand[0], hand[1], self.hand_r, self.hand_r, self.m("skin"), base, grp=G_HAND if front else g,
                   form=0.8, bevel=1.8, cast=cast * 0.6)
        if prop and front:
            self.held(cv, rig, prop, hand, ang, far)

    def arm_detail(self, cv: Canvas, rig: Rig, far: bool, sh: Point, el: Point, hand: Point,
                   base: int) -> None:
        """Cuffs, wide sleeves, bracers."""
        if self.sleeve_drop > 0.0:
            front = rig.pose.arm_f_front if far else rig.pose.arm_n_front
            self.wide_sleeve(cv, rig, el, hand, "sleeve", self.sleeve_drop, base,
                             G_ARM_F if far else G_ARM_N, self.sleeve_trim if front else None)

    def neck(self, cv: Canvas, rig: Rig) -> None:
        top = rig.head.pt(rig.fx * 0.15, -self.head_r + 3.0)
        cv.capsule(rig.neck, top, 2.6, 2.5, self.m("skin"), 1, grp=G_NECK)

    # ================================================================== head & face
    def head(self, cv: Canvas, rig: Rig) -> None:
        h = rig.head
        R = self.head_r
        reg = cv.region(h.ox - R - 3, h.oy - R - 3, h.ox + R + 3, h.oy + R + 4)
        if reg is None:
            return
        c = h.pt(0.0, 2.0)
        j = h.pt(rig.turn * 1.6, -8.2)
        d = smin(
            sd_circle(reg.X, reg.Y, c[0], c[1], R),
            sd_ellipse(reg.X, reg.Y, j[0], j[1], 13.6, 10.6, h.rot),
            6.0,
        )
        cv.paint(reg, d, self.m("skin"), 2, grp=G_HEAD, form=0.9, bevel=4.2, cast=2.0, lo=-0.42, hi=2.0)

    def eye_centres(self, rig: Rig) -> Tuple[Tuple[float, float, float], Tuple[float, float, float]]:
        """((x, y, half_width) near, (...) far) in head space."""
        y = -3.6
        wn = self.eye_w
        wf = self.eye_w * (1.0 - 0.34 * rig.turn)
        return (rig.fx - 8.2, y, wn), (rig.fx + 8.2 - 1.4 * rig.turn, y, wf)

    def face(self, cv: Canvas, rig: Rig) -> None:
        ex = rig.expr
        eyes = rig.blink if (rig.blink and ex.blinks) else ex.eyes
        if rig.blink and ex.blinks and ex.eyes not in ("open", "focused", "wide", "star"):
            eyes = "closed"
        near, far = self.eye_centres(rig)
        if ex.cheek == "blush" or self.blush_always:
            self.blush(cv, rig, near, far, strong=ex.cheek == "blush")
        if eyes == "wink":
            self.eye(cv, rig, near, "happy", outer=-1)
            self.eye(cv, rig, far, "open", outer=1)
        else:
            self.eye(cv, rig, near, eyes, outer=-1)
            self.eye(cv, rig, far, eyes, outer=1)
        self.nose(cv, rig)
        self.mouth(cv, rig, ex.mouth)

    def blush(self, cv: Canvas, rig: Rig, near: Tuple[float, float, float], far: Tuple[float, float, float],
              strong: bool) -> None:
        h = rig.head
        skin = self.m("skin")
        for (x, y, w), side in ((near, -1), (far, 1)):
            c = h.pt(x + side * 1.2, y - self.eye_h - 2.2)
            rx = (3.4 if strong else 2.8) * (w / self.eye_w)
            cv.ellipse(c[0], c[1], rx, 1.6 if strong else 1.3, self.m("blush"), 3 if not strong else 2,
                       rot=h.rot, only=skin, only_grp=G_HEAD)

    def eye(self, cv: Canvas, rig: Rig, e: Tuple[float, float, float], state: str, outer: int) -> None:
        """One anime eye. `outer` is -1/+1: which side the outer corner is on."""
        h = rig.head
        x, y, w = e
        hh = self.eye_h
        lash = self.m(self.lash)
        iris = self.m("iris")
        white = self.m("white")
        skin = self.m("skin")
        sl = self.eye_slant * outer
        lw = 1.5 * min(1.0, 0.35 + 0.65 * w / self.eye_w)  # lash weight; lighter on the turned-away eye

        def P(px: float, py: float) -> Point:
            return h.pt(x + px, y + py + sl * px * 0.5)

        if cv.scale < 0.40:  # tiny sprites: a readable two-tone eye
            cv.capsule(P(0, hh * 0.55), P(0, -hh * 0.55), w * 0.62, w * 0.62, iris, 1, only=skin)
            if state in ("closed", "happy", "sleepy"):
                cv.capsule(P(-w * 0.8, 0), P(w * 0.8, 0), 0.4, 0.4, lash, 1)
                cv.capsule(P(0, hh * 0.6), P(0, 0.9), w * 0.7, w * 0.7, skin, 2, only=iris)
                cv.capsule(P(0, -hh * 0.6), P(0, -0.9), w * 0.7, w * 0.7, skin, 2, only=iris)
            else:
                cv.capsule(P(-w * 0.7, hh * 0.62), P(w * 0.7, hh * 0.62), 0.4, 0.4, lash, 1)
                cv.dot(*P(-0.4 * w * cv.light_dir * -1, hh * 0.1), white, 4, r=0.3)
            return

        if state in ("closed", "asleep"):
            cv.curve(P(-w, 0.4), P(0, -2.6), P(w, 0.4), lash, 1, width=lw * 0.9)
            cv.stroke([P(outer * w, 0.4), P(outer * (w + 1.3), 1.4)], lash, 1, width=lw * 0.6)
            return
        if state == "happy":
            cv.curve(P(-w, -1.6), P(0, 4.4), P(w, -1.6), lash, 1, width=lw)
            return

        open_k = {"half": 0.62, "sleepy": 0.5, "focused": 0.7, "angry": 0.86, "wide": 1.12}.get(state, 1.0)
        iris_k = 0.78 if state == "wide" else 1.0
        top = hh * (2.0 * open_k - 1.0)  # lid height: +hh fully open .. 0 half closed
        c0 = P(0, 0)

        # Sclera, clipped under the upper lid.
        reg = cv.region(c0[0] - w - 2, c0[1] - hh - 2, c0[0] + w + 2, c0[1] + hh + 2)
        if reg is None:
            return
        d_white = sd_ellipse(reg.X, reg.Y, c0[0], c0[1], w, hh * 0.97, h.rot)
        lid_c = P(0, top - hh * 1.9)
        d_lid = sd_ellipse(reg.X, reg.Y, lid_c[0], lid_c[1], w * 1.9, hh * 1.9, h.rot)
        d_open = np.maximum(d_white, d_lid)
        cv.paint(reg, d_open, white, 3, only=skin)
        # Lid shadow falling on the white.
        sh_c = P(0, top - hh * 1.9 - 1.5)
        cv.shade(reg, np.maximum(d_open, -sd_ellipse(reg.X, reg.Y, sh_c[0], sh_c[1], w * 1.9, hh * 1.9, h.rot)),
                 set_to=2, mats=white)

        # Iris: darker under the lid, glowing toward the bottom.
        look = rig.pose.look
        ic = P(look * 0.9 + 0.25 * outer * -1 * 0.0, -0.35)
        irx, iry = w * 0.80 * iris_k, hh * 0.93 * iris_k
        d_iris = np.maximum(sd_ellipse(reg.X, reg.Y, ic[0], ic[1], irx, iry, h.rot), d_open)
        cv.paint(reg, d_iris, iris, 2)
        up = P(look * 0.9, 0.9 + iry)
        cv.shade(reg, np.maximum(d_iris, sd_ellipse(reg.X, reg.Y, up[0], up[1], irx * 1.7, iry * 1.05, h.rot)),
                 set_to=1, mats=iris)
        pc = P(look * 0.9, 0.3)
        cv.shade(reg, np.maximum(d_iris, sd_ellipse(reg.X, reg.Y, pc[0], pc[1], irx * 0.42, iry * 0.46, h.rot)),
                 set_to=0, mats=iris)
        lo = P(look * 0.9, -iry * 0.66)
        cv.shade(reg, np.maximum(d_iris, sd_ellipse(reg.X, reg.Y, lo[0], lo[1], irx * 0.78, iry * 0.34, h.rot)),
                 set_to=4 if state == "star" else 3, mats=iris)

        # Upper lash line with an outer flick; thin lower lid.
        lash_y = top
        inner, out_ = -outer * w, outer * w
        drop = 2.6 if state != "angry" else 0.8
        rise = 0.0 if state != "angry" else -2.4
        cv.lock(P(inner * 1.02, lash_y - drop * 0.9 + rise), P(0, lash_y + 1.5), P(out_ * 1.12, lash_y - drop),
                lw * 0.42, lw * 0.62, lash, 1, n=6, belly=lw * 0.16)
        cv.stroke([P(out_ * 1.12, lash_y - drop), P(out_ * 1.02, lash_y - drop - 1.5 * lw)], lash, 1, width=lw * 0.5)

        # Catchlights on the lit side.
        if state != "focused":
            ld = cv.light_dir
            big = 1.35 if state != "star" else 1.8
            cv.dot(*P(ld * irx * 0.38 + look * 0.9, iry * 0.42), white, 4, r=cv.thin(big, 0.62))
            if cv.scale >= 0.6:
                cv.dot(*P(-ld * irx * 0.40 + look * 0.9, -iry * 0.30), white, 4, r=0.62)
        if state == "teary":
            tc = P(out_ * 0.7, -hh - 0.6)
            cv.ellipse(tc[0], tc[1], 1.3, 1.7, self.m("tear"), 3)

    def brows(self, cv: Canvas, rig: Rig) -> None:
        ex = rig.expr
        if cv.scale < 0.55 and ex.eyes not in ("angry", "teary"):
            return
        h = rig.head
        near, far = self.eye_centres(rig)
        m = self.m(self.brow)
        mood = {"angry": -2.4, "teary": 1.8, "wide": 0.6, "sleepy": 0.9, "half": -0.5}.get(ex.eyes, 0.0)
        lift = 1.6 if ex.eyes == "wide" else 0.0
        for (x, y, w), outer in ((near, -1), (far, 1)):
            by = y + self.eye_h + 3.4 + lift
            inner = h.pt(x - outer * w * 0.75, by + mood * 0.6)
            mid = h.pt(x, by + 0.9)
            out_ = h.pt(x + outer * w * 0.95, by - mood * 0.6 - 0.4)
            cv.curve(inner, mid, out_, m, 0, width=0.0)

    def nose(self, cv: Canvas, rig: Rig) -> None:
        if cv.scale < 0.6:
            return
        p = rig.head.pt(rig.fx + 2.4 * rig.turn + 0.4, -9.4)
        cv.dot(p[0], p[1], self.m("skin"), 1, r=0.0, only=self.m("skin"))

    def mouth(self, cv: Canvas, rig: Rig, kind: str) -> None:
        h = rig.head
        mx, my = rig.fx + 1.0 * rig.turn, -13.4
        dark = self.m("mouth")
        skin = self.m("skin")
        small = cv.scale < 0.45

        def P(px: float, py: float) -> Point:
            return h.pt(mx + px, my + py)

        if kind in ("open", "sing", "sleep", "o"):
            rx, ry = {"open": (2.3, 2.1), "sing": (2.3, 2.4), "sleep": (1.2, 1.2), "o": (1.4, 1.6)}[kind]
            c = P(0, -0.3)
            cv.ellipse(c[0], c[1], cv.thin(rx, 0.8), cv.thin(ry, 0.8), dark, 1, rot=h.rot, only=skin)
            if not small and kind in ("open", "sing"):
                t = P(0, -1.3)
                cv.ellipse(t[0], t[1], rx * 0.7, ry * 0.5, dark, 3, rot=h.rot, only=dark)
        elif kind == "grin":
            pts = [P(-3.0, 0.7), P(3.0, 0.7), P(2.0, -1.6), P(0, -2.4), P(-2.0, -1.6)]
            cv.poly(pts, dark, 1, r=0.4, only=skin)
            if not small:
                cv.poly([P(-2.4, 0.9), P(2.4, 0.9), P(2.2, 0.0), P(-2.2, 0.0)], self.m("white"), 4, only=dark)
        elif kind == "cat":
            cv.curve(P(-2.6, 0.5), P(-1.3, -1.6), P(0, 0.3), dark, 1, width=0.0, only=skin)
            cv.curve(P(0, 0.3), P(1.3, -1.6), P(2.6, 0.5), dark, 1, width=0.0, only=skin)
        elif kind == "flat":
            cv.stroke([P(-1.6, 0), P(1.6, 0)], dark, 1, width=0.0, only=skin)
        elif kind == "frown":
            cv.curve(P(-2.0, -0.9), P(0, 0.9), P(2.0, -0.9), dark, 1, width=0.0, only=skin)
        elif kind == "smile":
            cv.curve(P(-2.6, 0.6), P(0, -1.9), P(2.6, 0.6), dark, 1, width=0.0, only=skin)
        else:  # small
            cv.curve(P(-1.4, 0.2), P(0, -0.9), P(1.4, 0.2), dark, 1, width=0.0, only=skin)

    def face_fx(self, cv: Canvas, rig: Rig) -> None:
        fx = rig.expr.fx
        if not fx:
            return
        h = rig.head
        if fx == "sparkle":
            c = h.pt(rig.fx + 17.0, 14.0)
            self.sparkle(cv, c, 3.2)
        elif fx == "sweat":
            c = h.pt(rig.fx + 15.5, 8.0)
            cv.lock((c[0], c[1] + 3.0), (c[0] + 0.4, c[1]), (c[0], c[1] - 2.0), 0.4, 1.7, self.m("tear"), 3, n=4)
        elif fx == "anger":
            c = h.pt(rig.fx + 13.0, 13.0)
            m = self.m("anger")
            for a in (0.4, 0.4 + math.pi / 2, 0.4 + math.pi, 0.4 + 1.5 * math.pi):
                p0 = (c[0] + math.cos(a) * 1.2, c[1] + math.sin(a) * 1.2)
                p1 = (c[0] + math.cos(a + 0.5) * 3.4, c[1] + math.sin(a + 0.5) * 3.4)
                cv.stroke([p0, p1], m, 2, width=0.9)

    def sparkle(self, cv: Canvas, c: Point, r: float, mat: str = "glow", shade: int = 3) -> None:
        """Four-point star."""
        m = self.m(mat)
        k = 0.22
        pts = [
            (c[0], c[1] + r), (c[0] + r * k, c[1] + r * k), (c[0] + r, c[1]), (c[0] + r * k, c[1] - r * k),
            (c[0], c[1] - r), (c[0] - r * k, c[1] - r * k), (c[0] - r, c[1]), (c[0] - r * k, c[1] + r * k),
        ]
        cv.poly(pts, m, shade, r=cv.thin(0.0, 0.3))

    # ================================================================== hair toolkit
    @staticmethod
    def strand(cv: Canvas) -> float:
        """Bevel that gives each lock a clean ~2px shadowed edge at any sprite size."""
        return max(1.7, 2.3 * cv.px)

    def hair_cap(self, cv: Canvas, rig: Rig, extra: float = 1.7, open_rx: float = 15.6, open_ry: float = 17.0,
                 open_y: float = -7.4, mat: str = "hair", back: float = 1.0) -> None:
        """Hair covering the skull, with an opening for the face."""
        h = rig.head
        R = self.head_r + extra
        reg = cv.region(h.ox - R - 3, h.oy - R - 3, h.ox + R + 3, h.oy + R + 5)
        if reg is None:
            return
        c = h.pt(-back * rig.turn, 2.4)
        o = h.pt(rig.fx * 1.05, open_y)
        d = np.maximum(
            sd_ellipse(reg.X, reg.Y, c[0], c[1], R + 0.4 * rig.turn, R, h.rot),
            -sd_ellipse(reg.X, reg.Y, o[0], o[1], open_rx, open_ry, h.rot),
        )
        cv.paint(reg, d, self.m(mat), 2, grp=G_HAIR_F, form=1.0, bevel=6.0, cast=1.6, lo=-0.38, hi=9.0)

    bang_locks: Sequence[Tuple[float, float, float, float]] = (
        # (root_x, tip_x, tip_y, width) relative to the face centre, head space
        (-10.0, -15.2, -6.0, 5.6),
        (9.5, 14.8, -5.5, 5.4),
        (-6.0, -9.0, 0.4, 6.0),
        (5.5, 8.6, 1.0, 5.8),
        (-0.5, -1.6, 2.4, 6.4),
    )

    def bangs(self, cv: Canvas, rig: Rig, locks: Optional[Sequence[Tuple[float, float, float, float]]] = None,
              mat: str = "hair", root_y: float = 14.5) -> None:
        h = rig.head
        m = self.m(mat)
        sw = rig.sway * 0.18
        # Paint away from the light so every lock keeps its shadowed edge on top of its neighbour.
        ordered = sorted(locks if locks is not None else self.bang_locks, key=lambda b: b[1] * cv.light_dir)
        for rx, tx, ty, w in ordered:
            cx0 = rig.fx * 0.75
            root = h.pt(cx0 + rx * 0.82, root_y - abs(rx) * 0.30)
            tip = h.pt(rig.fx + tx + sw, ty)
            ctrl = h.pt(rig.fx * 0.9 + (rx + tx) * 0.5 + (1.6 if tx > rx else -1.6), (root_y + ty) * 0.5 + 1.0)
            cv.lock(root, ctrl, tip, w, 0.4, m, 2, n=7, belly=1.0, grp=G_HAIR_F, form=1.0,
                    bevel=self.strand(cv), cast=1.5, lo=-0.2, hi=9.0)

    def side_locks(self, cv: Canvas, rig: Rig, length: float = 19.0, width: float = 3.6, mat: str = "hair",
                   near: bool = True, far: bool = True, curl: float = 1.2) -> None:
        """Locks framing the face on each side, hanging past the cheeks."""
        h = rig.head
        m = self.m(mat)
        for on, side in ((near, -1), (far, 1)):
            if not on:
                continue
            x = rig.fx * 1.05 + side * (15.0 if side < 0 else 14.2 - 1.2 * rig.turn)
            root = h.pt(x - side * 1.0, 6.0)
            pts = hang(root, length, n=6, sway=rig.sway * 0.55, bounce=rig.bounce * 0.5, curl=side * curl)
            cv.ribbon(pts, np.maximum(taper(width, 0.6, 6, belly=0.8), 0.05), m, 2, grp=G_HAIR_F, form=1.0,
                      bevel=self.strand(cv), cast=1.3, lo=-0.2, hi=9.0)

    def back_hair_long(self, cv: Canvas, rig: Rig, length: float = 30.0, width: float = 21.0, n: int = 7,
                       mat: str = "hair", lock_w: float = 6.4, flare: float = 1.0) -> None:
        """A curtain of long locks behind the head and shoulders."""
        h = rig.head
        m = self.m(mat)
        jit = (0.0, -2.5, 1.2, -1.0, 1.8, -2.2, 0.6, -1.4, 1.0)
        order = sorted(range(n), key=lambda i: -abs(i - (n - 1) / 2.0))  # outer locks first
        for i in order:
            k = (i / (n - 1)) * 2.0 - 1.0 if n > 1 else 0.0  # -1 .. 1 across the head
            root = h.pt(k * width * 0.55 - rig.turn * 1.5, 6.0)
            ln = length + jit[i % len(jit)] - abs(k) * 2.0
            pts = hang(
                root, ln, n=7,
                sway=rig.sway * (0.9 + 0.35 * abs(k)) + k * 1.5 * flare,
                bounce=rig.bounce * 0.7,
                spread=k * width * 0.42 * flare,
                curl=k * 1.4,
            )
            cv.ribbon(pts, np.maximum(taper(lock_w, 0.9, 7, belly=1.4), 0.05), m, 1 if abs(k) < 0.5 else 2,
                      grp=G_HAIR_B, form=1.0, bevel=self.strand(cv), lo=-0.2, hi=9.0)

    def back_hair_short(self, cv: Canvas, rig: Rig, mat: str = "hair", drop: float = 7.0, extra: float = 2.4) -> None:
        """Short hair mass behind the head (nape)."""
        h = rig.head
        c = h.pt(-rig.turn * 2.0, 0.5 - drop * 0.3)
        cv.ellipse(c[0], c[1], self.head_r + extra, self.head_r + extra * 0.4 + drop * 0.3, self.m(mat), 1,
                   rot=h.rot, grp=G_HAIR_B, form=0.9, bevel=5.0)

    def hair_shine(self, cv: Canvas, rig: Rig, mat: str = "hair", y: float = 11.4, span: float = 0.78,
                   delta: int = 1) -> None:
        """The classic 'angel ring' highlight band across the crown."""
        if cv.scale < 0.42:
            return
        h = rig.head
        m = self.m(mat)
        R = self.head_r + 0.6
        ld = cv.light_dir
        a0 = math.pi / 2 - ld * 0.25 - span
        a1 = math.pi / 2 - ld * 0.25 + span
        n = 9
        pts = []
        for i in range(n + 1):
            a = a0 + (a1 - a0) * i / n
            zig = 0.9 if i % 2 else -0.5
            pts.append(h.pt(-rig.turn + math.cos(a) * R * 0.86, 2.4 + (y - 2.4) * math.sin(a) + zig))
        arr = np.asarray(pts, dtype=np.float32)
        cv.tone_ribbon(arr, np.full(len(arr), cv.thin(1.4), dtype=np.float32), delta, mats=m, grps=G_HAIR_F)

    def tail_lock(self, cv: Canvas, rig: Rig, anchor: Point, length: float, w0: float, w1: float = 0.8,
                  angle: float = 0.0, curl: float = 0.0, mat: str = "hair", grp: int = G_HAIR_B, shade: int = 2,
                  sway_k: float = 1.2, belly: float = 1.6, n: int = 8) -> np.ndarray:
        """A thick swinging lock (twin tail, ponytail, scarf end). Returns its polyline."""
        pts = hang(anchor, length, n=n, sway=rig.sway * sway_k, bounce=rig.bounce, curl=curl, angle=angle)
        cv.ribbon(pts, np.maximum(taper(w0, w1, n, belly=belly), 0.05), self.m(mat), shade, grp=grp, form=1.0,
                  bevel=max(self.strand(cv), w0 * 0.42), lo=-0.2, hi=9.0)
        return pts

    # ================================================================== accessory toolkit
    def animal_ears(self, cv: Canvas, rig: Rig, mat: str, inner: str, height: float = 11.5, width: float = 10.5,
                    spread: float = 10.5, twitch: float = 0.0, splay: float = 0.18) -> None:
        """Upright triangular ears (fox, cat) on top of the head."""
        h = rig.head
        R = self.head_r
        for side in (-1, 1):
            k = 1.0 if side < 0 else rig.far
            bx = side * spread * k - rig.turn * 1.2
            by = R - 3.5 - abs(bx) * 0.12
            tw = twitch if side > 0 else -twitch * 0.5
            apex = h.pt(bx + side * (splay * height) + tw * 2.0, by + height - abs(tw) * 1.5)
            a = h.pt(bx - width * 0.5 * k, by)
            b = h.pt(bx + width * 0.5 * k, by - 1.2 * side * 0.0)
            cv.poly([a, apex, b], self.m(mat), 2, r=1.3, grp=G_HAT, form=1.0, bevel=2.4, cast=1.0)
            ia = h.pt(bx - width * 0.24 * k, by + 1.4)
            ib = h.pt(bx + width * 0.24 * k, by + 1.4)
            iapex = h.pt(bx + side * (splay * height) * 0.8 + tw * 1.6, by + height * 0.68 - abs(tw))
            cv.poly([ia, iapex, ib], self.m(inner), 2, r=0.3, only=self.m(mat))

    def fluffy_tail(self, cv: Canvas, rig: Rig, mat: str, tip: str, length: float = 27.0, fat: float = 6.2,
                    wag: float = 0.0, rise: float = 0.62, grp: int = G_TAIL) -> None:
        """A big brush tail curling up behind the hips; the last third is tipped."""
        a = rig.torso.pt(-3.0, 3.5)
        sw = rig.sway * 0.9 + wag
        p1 = (a[0] - length * 0.62, a[1] - 2.5)
        p2 = (a[0] - length * 0.70 + sw, a[1] + length * rise + rig.bounce * 0.6)
        pts = bezier(a, p1, p2, 9)
        radii = np.maximum(taper(2.8, 2.2, 9, belly=fat), 0.05)
        m = self.m(mat)
        cv.ribbon(pts, radii, m, 2, grp=grp, form=1.0, bevel=fat * 0.7, lo=-0.3, hi=0.75)
        cv.ribbon(pts[7:], radii[7:] * 1.02, self.m(tip), 2, grp=grp, form=1.0, bevel=fat * 0.6, lo=-0.3, hi=0.8)

    def cape(self, cv: Canvas, rig: Rig, mat: str, length: float = 40.0, width: float = 14.0, shade: int = 1,
             flutter: float = 1.0) -> None:
        """A cloak hanging from the shoulders behind the body."""
        top_l = (rig.sh_n[0] - 1.5, rig.sh_n[1] + 2.0)
        top_r = (rig.sh_f[0] + 1.5, rig.sh_f[1] + 2.0)
        sw = rig.sway * flutter
        yb = max(2.0, top_l[1] - length) + abs(rig.bounce) * 0.4
        xl = rig.hip[0] - width + sw * 1.1
        xr = rig.hip[0] + width * rig.far + sw * 0.7
        hem: List[Point] = []
        n = 6
        for i in range(n + 1):
            k = i / n
            hem.append((xr + (xl - xr) * k, yb + (1.6 if i % 2 else -0.6)))
        mid_l = (top_l[0] - 2.5 + sw * 0.5, (top_l[1] + yb) * 0.5)
        mid_r = (top_r[0] + 2.0 + sw * 0.4, (top_r[1] + yb) * 0.5)
        m = self.m(mat)
        cv.poly([top_l, top_r, mid_r] + hem + [mid_l], m, shade, r=1.0, grp=G_BACK, form=1.0, bevel=5.0)
        for k in (0.3, 0.55, 0.78):
            top = (top_l[0] + (top_r[0] - top_l[0]) * k, top_l[1] - 6.0)
            bot = (xl + (xr - xl) * k, yb + 1.0)
            cv.tone_curve(top, ((top[0] + bot[0]) * 0.5 + sw * 0.3, (top[1] + bot[1]) * 0.5), bot, -1,
                          mats=m, grps=G_BACK)

    def scarf_wrap(self, cv: Canvas, rig: Rig, mat: str, r: float = 3.1) -> None:
        """The loop of a scarf around the neck (draw from `outfit`, before the head)."""
        a = (rig.neck[0] - 5.2, rig.neck[1] + 0.6)
        b = (rig.neck[0] + 5.2 * rig.far, rig.neck[1] + 0.2)
        cv.capsule(a, b, r, r * 0.92, self.m(mat), 2, grp=G_EXTRA, form=1.0, bevel=2.0, cast=1.2)

    def scarf_tails(self, cv: Canvas, rig: Rig, mat: str, length: float = 22.0, width: float = 3.0,
                    angle: float = -1.15, n: int = 2, flap: float = 0.0) -> None:
        """Scarf ends streaming out behind the neck (draw from `back`)."""
        a = (rig.neck[0] - 3.5, rig.neck[1] + 1.0)
        for i in range(n):
            ang = angle - i * 0.22 + flap * (0.12 if i else -0.10) + rig.sway * 0.05
            pts = hang(a, length * (1.0 - 0.18 * i), n=7, sway=rig.sway * 0.8, bounce=rig.bounce,
                       curl=1.8 * (1 if i % 2 else -1) * (1.0 + flap), angle=ang)
            cv.ribbon(pts, np.maximum(taper(width * 0.8, width * 0.55, 7, belly=width * 0.5), 0.05),
                      self.m(mat), 1 if i else 2, grp=G_BACK, form=1.0, bevel=self.strand(cv), lo=-0.2, hi=9.0)

    def bow(self, cv: Canvas, c: Point, size: float, mat: str, rot: float = 0.0, grp: int = G_EXTRA,
            shade: int = 2) -> None:
        f = Frame(c, rot)
        m = self.m(mat)
        for side in (-1, 1):
            cv.poly(f.pts([(0, 0), (side * size, size * 0.62), (side * size * 1.05, -size * 0.55)]), m, shade,
                    r=0.5, grp=grp, form=1.0, bevel=1.4)
        cv.ellipse(c[0], c[1], size * 0.30, size * 0.34, m, max(0, shade - 1), grp=grp)

    def rod(self, cv: Canvas, hand: Point, direction: float, up: float, down: float, mat: str,
            r: float = 0.8, shade: int = 2, grp: int = G_PROP, **kw: object) -> Tuple[Point, Point]:
        """A straight held shaft. `direction` is measured from straight up, + toward +x.

        Returns (tip, butt)."""
        dx, dy = math.sin(direction), math.cos(direction)
        tip = (hand[0] + dx * up, hand[1] + dy * up)
        butt = (hand[0] - dx * down, hand[1] - dy * down)
        cv.capsule(butt, tip, cv.thin(r), cv.thin(r), self.m(mat), shade, grp=grp, **kw)  # type: ignore[arg-type]
        return tip, butt

    def wide_sleeve(self, cv: Canvas, rig: Rig, el: Point, hand: Point, mat: str, drop: float = 9.0,
                    base: int = 2, grp: int = G_ARM_N, trim: Optional[str] = None) -> None:
        """A kimono sleeve: cloth hanging from the forearm, swinging a little."""
        sw = rig.sway * 0.5
        low_h = (hand[0] + sw - 0.6, hand[1] - drop + abs(rig.bounce) * 0.3)
        low_e = (el[0] + sw * 0.6, el[1] - drop * 0.55)
        up_e = (el[0], el[1] + 2.6)
        up_h = (hand[0], hand[1] + 2.4)
        m = self.m(mat)
        cv.poly([up_e, up_h, low_h, low_e], m, base, r=1.1, grp=grp, form=1.0, bevel=3.0, cast=1.2)
        if trim:
            cv.stroke([(low_h[0], low_h[1] - 0.6), (up_h[0] + 0.4, up_h[1] + 0.4)], self.m(trim), 2,
                      width=1.3, only=m)

    def stocking(self, cv: Canvas, far: bool, hipj: Point, knee: Point, cover: float, mat: str = "legwear",
                 band: Optional[str] = None) -> None:
        """Legwear reaching `cover` of the way up the thigh from the knee."""
        g = G_LEG_F if far else G_LEG_N
        r0, r1, _ = self.leg_r
        top = (knee[0] + (hipj[0] - knee[0]) * cover, knee[1] + (hipj[1] - knee[1]) * cover)
        rt = r1 + (r0 - r1) * cover
        base = 1 if far else 2
        cv.capsule(top, knee, rt, r1, self.m(mat), base, only_grp=g, form=1.0, bevel=r0 * 0.9)
        if band:
            cv.capsule(top, (top[0] + (knee[0] - top[0]) * 0.08, top[1] + (knee[1] - top[1]) * 0.08), rt, rt,
                       self.m(band), base, only_grp=g)

    def band(self, cv: Canvas, rig: Rig, v0: float, v1: float, mat: str, shade: int = 2,
             grps: Sequence[int] = (G_TORSO, G_LOWER)) -> None:
        """A horizontal band (belt, obi, hem trim) painted across the torso between heights v0..v1."""
        t = rig.torso
        w = self.sh_w + 6.0
        cv.poly(t.pts([(-w, v0), (w, v0), (w, v1), (-w, v1)]), self.m(mat), shade, only_grp=tuple(grps))

    def collar_cross(self, cv: Canvas, rig: Rig, mat: str, depth: float = 9.0, width: float = 1.5) -> None:
        """Kimono-style crossed collar."""
        t = rig.torso
        top = self.torso_len
        m = self.m(mat)
        a, b, c = t.pt(-4.2, top + 0.6), t.pt(1.2 * rig.far, top - depth), t.pt(4.2 * rig.far, top + 0.6)
        cv.stroke([a, b], m, 2, width=width, only_grp=G_TORSO)
        cv.stroke([c, t.pt(-0.6, top - depth * 0.62)], m, 2, width=width, only_grp=G_TORSO)
        skin = self.m("skin")
        cv.poly([t.pt(-2.6, top + 1.4), t.pt(0.4, top - depth * 0.50), t.pt(2.8 * rig.far, top + 1.4)], skin, 1,
                only_grp=G_TORSO)

    def spikes(self, cv: Canvas, rig: Rig, angles: Sequence[float], length: float = 8.0, width: float = 4.2,
               mat: str = "hair", grp: int = G_HAIR_B, shade: int = 2, root: float = 0.72) -> None:
        """Short locks radiating from the skull (angles in degrees, 90 = straight up, 180 = behind)."""
        h = rig.head
        R = self.head_r
        m = self.m(mat)
        for i, deg in enumerate(angles):
            a = math.radians(deg)
            ln = length * (1.0 + 0.18 * ((i * 7) % 3 - 1))
            p0 = h.pt(math.cos(a) * R * root - rig.turn, 2.0 + math.sin(a) * R * root)
            p2 = h.pt(math.cos(a) * (R + ln) - rig.turn + rig.sway * 0.25, 2.0 + math.sin(a) * (R + ln) - 1.0)
            p1 = h.pt(math.cos(a + 0.22) * (R + ln * 0.25) - rig.turn, 2.0 + math.sin(a + 0.22) * (R + ln * 0.25))
            cv.lock(p0, p1, p2, width, 0.4, m, shade, n=5, belly=0.6, grp=grp, form=1.0, bevel=self.strand(cv),
                    lo=-0.2, hi=9.0)

    def twin_tails(self, cv: Canvas, rig: Rig, length: float = 30.0, width: float = 5.0, y: float = 9.0,
                   out: float = 0.34, curl: float = 3.0, mat: str = "hair", tie: Optional[str] = None,
                   bun: float = 0.0) -> None:
        """A pair of long tails tied high on each side of the head (optionally with buns)."""
        h = rig.head
        for side in (-1, 1):
            k = 1.0 if side < 0 else rig.far
            a = h.pt(side * (self.head_r + 0.5) * k - rig.turn * 1.5, y)
            self.tail_lock(cv, rig, a, length, width, 0.9, angle=side * out, curl=side * curl, mat=mat,
                           shade=2 if side < 0 else 1, sway_k=1.5)
            if bun > 0.0:
                cv.ellipse(a[0], a[1] + 1.0, bun, bun, self.m(mat), 2, grp=G_HAIR_B, form=1.0, bevel=bun * 0.8,
                           lo=-0.3, hi=0.7)
            if tie:
                self.bow(cv, (a[0] - side * 1.0, a[1] - 0.5), 3.2, tie, rot=side * 0.5, grp=G_EXTRA)
