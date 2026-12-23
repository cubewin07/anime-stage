"""Procedural anime figure: a posable humanoid drawn from smooth shapes.

`Humanoid.solve` turns a :class:`Pose` into joint positions (forward kinematics with
ground contact); `Humanoid.draw` paints the body back-to-front onto a :class:`Canvas`.
Characters subclass it, choosing materials and overriding the hair / outfit / accessory
hooks.  All coordinates are design units: the figure stands ~92 units tall on y = 0, a
little over two heads high, so the face and hair carry the design.

Hair and cloth are *drawn shapes*: one silhouette per mass with a zigzag edge of pointed
locks, then shadow and strand lines on top.  Piles of overlapping capsules read as sausages.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np

from anime_stage.engine.face import Expression, expression
from anime_stage.engine.palette import MaterialTable
from anime_stage.engine.pose import Pose
from anime_stage.engine.raster import Canvas, Point, bezier, quad, sd_ellipse, spline, taper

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
    head_r = 22.0
    foot_h = 2.6
    shin = 10.0
    thigh = 9.6
    torso_len = 19.0
    neck_len = 1.0
    sh_w = 6.4
    hip_w = 5.8
    arm_u = 8.8
    arm_l = 8.4
    arm_r = (2.4, 2.1, 1.7)  # shoulder, elbow, wrist radii
    leg_r = (3.9, 3.1, 2.1)  # hip, knee, ankle radii
    hand_r = 2.1
    waist_w = 4.5
    chest_w = 5.7

    # ---- look
    sleeve = "long"  # long | short | none
    lower = "skirt"  # skirt | pants | shorts | none
    skirt_len = 11.0
    skirt_flare = 10.5
    eye_w = 5.7
    eye_h = 7.0
    eye_slant = 0.0  # + = sharper (outer corner up), - = droopy
    lash = "ink"
    brow = "hair"
    rest_brows = True  # False: brows only show with strong feelings
    blush_always = True
    shoe_len = 3.9
    stocking_cover = 0.0  # 0 = none; >0 = legwear reaches this far up the thigh from the knee
    stocking_band: Optional[str] = None
    sleeve_drop = 0.0  # >0 = hanging kimono sleeves
    sleeve_trim: Optional[str] = None
    default_expression = "neutral"
    aspect = 1.25  # sprite canvas width / height
    scale = 1.0  # overall size relative to the standard figure

    # Fringe outline in face space, from temple to temple: notch, tip, notch, tip, ... notch.
    fringe_line: Sequence[Point] = (
        (-21.0, 3.0), (-18.0, -6.0), (-14.0, 6.5), (-11.5, 1.0), (-6.0, 9.5), (-3.0, 0.0),
        (3.0, 10.0), (8.5, 1.5), (13.0, 7.0), (17.5, -5.0), (21.0, 3.0),
    )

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

    @staticmethod
    def _clear_head(limb_: Tuple[float, float]) -> Tuple[float, float]:
        """Swing raised arms out sideways: short arms would vanish in front of a big head."""
        a, e = limb_
        if abs(a) > 1.6:
            a = math.copysign(1.6 + (abs(a) - 1.6) * 0.62, a)
        return a, e

    def solve(self, pose: Pose, expr: Optional[Expression] = None, blink: Optional[str] = None) -> Rig:
        turn = max(0.0, min(1.0, pose.turn))
        far = 1.0 - 0.26 * turn
        lean = pose.lean
        u = (math.sin(lean), math.cos(lean))
        r = (math.cos(lean), -math.sin(lean))

        jx = self.hip_w * 0.52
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

        tl = self.torso_len * (1.0 + 0.012 * pose.breath)
        chest = (hip[0] + u[0] * tl, hip[1] + u[1] * tl)
        rise = 0.35 * pose.breath
        sh_n = (chest[0] - r[0] * self.sh_w + u[0] * rise, chest[1] - r[1] * self.sh_w + u[1] * rise - 2.6)
        sh_f = (chest[0] + r[0] * self.sh_w * far + u[0] * rise,
                chest[1] + r[1] * self.sh_w * far + u[1] * rise - 2.6)
        arm_n, arm_f = self._clear_head(pose.arm_n), self._clear_head(pose.arm_f)
        el_n, hand_n = limb(sh_n, arm_n[0], self.arm_u, arm_n[0] + arm_n[1], self.arm_l)
        el_f, hand_f = limb(sh_f, arm_f[0], self.arm_u, arm_f[0] + arm_f[1], self.arm_l)

        neck = (chest[0] + u[0] * 0.6 + 0.6 * turn, chest[1] + u[1] * 0.6)
        tilt = pose.head_tilt + lean * 0.30
        reach = self.neck_len + self.head_r - 2.0
        hx = neck[0] + math.sin(tilt) * reach + pose.head_dx
        hy = neck[1] + math.cos(tilt) * reach + pose.head_dy
        head = Frame((hx, hy), -tilt)

        return Rig(
            pose=pose, turn=turn, far=far, hip=hip, chest=chest, u=u, r=r, neck=neck, head=head,
            fx=5.4 * turn, sh_n=sh_n, sh_f=sh_f, el_n=el_n, el_f=el_f, hand_n=hand_n, hand_f=hand_f,
            hip_n=off(hn_rel), hip_f=off(hf_rel), knee_n=off(kn), knee_f=off(kf), ank_n=off(an), ank_f=off(af),
            arm_n_ang=arm_n[0] + arm_n[1], arm_f_ang=arm_f[0] + arm_f[1],
            shin_n_ang=pose.leg_n[0] - pose.leg_n[1], shin_f_ang=pose.leg_f[0] - pose.leg_f[1],
            torso=Frame(hip, -lean), sway=pose.sway, bounce=pose.bounce,
            expr=expr or expression(pose.expression or self.default_expression), blink=blink,
        )

    # ================================================================== draw order
    def draw(self, cv: Canvas, rig: Rig) -> None:
        # A lowered arm hangs under the hair that falls over the shoulders; one that is raised or
        # holds something covers it.
        chin = rig.neck[1] - 3.0
        n_up = rig.pose.arm_n_front and (rig.pose.prop_n is not None or max(rig.hand_n[1], rig.el_n[1]) > chin)
        f_up = rig.pose.arm_f_front and (rig.pose.prop_f is not None or max(rig.hand_f[1], rig.el_f[1]) > chin)
        self.back(cv, rig)
        self.hair_back(cv, rig)
        if not rig.pose.arm_f_front:
            self.arm(cv, rig, far=True)
        self.leg(cv, rig, far=True)
        self.leg(cv, rig, far=False)
        self.torso(cv, rig)
        self.lower_garment(cv, rig)
        self.neck(cv, rig)
        self.outfit(cv, rig)
        if rig.pose.arm_f_front and not f_up:
            self.arm(cv, rig, far=True)
        if rig.pose.arm_n_front and not n_up:
            self.arm(cv, rig, far=False)
        self.collar(cv, rig)
        self.head(cv, rig)
        self.face(cv, rig)
        self.hair_front(cv, rig)
        self.face(cv, rig, over_hair=True)
        self.brows(cv, rig)
        self.headwear(cv, rig)
        if f_up:
            self.arm(cv, rig, far=True)
        if n_up:
            self.arm(cv, rig, far=False)
        self.front(cv, rig)
        self.face_fx(cv, rig)

    # ---- hooks -------------------------------------------------------------
    def back(self, cv: Canvas, rig: Rig) -> None:
        """Things behind the whole figure (wings, tails, capes)."""

    def hair_back(self, cv: Canvas, rig: Rig) -> None:
        self.mane(cv, rig, length=34.0)

    def hair_front(self, cv: Canvas, rig: Rig) -> None:
        self.fringe(cv, rig)
        self.side_locks(cv, rig)

    def outfit(self, cv: Canvas, rig: Rig) -> None:
        """Belts, ribbons, patterns over the torso (under the arms)."""

    def collar(self, cv: Canvas, rig: Rig) -> None:
        """Scarves, capelets and collars that lie over the shoulders."""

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
        cv.capsule(hipj, knee, r0, r1, self.m(thigh_m), base, grp=g, form=1.0, bevel=r0 * 0.8, hi=0.8)
        # A calf that swells a little, then narrows into the ankle.
        calf = (knee[0] + (ank[0] - knee[0]) * 0.36 - 0.35, knee[1] + (ank[1] - knee[1]) * 0.36)
        cv.ribbon(np.asarray([knee, calf, ank], dtype=np.float32), np.asarray([r1, r1 * 1.02, r2]), self.m(shin_m),
                  base, grp=g, form=1.0, bevel=r1 * 0.8, hi=0.8)
        self.leg_detail(cv, rig, far, hipj, knee, ank)
        self.shoe(cv, rig, far, ank, ang, shoe_m, g, base)

    def leg_detail(self, cv: Canvas, rig: Rig, far: bool, hipj: Point, knee: Point, ank: Point) -> None:
        """Stocking tops, boot cuffs, knee guards."""
        if self.stocking_cover > 0.0:
            self.stocking(cv, far, hipj, knee, self.stocking_cover, band=self.stocking_band)

    def shoe_frame(self, rig: Rig, ank: Point, ang: float) -> Frame:
        pitch = -0.55 if rig.pose.airborne else max(-0.9, min(0.3, -ang * 0.45))
        return Frame((ank[0], ank[1] - self.foot_h), pitch)

    def shoe(self, cv: Canvas, rig: Rig, far: bool, ank: Point, ang: float, mat: str, g: int,
             base: int) -> None:
        f = self.shoe_frame(rig, ank, ang)
        toe = 1.2 + 3.0 * rig.turn
        L = self.shoe_len
        top = self.foot_h + 1.0
        pts = spline([f.pt(-2.5, top), f.pt(-2.9, 1.2), f.pt(-2.3, 0.0), f.pt(toe, 0.0), f.pt(toe + L * 0.52, 0.9),
                      f.pt(toe + L * 0.36, 2.6), f.pt(2.3, top)], closed=True, n=3)
        cv.shape(pts, self.m(mat), base, grp=g, form=1.0, bevel=1.8, hi=0.7)

    def torso_profile(self) -> List[Tuple[float, float]]:
        """Half-widths up the torso axis: (half_width, height above the hip line)."""
        return [
            (self.hip_w - 1.2, -2.6),
            (self.hip_w, 0.6),
            (self.waist_w + 0.4, 5.6),
            (self.waist_w, 8.2),
            (self.chest_w, 13.0),
            (self.sh_w - 0.2, 16.4),
            (self.sh_w - 1.8, 18.4),
            (2.4, 19.4),
        ]

    def torso_poly(self, rig: Rig, grow: float = 0.0, top: float = 99.0, bottom: float = -99.0) -> List[Point]:
        prof = [(w, v) for w, v in self.torso_profile() if bottom <= v <= top]
        left = [(-(w + grow), v) for w, v in prof]
        right = [((w + grow) * rig.far, v) for w, v in reversed(prof)]
        return rig.torso.pts(left + right)

    def torso(self, cv: Canvas, rig: Rig) -> None:
        cv.shape(self.torso_poly(rig, grow=0.6), self.m("top"), 2, grp=G_TORSO, form=0.9, bevel=3.6, cast=0.9, hi=0.8)

    def lower_garment(self, cv: Canvas, rig: Rig) -> None:
        if self.lower == "skirt":
            self.skirt(cv, rig, self.skirt_len, self.skirt_flare)
        elif self.lower in ("pants", "shorts"):
            pts = self.torso_poly(rig, grow=1.0, top=6.0)
            cv.shape(pts, self.m("bottom"), 2, grp=G_LOWER, form=0.8, bevel=3.0)

    def skirt(self, cv: Canvas, rig: Rig, length: float, flare: float, mat: str = "bottom",
              pleats: int = 6, waist_v: float = 7.6, shade: int = 2, trim: Optional[str] = None,
              puff: float = 0.0, trim_w: float = 1.1) -> None:
        """A flared skirt: a bell with a scalloped hem whose folds run up to the waist."""
        t = rig.torso
        wl = t.pt(-(self.waist_w + 0.9), waist_v)
        wr = t.pt((self.waist_w + 0.9) * rig.far, waist_v)
        legs_x = 0.5 * (rig.knee_n[0] + rig.knee_f[0])
        cx = 0.5 * (wl[0] + wr[0])
        hem_x = cx + (legs_x - cx) * 0.55 + rig.sway * 0.55
        hem_y = max(1.2, min(wl[1], wr[1]) - length + abs(rig.bounce) * 0.35)
        spread = flare + 0.32 * abs(rig.knee_n[0] - rig.knee_f[0])
        xl, xr = hem_x - spread, hem_x + spread * (0.86 + 0.14 * rig.far)
        drop = min(wl[1], wr[1]) - hem_y

        def hem_at(k: float, lift: float = 0.0) -> Point:
            # The hem is the front of an ellipse: lowest in the middle.
            return (xl + (xr - xl) * k, hem_y + 1.9 * (2.0 * k - 1.0) ** 2 + lift)

        def fold(k: float, v: float) -> Point:
            a = (wl[0] + (wr[0] - wl[0]) * k, wl[1] + (wr[1] - wl[1]) * k)
            b = hem_at(k)
            bell = 1.0 - (1.0 - v) ** (1.5 + puff)
            return (a[0] + (b[0] - a[0]) * bell, a[1] + (b[1] - a[1]) * v)

        n = pleats
        left = [fold(0.0, v) for v in (0.0, 0.2, 0.45, 0.72)]
        right = [fold(1.0, v) for v in (0.72, 0.45, 0.2, 0.0)]
        hem: List[Point] = []
        for i in range(n):
            a, b = hem_at(i / n, 0.35), hem_at((i + 1) / n, 0.35)
            hem += quad(a, ((a[0] + b[0]) * 0.5, (a[1] + b[1]) * 0.5 - 1.9), b, 4)
        hem.append(hem_at(1.0, 0.35))
        m = self.m(mat)
        cv.shape(left + hem + right, m, shade, grp=G_LOWER, form=0.9, bevel=4.0, cast=1.2, hi=0.8)
        away = -cv.light_dir
        for i in range(1, n):
            k = i / n
            side = 0.34 / n * away
            cv.tone_shape([fold(k, 0.10), fold(k, 0.55), hem_at(k, 0.4), hem_at(k + side, 0.0), fold(k + side * 0.6, 0.5)],
                          -1, mats=m, grps=G_LOWER)
            cv.tone_curve(fold(k, 0.42), fold(k, 0.72), hem_at(k, 0.4), width=0.0, set_to=0, mats=m, grps=G_LOWER)
        if trim:
            up = trim_w + 0.9
            pts = [hem_at(i / 10, up * drop * 0.09 + 0.6) for i in range(11)]
            cv.stroke(pts, self.m(trim), 2, width=trim_w, only=m, only_grp=G_LOWER)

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
        cast = 0.9 if front else 0.0
        prop = rig.pose.prop_f if far else rig.pose.prop_n
        if prop and not front:
            self.held(cv, rig, prop, hand, ang, far)
        skin = self.m("skin")
        # Hand: a soft mitten with a thumb.
        hr = self.hand_r
        dx, dy = math.sin(ang), -math.cos(ang)
        palm = (hand[0] + dx * 0.5, hand[1] + dy * 0.5)
        hg = G_HAND if front else g
        cv.capsule(hand, (hand[0] + dx * hr * 0.75, hand[1] + dy * hr * 0.75), hr * 0.82, hr * 0.72, skin, base, grp=hg,
                   form=0.8, bevel=1.5, cast=cast * 0.6, hi=0.9)
        side = 1.0 if far else -1.0
        cv.capsule(palm, (palm[0] - side * dy * hr * -0.95 + dx * 0.9, palm[1] + side * dx * hr * -0.95 + dy * 0.9),
                   hr * 0.40, hr * 0.30, skin, base, grp=hg)
        pts = np.asarray([sh, el, hand], dtype=np.float32)
        if up_m == lo_m:
            cv.ribbon(pts, np.asarray([r0, r1, r2]), self.m(up_m), base, grp=g, form=1.0, bevel=r0 * 0.8, cast=cast,
                      hi=0.8)
        else:
            cv.capsule(el, hand, r1 * 0.92, r2, self.m(lo_m), base, grp=g, form=1.0, bevel=r1 * 0.8, cast=cast, hi=0.8)
            cv.capsule(sh, el, r0 * 0.95, r1 * 0.92, self.m(lo_m), base, grp=g, form=1.0, bevel=r0 * 0.8, cast=cast,
                       hi=0.8)
            cuff = (sh[0] + (el[0] - sh[0]) * 0.55, sh[1] + (el[1] - sh[1]) * 0.55)
            cv.capsule(sh, cuff, r0 + 0.3, r0 + 0.5, self.m(up_m), base, grp=g, form=1.0, bevel=r0 * 0.8, cast=0.6,
                       hi=0.8)
        self.arm_detail(cv, rig, far, sh, el, hand, base)
        if prop and front:
            self.held(cv, rig, prop, hand, ang, far)

    def arm_detail(self, cv: Canvas, rig: Rig, far: bool, sh: Point, el: Point, hand: Point,
                   base: int) -> None:
        """Cuffs, wide sleeves, bracers."""
        if self.sleeve_drop > 0.0:
            self.wide_sleeve(cv, rig, sh, el, hand, "sleeve", self.sleeve_drop, base,
                             G_ARM_F if far else G_ARM_N, self.sleeve_trim)

    def neck(self, cv: Canvas, rig: Rig) -> None:
        top = rig.head.pt(rig.fx * 0.15, -self.head_r + 6.0)
        cv.capsule((rig.neck[0], rig.neck[1] - 1.5), top, 2.5, 2.3, self.m("skin"), 1, grp=G_NECK)

    # ================================================================== head & face
    def head(self, cv: Canvas, rig: Rig) -> None:
        """Wide round cheeks running into a small soft chin."""
        h = rig.head
        tn = rig.turn
        k = self.head_r / 22.0
        far = 1.0 - 0.05 * tn
        half = ((20.6, 9.0), (21.0, 1.0), (20.4, -5.5), (17.6, -11.8), (12.2, -16.6), (5.6, -19.6))
        left = [h.pt(-x * k + (0.9 if y < -10 else 0.0) * tn, y * k) for x, y in half]
        right = [h.pt(x * k * far + (1.6 if y < -10 else 0.4) * tn, y * k) for x, y in reversed(half)]
        chin = [h.pt(1.5 * tn, -20.6 * k)]
        pts = spline(left + chin + right, closed=True, n=5)
        cv.shape(pts, self.m("skin"), 2, grp=G_HEAD, form=0.8, bevel=3.4, cast=2.2, lo=-0.46, hi=2.0)

    def eye_centres(self, rig: Rig) -> Tuple[Tuple[float, float, float], Tuple[float, float, float]]:
        """((x, y, half_width) near, (...) far) in head space."""
        y = -4.6
        wn = self.eye_w
        wf = self.eye_w * (1.0 - 0.20 * rig.turn)
        return (rig.fx - 9.8, y, wn), (rig.fx + 9.8 - 1.7 * rig.turn, y, wf)

    def face(self, cv: Canvas, rig: Rig, over_hair: bool = False) -> None:
        """Eyes, cheeks, nose and mouth. The second pass traces the lashes over the fringe, so
        hair can fall across the eyes without hiding the expression."""
        ex = rig.expr
        eyes = rig.blink if (rig.blink and ex.blinks) else ex.eyes
        if rig.blink and ex.blinks and ex.eyes not in ("open", "focused", "wide", "star"):
            eyes = "closed"
        near, far = self.eye_centres(rig)
        if over_hair:
            states = ("happy", "open") if eyes == "wink" else (eyes, eyes)
            for e, state, outer in ((near, states[0], -1), (far, states[1], 1)):
                self.eye(cv, rig, e, state, outer=outer, lash_only=True)
            return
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
        skin, tint = self.m("skin"), self.m("blush")
        for (x, y, w), side in ((near, -1), (far, 1)):
            k = w / self.eye_w
            cx, cy = x + side * 2.4 * k, y - self.eye_h - 1.5
            c = h.pt(cx, cy)
            rx = 4.0 * k
            cv.ellipse(c[0], c[1], rx, 2.0, tint, 4, rot=h.rot, only=skin, only_grp=G_HEAD, bevel=0.0)
            cv.ellipse(c[0], c[1], rx * 0.66, 1.25, tint, 3 if not strong else 2, rot=h.rot, only=tint)
            if strong and cv.scale >= 1.0:
                for dx in (-1.7, 0.0, 1.7):  # hatching
                    cv.stroke([h.pt(cx + dx * k + 0.45, cy + 0.9), h.pt(cx + dx * k - 0.45, cy - 0.9)], tint, 1,
                              width=0.0, only=tint)

    def eye(self, cv: Canvas, rig: Rig, e: Tuple[float, float, float], state: str, outer: int,
            lash_only: bool = False) -> None:
        """One anime eye. `outer` is -1/+1: which side the outer corner is on."""
        h = rig.head
        x, y, w = e
        hh = self.eye_h
        lash = self.m(self.lash)
        iris = self.m("iris")
        white = self.m("white")
        skin = self.m("skin")
        sl = self.eye_slant * outer * 0.8

        def P(px: float, py: float) -> Point:
            return h.pt(x + px, y + py + sl * px * 0.4)

        if cv.scale < 0.40:  # tiny sprites: a readable two-tone eye
            if lash_only and state not in ("closed", "asleep", "happy", "sleepy", "half"):
                return
            if state in ("closed", "asleep", "happy", "sleepy", "half"):
                bend = 1.6 if state == "happy" else -1.0
                cv.stroke([P(-w * 0.8, -bend), P(0, bend), P(w * 0.8, -bend)], lash, 1, width=0.6)
                return
            cv.capsule(P(0, hh * 0.45), P(0, -hh * 0.45), w * 0.66, w * 0.60, iris, 2, only=skin)
            cv.capsule(P(0, hh * 0.5), P(0, hh * 0.1), w * 0.64, w * 0.5, iris, 0, only=iris)
            cv.capsule(P(-w * 0.8, hh * 0.72), P(w * 0.8, hh * 0.72), 0.5, 0.5, lash, 1)
            cv.dot(*P(0.40 * w * cv.light_dir, hh * 0.30), white, 4, r=0.3)
            return

        lw = 1.0 * (0.55 + 0.45 * w / self.eye_w)  # lash weight; lighter on the turned-away eye
        O = float(outer)

        if state in ("closed", "asleep"):
            line = bezier(P(-O * w * 0.92, 0.6), P(O * w * 0.1, -4.6), P(O * w * 1.06, 0.4), 9)
            cv.ribbon(line, np.asarray([0.3, 0.45, 0.6, 0.72, 0.8, 0.85, 0.85, 0.8, 0.65, 0.4]) * lw, lash, 1)
            for k in (0.62, 0.88):  # lashes resting on the cheek
                cv.stroke([P(O * w * k, -1.6 + 1.2 * k), P(O * (w * k + 1.3), -3.2 + 1.4 * k)], lash, 1, width=0.5)
            return
        if state == "happy":
            line = bezier(P(-O * w * 0.95, -2.2), P(O * w * 0.05, 6.4), P(O * w * 1.05, -2.0), 9)
            cv.ribbon(line, np.asarray([0.35, 0.55, 0.75, 0.9, 0.98, 0.98, 0.9, 0.78, 0.6, 0.4]) * lw, lash, 1)
            return

        open_k = {"half": 0.66, "sleepy": 0.50, "focused": 0.78, "angry": 0.80, "wide": 1.06}.get(state, 1.0)
        iris_k = 0.80 if state == "wide" else 1.0
        top = hh * (2.0 * open_k - 1.0)  # lid height: +hh fully open .. 0 half closed
        inner_y, outer_y = top - 2.9, top - 3.6
        if state == "angry":
            inner_y, outer_y = top - 4.4, top - 1.2
        flat = 0.0 if state in ("open", "star", "wide", "teary") else 1.2

        if lash_only:
            self._upper_lash(cv, P, w, top, flat, inner_y, outer_y, O, lw, lash)
            return
        # Eye opening: a tall rounded shape under the arch of the lid.
        lid = quad(P(-O * w * 0.94, inner_y), P(-O * w * 0.55, top + 0.9 - flat), P(O * w * 0.12, top + 0.5 - flat), 4) \
            + quad(P(O * w * 0.12, top + 0.5 - flat), P(O * w * 0.80, top + 0.2 - flat), P(O * w * 1.02, outer_y), 4)
        low = -hh
        bowl = quad(P(O * w * 1.02, outer_y), P(O * w * 0.98, low + 1.2), P(O * w * 0.30, low), 4) \
            + quad(P(O * w * 0.30, low), P(-O * w * 0.72, low - 0.2), P(-O * w * 0.94, inner_y), 4)
        reg = cv.region_pts(lid + bowl, pad=0.5)
        if reg is None:
            return
        d_open = cv.field(reg, lid + bowl, False)
        cv.paint(reg, d_open, white, 3, only=skin)

        look = rig.pose.look
        ld = cv.light_dir
        ix = look * 1.2 - O * w * 0.02
        iy = -0.1
        irx, iry = w * 0.88 * iris_k, hh * 1.0 * iris_k

        def disc(dx: float, dy: float, kx: float, ky: float) -> np.ndarray:
            c = P(ix + dx, iy + dy)
            return np.maximum(sd_ellipse(reg.X, reg.Y, c[0], c[1], irx * kx, iry * ky, h.rot), d_open)

        # Iris from the outside in: dark rim, colour, light pooling at the bottom, pupil.
        cv.paint(reg, disc(0, 0, 1.0, 1.0), iris, 0)
        cv.shade(reg, disc(0, -0.25, 0.86, 0.90), set_to=1, mats=iris)
        cv.shade(reg, disc(0, -iry * 0.34, 0.84, 0.60), set_to=2, mats=iris)
        cv.shade(reg, disc(0, -iry * 0.56, 0.66, 0.36), set_to=3, mats=iris)
        cv.shade(reg, disc(0, iry * 0.08, 0.40, 0.44), set_to=0, mats=iris)
        cv.shade(reg, disc(0, -iry * 0.72, 0.42, 0.16), set_to=4, mats=iris)
        # The lid throws a shadow over the white and the top of the iris.
        shade = [(p[0], p[1]) for p in lid + [P(O * w * 1.02, outer_y)]]
        dn = 1.9
        below = [(p[0] - 0.4 * ld, p[1] - dn) for p in reversed(shade)]
        cv.tone_shape(shade + below, -1, mats=(white, iris))

        self._upper_lash(cv, P, w, top, flat, inner_y, outer_y, O, lw, lash)
        # Lower lash: only a soft accent at the outer corner, in the skin's own line colour.
        cv.curve(P(O * w * 0.95, low + 3.6), P(O * w * 0.72, low + 0.3), P(O * w * 0.05, low - 0.25), lash, 3, width=0.35)
        if cv.scale >= 1.1 and state in ("open", "star", "teary", "wide"):
            cv.curve(P(-O * w * 0.50, top + 3.0), P(O * w * 0.25, top + 3.9), P(O * w * 1.0, top + 1.6), skin, 1, width=0.0,
                     only=skin)

        # Catchlights: a tall one over the pupil on the lit side, a small one opposite.
        if state != "focused" or cv.scale >= 1.0:
            big = 1.0 if state != "star" else 1.25
            c = P(ix + ld * irx * 0.40, iy + iry * 0.36 - (hh - top) * 0.55)
            cv.ellipse(c[0], c[1], cv.thin(1.50 * big * w / 5.7), cv.thin(1.95 * big), white, 4, rot=h.rot - 0.25 * ld,
                       only=(iris, white, lash))
            if cv.scale >= 0.55:
                cv.dot(*P(ix - ld * irx * 0.46, iy - iry * 0.42), white, 4, r=0.75 * big, only=iris)
            if state == "star":
                self.sparkle(cv, P(ix - ld * irx * 0.30, iy + iry * 0.05), 1.7, "white", 4)
        if state == "teary":
            for tx, r in ((0.62, 1.5), (-0.35, 1.0)):
                tc = P(O * w * tx, low + 0.5)
                cv.ellipse(tc[0], tc[1], r, r * 0.9, self.m("tear"), 3)
                cv.dot(tc[0] + 0.3 * ld, tc[1] + 0.3, white, 4, r=0.35)

    @staticmethod
    def _upper_lash(cv: Canvas, P: Callable[[float, float], Point], w: float, top: float, flat: float, inner_y: float,
                    outer_y: float, O: float, k: float, lash: int) -> None:
        """A crescent, thickest past the middle, flicking out at the corner."""
        outer_edge = quad(P(-O * w * 1.02, inner_y - 0.7), P(-O * w * 0.62, top + 1.9 - flat), P(O * w * 0.10, top + 1.75 - flat), 5) \
            + quad(P(O * w * 0.10, top + 1.75 - flat), P(O * w * 0.84, top + 1.7 - flat), P(O * (w * 1.12 + 1.5 * k), outer_y + 0.7), 5)
        flick = [P(O * (w * 1.12 + 1.5 * k), outer_y + 0.7), P(O * (w * 1.06 + 0.5), outer_y - 0.5),
                 P(O * (w * 1.08 + 0.35), outer_y - 2.0), P(O * w * 0.96, outer_y - 0.5)]
        inner_edge = [P(O * w * 0.80, top - 0.95 - flat * 0.8), P(O * w * 0.35, top + 0.1 - flat), P(-O * w * 0.15, top + 0.5 - flat),
                      P(-O * w * 0.62, top - 0.35 - flat)]
        cv.shape(outer_edge + flick + inner_edge, lash, 1)

    def brows(self, cv: Canvas, rig: Rig) -> None:
        """Thin brows. Strong feelings show through the fringe, the way anime does it."""
        ex = rig.expr
        if (cv.scale < 0.7 or not self.rest_brows) and ex.eyes not in ("angry", "teary"):
            return
        h = rig.head
        near, far = self.eye_centres(rig)
        m = self.m(self.brow)
        mood = {"angry": -2.8, "focused": -1.4, "teary": 2.0, "wide": 0.8, "sleepy": 1.0, "half": -0.3}.get(ex.eyes, 0.5)
        lift = {"wide": 1.8, "happy": 1.0, "angry": -1.4, "focused": -1.0}.get(ex.eyes, 0.0)
        for (x, y, w), O in ((near, -1), (far, 1)):
            by = y + self.eye_h + 5.0 + lift
            line = bezier(h.pt(x - O * w * 0.62, by + mood * 0.7), h.pt(x + O * w * 0.1, by + 1.4),
                          h.pt(x + O * w * 0.95, by - mood * 0.5 - 0.4), 6)
            cv.ribbon(line, np.maximum(taper(0.60, 0.20, 6), cv.thin(0.0, 0.45)), m, 0,
                      only=None if ex.eyes in _EMOTIVE_BROWS else self.m("skin"))

    def nose(self, cv: Canvas, rig: Rig) -> None:
        if cv.scale < 0.9:
            return
        p = rig.head.pt(rig.fx + 1.6 * rig.turn + 0.2, -10.4)
        cv.dot(p[0], p[1], self.m("skin"), 1, r=0.35, only=self.m("skin"))

    def mouth(self, cv: Canvas, rig: Rig, kind: str) -> None:
        h = rig.head
        mx, my = rig.fx + 0.6 * rig.turn, -14.1
        dark = self.m("mouth")
        skin = self.m("skin")
        small = cv.scale < 0.6

        def P(px: float, py: float) -> Point:
            return h.pt(mx + px, my + py)

        if kind in ("open", "sing", "grin"):
            # A soft D: straight upper lip, round jaw, tongue at the bottom.
            hw, dp = {"open": (2.9, 3.5), "sing": (2.5, 3.9), "grin": (3.6, 3.3)}[kind]
            top = quad(P(-hw, 0.9), P(0, 0.2), P(hw, 0.9), 4)
            jaw = quad(P(hw, 0.9), P(hw * 0.95, -dp), P(0, -dp), 4) + quad(P(0, -dp), P(-hw * 0.95, -dp), P(-hw, 0.9), 4)
            cv.shape(top + jaw, dark, 0 if not small else 1, only_grp=G_HEAD)
            if not small:
                t = P(0, -dp + 0.7)
                cv.ellipse(t[0], t[1], hw * 0.62, dp * 0.36, dark, 3, rot=h.rot, only=dark)
                if kind == "grin":
                    cv.shape(top + [P(hw, 0.9), P(hw * 0.8, -0.5), P(-hw * 0.8, -0.5)], self.m("white"), 3, only=dark)
        elif kind in ("sleep", "o"):
            rx, ry = {"sleep": (1.0, 1.1), "o": (1.3, 1.7)}[kind]
            c = P(0, -0.4)
            cv.ellipse(c[0], c[1], cv.thin(rx, 0.8), cv.thin(ry, 0.8), dark, 1, rot=h.rot, only=skin)
        elif kind == "cat":
            cv.curve(P(-2.8, 0.5), P(-1.5, -2.0), P(0, 0.2), dark, 0, width=0.45, only=skin)
            cv.curve(P(0, 0.2), P(1.5, -2.0), P(2.8, 0.5), dark, 0, width=0.45, only=skin)
        elif kind == "flat":
            cv.stroke([P(-1.4, 0), P(1.4, 0)], dark, 0, width=0.4, only=skin)
        elif kind == "frown":
            cv.curve(P(-1.9, -1.0), P(0, 0.9), P(1.9, -1.0), dark, 0, width=0.45, only=skin)
        elif kind == "smile":
            cv.curve(P(-2.5, 0.6), P(0, -1.9), P(2.5, 0.6), dark, 0, width=0.45, only=skin)
        else:  # small
            cv.curve(P(-1.5, 0.3), P(0, -1.0), P(1.5, 0.3), dark, 0, width=0.45, only=skin)

    def face_fx(self, cv: Canvas, rig: Rig) -> None:
        fx = rig.expr.fx
        if not fx:
            return
        h = rig.head
        if fx == "sparkle":
            self.sparkle(cv, h.pt(rig.fx + 21.0, 15.0), 3.2)
            self.sparkle(cv, h.pt(rig.fx + 25.0, 9.5), 1.8)
        elif fx == "sweat":
            c = h.pt(rig.fx + 18.0, 8.0)
            cv.lock((c[0], c[1] + 3.4), (c[0] + 0.4, c[1]), (c[0], c[1] - 2.0), 0.3, 1.5, self.m("tear"), 3, n=4)
        elif fx == "anger":
            c = h.pt(rig.fx + 15.0, 14.0)
            m = self.m("anger")
            for a in (0.4, 0.4 + math.pi / 2, 0.4 + math.pi, 0.4 + 1.5 * math.pi):
                p0 = (c[0] + math.cos(a) * 1.2, c[1] + math.sin(a) * 1.2)
                p1 = (c[0] + math.cos(a + 0.5) * 3.4, c[1] + math.sin(a + 0.5) * 3.4)
                cv.stroke([p0, p1], m, 2, width=0.9)

    def sparkle(self, cv: Canvas, c: Point, r: float, mat: str = "glow", shade: int = 3) -> None:
        """Four-point star."""
        k = 0.20
        pts = [
            (c[0], c[1] + r), (c[0] + r * k, c[1] + r * k), (c[0] + r, c[1]), (c[0] + r * k, c[1] - r * k),
            (c[0], c[1] - r), (c[0] - r * k, c[1] - r * k), (c[0] - r, c[1]), (c[0] - r * k, c[1] + r * k),
        ]
        cv.poly(pts, self.m(mat), shade, r=cv.thin(0.0, 0.3))

    # ================================================================== hair toolkit
    @staticmethod
    def lock_edge(a: Point, tip: Point, b: Point, n: int = 5) -> Tuple[List[Point], List[Point]]:
        """The two edges of one pointed lock between the notches `a` and `b`.

        The side a lock sweeps towards is hollow and the other one full, which is what makes a
        row of points read as hair rather than as teeth.
        """
        lean = tip[0] - 0.5 * (a[0] + b[0])
        span = max(1e-3, abs(b[0] - a[0]))
        k = max(-1.0, min(1.0, lean / span * 1.8))

        def ctrl(p: Point, full: float) -> Point:  # full: +1 bulging .. -1 hollow
            along, down = 0.36 - 0.26 * full, 0.52 + 0.16 * full
            return (p[0] + (tip[0] - p[0]) * along, p[1] + (tip[1] - p[1]) * down)

        s = 1.0 if b[0] >= a[0] else -1.0
        return quad(a, ctrl(a, k * s), tip, n), quad(tip, ctrl(b, -k * s), b, n)

    def locks(self, cv: Canvas, edge: Sequence[Point], crown: Point, mat: int, grp: int, reach: float = 0.5,
              shade: bool = True) -> None:
        """Shadow side and strand lines for a zigzag of notch, tip, notch, ... already filled."""
        ld = cv.light_dir
        small = cv.scale < 0.75
        for i in range(1, len(edge) - 1, 2):
            a, tip, b = edge[i - 1], edge[i], edge[i + 1]
            down, up = self.lock_edge(a, tip, b)
            if shade and not small:
                # The side away from the light, as a crescent that runs into the tip.
                left = a[0] < b[0]
                dark = (down + [tip]) if (ld > 0) == left else ([tip] + up + [b])[::-1]
                root = dark[0]
                other = b if root == a else a
                mid = (root[0] + (other[0] - root[0]) * 0.40, root[1] + (other[1] - root[1]) * 0.40)
                high = (root[0] + (crown[0] - root[0]) * 0.22, root[1] + (crown[1] - root[1]) * 0.22)
                inner = quad(tip, (tip[0] + (mid[0] - tip[0]) * 0.72, tip[1] + (mid[1] - tip[1]) * 0.40), high, 5)
                cv.tone_shape(dark + inner, -1, mats=mat, grps=grp)
        for i in range(2, len(edge) - 1, 2):
            p = edge[i]
            k = reach * (0.72 + 0.28 * ((i // 2) % 2))
            q = (p[0] + (crown[0] - p[0]) * k, p[1] + (crown[1] - p[1]) * k)
            bow = (p[0] + (crown[0] - p[0]) * k * 0.30, p[1] + (crown[1] - p[1]) * k * 0.62)
            line = bezier(p, bow, q, 7)
            if not small:
                cv.tone_ribbon(line, np.maximum(taper(0.9, 0.05, 7), 0.02), mats=mat, grps=grp, set_to=1)
            if small:
                cv.tone_ribbon(line[:6], np.full(6, cv.thin(0.0, 0.45)), mats=mat, grps=grp, set_to=1)
            else:
                cv.tone_ribbon(line[:4], np.maximum(taper(0.55, 0.05, 7)[:4], cv.thin(0.0, 0.42)), mats=mat, grps=grp,
                               set_to=0)

    def fringe(self, cv: Canvas, rig: Rig, line: Optional[Sequence[Point]] = None, mat: str = "hair",
               volume: float = 2.4, part: float = -3.0, shine: bool = True,
               spikes: Sequence[Tuple[float, float, float]] = ()) -> None:
        """Crown and fringe as one shape: the skull's arc on top, a row of locks below.

        `spikes` breaks up the arc for unruly hair: (angle in degrees, length, sweep), where the
        sweep moves the tip along the arc.
        """
        h = rig.head
        m = self.m(mat)
        R = self.head_r
        tn = rig.turn
        sw = rig.sway * 0.22
        cx, cy = -1.2 * tn, 1.6
        rx, ry = R + volume * 0.75, R + volume

        def at(p: Point, tip: bool) -> Point:
            x = p[0] * (1.0 - 0.10 * tn * (1.0 if p[0] > 0 else 0.2)) + rig.fx * (1.0 - abs(p[0]) / 34.0)
            return h.pt(x + (sw if tip else 0.0), p[1])

        src = list(line if line is not None else self.fringe_line)
        edge = [at(p, i % 2 == 1) for i, p in enumerate(src)]
        zig: List[Point] = []
        for i in range(1, len(edge) - 1, 2):
            down, up = self.lock_edge(edge[i - 1], edge[i], edge[i + 1])
            zig += down + up
        zig.append(edge[-1])
        a0 = math.asin(max(-1.0, min(1.0, (src[-1][1] - cy) / ry)))
        a1 = math.pi - math.asin(max(-1.0, min(1.0, (src[0][1] - cy) / ry)))

        def rim(a: float, lift: float = 0.0) -> Point:
            return h.pt(cx + math.cos(a) * (rx + lift), cy + math.sin(a) * (ry + lift))

        arc: List[Point] = []
        at_ = a0
        for deg, ln, sweep in sorted(spikes):
            a = math.radians(deg)
            arc += [rim(x) for x in np.linspace(at_, a - 0.17, max(2, int((a - at_) * 8)))]
            tip = rim(a + math.radians(sweep), ln)
            hollow = 1.0 if sweep > 0 else -1.0
            arc += quad(rim(a - 0.17), rim(a - 0.02 + 0.08 * hollow, ln * 0.30), tip, 5)
            arc += quad(tip, rim(a + 0.02 + 0.08 * hollow, ln * 0.30), rim(a + 0.17), 5)
            at_ = a + 0.17
        arc += [rim(x) for x in np.linspace(at_, a1, max(3, int((a1 - at_) * 8)))]
        cv.shape(zig + arc, m, 2, grp=G_HAIR_F, form=1.0, bevel=7.0, cast=2.0, lo=-0.50, hi=9.0)
        crown = h.pt(rig.fx * 0.5 + part, cy + ry * 0.94)
        self.locks(cv, edge, crown, m, G_HAIR_F, reach=0.62)
        if shine:
            self.shine(cv, rig, m)

    def shine(self, cv: Canvas, rig: Rig, m: int, y: float = 13.6, span: float = 13.0) -> None:
        """The 'angel ring': a band of light across the crown, broken up along the strands."""
        h = rig.head
        ld = cv.light_dir
        x0 = rig.fx * 0.45 + ld * 2.0
        teeth = (1.2, 3.4, 1.6, 4.4, 2.0, 5.0, 1.8, 3.8, 1.4, 2.6, 1.0)
        n = len(teeth) - 1

        def arc(k: float, dy: float) -> Point:
            u = 2.0 * k - 1.0
            return h.pt(x0 + u * span, y - 3.6 * u * u + dy)

        if cv.scale < 0.6:
            cv.tone_curve(arc(0.2, 0), arc(0.5, 0.6), arc(0.8, 0), 1, width=1.2, mats=m, grps=G_HAIR_F)
            return
        upper = [arc(i / n, 0.9 + 0.55 * teeth[-1 - i] * 0.6) for i in range(n + 1)]
        lower = [arc(i / n, -0.5 * teeth[i]) for i in range(n, -1, -1)]
        cv.tone_shape(upper + lower, mats=m, grps=G_HAIR_F, set_to=3)
        a, b = (5, 9) if ld > 0 else (1, 5)
        core_u = [arc(i / n, 0.5 + 0.18 * teeth[-1 - i]) for i in range(a, b + 1)]
        core_l = [arc(i / n, 0.2 - 0.26 * teeth[i]) for i in range(b, a - 1, -1)]
        cv.tone_shape(core_u + core_l, mats=m, grps=G_HAIR_F, set_to=4)

    def side_locks(self, cv: Canvas, rig: Rig, length: float = 24.0, width: float = 4.6, mat: str = "hair",
                   near: bool = True, far: bool = True, curl: float = 1.6, y: float = 7.0, inset: float = 0.0) -> None:
        """Tapering locks that frame the face and fall past the cheeks."""
        h = rig.head
        for on, side in ((near, -1), (far, 1)):
            if not on:
                continue
            x = side * (20.4 - inset - (1.6 * rig.turn if side > 0 else 0.0)) + rig.fx * 0.35
            ln = length if side < 0 else length * 0.94
            self.tress(cv, rig, h.pt(x, y), ln, width, angle=0.0, curl=side * curl, mat=mat, grp=G_HAIR_F,
                       sway_k=0.7, cast=1.3, flip=side, split=0.0)

    def tress(self, cv: Canvas, rig: Rig, anchor: Point, length: float, width: float, angle: float = 0.0,
              curl: float = 0.0, mat: str = "hair", grp: int = G_HAIR_B, shade: int = 2, sway_k: float = 1.3,
              cast: float = 0.0, flip: int = 1, split: float = 0.55, wave: float = 0.0, root: float = 0.5,
              strands: bool = True) -> List[Point]:
        """One thick pointed lock along a swinging centre line; `split` adds a second, shorter tip."""
        m = self.m(mat)
        n = 9
        t = np.linspace(0.0, 1.0, n + 1)
        base = hang(anchor, length, n=n, sway=rig.sway * sway_k, bounce=rig.bounce, curl=curl, angle=angle)
        if wave:
            base = base + np.stack([wave * np.sin(t * 2.0 * math.pi) * t, np.zeros(n + 1)], axis=1)
        d = np.gradient(base, axis=0)
        d /= np.maximum(np.hypot(d[:, 0], d[:, 1]), 1e-6)[:, None]
        nx, ny = -d[:, 1], d[:, 0]  # left of the direction of travel

        def outline(w: np.ndarray, shift: float, end: float) -> List[Point]:
            c = base + np.stack([nx, ny], axis=1) * (shift * t**1.5)[:, None]
            keep = t <= end + 1e-6
            lft = [(float(p[0] + a * k), float(p[1] + b * k)) for p, a, b, k in zip(c[keep], nx, ny, w)]
            rgt = [(float(p[0] - a * k), float(p[1] - b * k)) for p, a, b, k in zip(c[keep], nx, ny, w)]
            return spline(lft + rgt[-2::-1], closed=False, n=3)

        def profile(w: float, end: float) -> np.ndarray:
            u = np.minimum(t / end, 1.0)
            return w * (root + (1.0 - root) * np.sin(np.minimum(u * 1.9, 1.0) * math.pi / 2)) * (1.0 - u**2.6) * 0.5

        if split > 0.0:
            cv.shape(outline(profile(width * 0.72, 0.80), flip * width * 0.62 * split, 0.80), m, max(0, shade - 1), grp=grp,
                     form=1.0, bevel=width * 0.30, lo=-0.3, hi=9.0)
        cv.shape(outline(profile(width, 1.0), 0.0, 1.0), m, shade, grp=grp, form=1.0, bevel=width * 0.34, cast=cast,
                 lo=-0.12, hi=9.0)
        pts = [(float(p[0]), float(p[1])) for p in base]
        if strands and cv.scale >= 0.75 and width > 3.0:
            w = profile(width, 1.0)
            for off_, a, b in ((-0.28, 1, 7), (0.30, 3, 8)):
                ln = np.asarray([[base[i][0] + nx[i] * w[i] * 2 * off_, base[i][1] + ny[i] * w[i] * 2 * off_]
                                 for i in range(a, b + 1)], dtype=np.float32)
                cv.tone_ribbon(ln, np.full(len(ln), cv.thin(0.0, 0.45), dtype=np.float32), mats=m, grps=grp,
                               set_to=1)
        return pts

    def mane(self, cv: Canvas, rig: Rig, length: float = 34.0, top: float = 20.0, mid: float = 23.0,
             bottom: float = 19.0, tips: int = 6, depth: float = 8.0, wave: float = 0.8, mat: str = "hair",
             y0: float = 8.0, shade: int = 2, wisps: bool = True) -> None:
        """Long loose hair behind the body: one flowing silhouette ending in pointed locks."""
        h = rig.head
        m = self.m(mat)
        c = h.pt(-1.5 * rig.turn, y0)

        def w(t: float) -> float:
            return (1 - t) ** 2 * top + 2 * (1 - t) * t * (2.0 * mid - 0.5 * (top + bottom)) + t * t * bottom

        def at(side: float, t: float, drop: float = 0.0) -> Point:
            """side -1..1 across the hair, t 0..1 down its length."""
            r = h.pt(-1.5 * rig.turn + side * top, y0)
            k = (1.0 - min(1.0, t)) ** 2
            x = c[0] + side * w(min(1.0, t)) + rig.sway * 1.5 * t * t + wave * math.sin(t * 5.2 + 0.6) * (0.4 + t)
            yy = c[1] - length * t + rig.bounce * t * t - drop
            return (x + (r[0] - c[0] - side * top) * k, yy + (r[1] - c[1]) * k)

        jit = (0.0, 2.6, -1.0, 3.4, 0.4, 2.0, -0.6, 3.0, 0.8)
        edge: List[Point] = [at(-1.0, 0.80)]
        for i in range(tips):
            s0 = -1.0 + 2.0 * (i + 0.5) / tips
            sweep = 0.55 / tips * (-1.0 if s0 < 0 else 1.0)
            edge.append(at(s0 + sweep, 1.0, drop=jit[i % len(jit)] - 3.0 * abs(s0)))
            edge.append(at(-1.0 + 2.0 * (i + 1) / tips, 0.80 if i == tips - 1 else 1.0, drop=-depth * (0.8 + 0.1 * (i % 3))
                           if i < tips - 1 else 0.0))
        zig: List[Point] = []
        for i in range(1, len(edge) - 1, 2):
            down, up = self.lock_edge(edge[i - 1], edge[i], edge[i + 1])
            zig += down + up
        zig.append(edge[-1])
        ts = (0.0, 0.16, 0.32, 0.48, 0.64)
        left = [at(-1.0, t) for t in ts]
        right = [at(1.0, t) for t in reversed(ts)]
        if wisps:
            for side in (-1, 1):
                a = at(side * 0.86, 0.46)
                self.tress(cv, rig, a, length * 0.40, 4.6, angle=side * 0.26, curl=side * 1.4, mat=mat, shade=shade,
                           sway_k=1.0, split=0.0, strands=False)
        cv.shape(left + zig + right, m, shade, grp=G_HAIR_B, form=1.0, bevel=5.0, lo=-0.20, hi=9.0)
        # Everything under the head and behind the neck lies in shadow.
        cv.tone_ellipse(rig.neck[0], rig.neck[1] - 1.0, bottom * 0.72, 15.0, -1, mats=m, grps=G_HAIR_B)
        self.locks(cv, edge, h.pt(0.0, y0 + 6.0), m, G_HAIR_B, reach=0.42)

    def bob(self, cv: Canvas, rig: Rig, drop: float = 17.0, width: float = 22.5, tips: int = 5, mat: str = "hair",
            flick: float = 1.6, shade: int = 1) -> None:
        """Short hair behind the head, ending in points around the nape."""
        h = rig.head
        m = self.m(mat)
        cx = -2.0 * rig.turn
        sw = rig.sway * 0.35
        edge: List[Point] = [h.pt(cx - width, -2.0)]
        jit = (0.0, 1.6, -0.6, 1.8, 0.2, 1.2, -0.4)
        for i in range(tips):
            k = -1.0 + 2.0 * (i + 0.5) / tips
            edge.append(h.pt(cx + k * width * 0.98 + flick * (1 if k > 0 else -1) + sw, -drop - jit[i % 7] + 5.0 * k * k))
            k = -1.0 + 2.0 * (i + 1) / tips
            edge.append(h.pt(cx + k * width * (1.0 if i == tips - 1 else 0.92), -2.0 if i == tips - 1 else -drop + 6.0))
        zig: List[Point] = []
        for i in range(1, len(edge) - 1, 2):
            down, up = self.lock_edge(edge[i - 1], edge[i], edge[i + 1])
            zig += down + up
        zig.append(edge[-1])
        arc = [h.pt(cx + math.cos(a) * (width + 0.6), 2.0 + math.sin(a) * width) for a in np.linspace(0.0, math.pi, 14)]
        cv.shape(zig + arc, m, shade, grp=G_HAIR_B, form=1.0, bevel=4.5, lo=-0.3, hi=9.0)
        self.locks(cv, edge, h.pt(cx, 8.0), m, G_HAIR_B, reach=0.4)

    def tufts(self, cv: Canvas, rig: Rig, spec: Sequence[Tuple[float, float, float]], mat: str = "hair",
              grp: int = G_HAIR_B, shade: int = 2, bend: float = 0.30, root: float = 0.80) -> None:
        """Pointed locks standing off the skull: (angle in degrees, length, width); 90 is straight up."""
        h = rig.head
        R = self.head_r
        m = self.m(mat)
        cx, cy = -1.2 * rig.turn, 1.6
        for deg, ln, wd in spec:
            a = math.radians(deg)
            da = wd / R * 0.5
            b = bend * (1.0 if deg > 90 else -1.0)
            tip = h.pt(cx + math.cos(a + b * 0.6) * (R + ln) + rig.sway * 0.3, cy + math.sin(a + b * 0.6) * (R + ln))
            r0 = R * root

            def on(ang: float, r: float) -> Point:
                return h.pt(cx + math.cos(ang) * r, cy + math.sin(ang) * r)

            e1 = quad(on(a - da, r0), on(a - da * 0.7, R + ln * 0.45), tip, 5)
            e2 = quad(tip, on(a + da * (0.7 if b < 0 else 1.1), R + ln * 0.35), on(a + da, r0), 5)
            cv.shape(e1 + e2 + [on(a + da, r0)], m, shade, grp=grp, form=1.0, bevel=wd * 0.30, lo=-0.15, hi=9.0)

    def ahoge(self, cv: Canvas, rig: Rig, x: float = 0.0, size: float = 9.0, lean: float = 1.0, mat: str = "hair") -> None:
        """The stray lock that bobs on top of the head."""
        h = rig.head
        R = self.head_r
        a = h.pt(x + rig.fx * 0.3, R + 2.6)
        s = lean * size
        tip = h.pt(x + s * 0.95 + rig.sway * 0.9, R + 3.0 + size * 0.52 + rig.bounce * 0.5)
        up = h.pt(x + s * 0.10, R + 4.0 + size * 1.05)
        in_ = h.pt(x + s * 0.38, R + 2.4 + size * 0.62)
        b = h.pt(x + lean * 2.6 + rig.fx * 0.3, R + 2.2)
        cv.shape(quad(a, up, tip, 6) + quad(tip, in_, b, 6) + [b], self.m(mat), 2, grp=G_HAIR_F, form=1.0, bevel=1.2,
                 lo=-0.2, hi=9.0)

    # ================================================================== accessory toolkit
    def animal_ears(self, cv: Canvas, rig: Rig, mat: str, inner: str, height: float = 14.0, width: float = 13.0,
                    spread: float = 13.0, twitch: float = 0.0, splay: float = 0.24, fluff: Optional[str] = None) -> None:
        """Curved upright ears (fox, cat) with a soft inside."""
        h = rig.head
        R = self.head_r
        for side in (-1, 1):
            k = 1.0 if side < 0 else 0.92 * rig.far + 0.08
            bx = side * spread * (1.0 if side < 0 else 0.94) + rig.fx * 0.25
            by = R + 2.4 - 0.030 * bx * bx
            tw = twitch if side > 0 else -twitch * 0.5
            f = Frame(h.pt(bx, by - 1.0), h.rot - side * splay - tw * 0.35)
            w = width * k * 0.5
            tip = f.pt(side * 0.8, height - abs(tw) * 1.5)
            lo_, hi_ = f.pt(-w, -2.2), f.pt(w, -2.2)
            e = quad(lo_, f.pt(-w * 0.92, height * 0.52), tip, 6) + quad(tip, f.pt(w * 0.92, height * 0.52), hi_, 6) + [hi_]
            cv.shape(e, self.m(mat), 2, grp=G_HAT, form=1.0, bevel=2.2, cast=0.8, hi=0.8)
            wi = w * 0.58
            itip = f.pt(side * 0.6, height * 0.76)
            il, ir = f.pt(-wi, -1.6), f.pt(wi, -1.6)
            ie = quad(il, f.pt(-wi * 0.92, height * 0.42), itip, 5) + quad(itip, f.pt(wi * 0.92, height * 0.42), ir, 5) + [ir]
            cv.shape(ie, self.m(inner), 2, only=self.m(mat))
            cv.tone_shape([itip, f.pt(-side * wi * 0.2, height * 0.3), f.pt(side * wi, -1.6), f.pt(side * wi * 0.9, height * 0.4)],
                          -1, mats=self.m(inner))
            if fluff:  # tufts of hair at the root of the ear
                fm = self.m(fluff)
                for dx, l_ in ((-0.55, 0.36), (0.0, 0.48), (0.5, 0.34)):
                    p = f.pt(dx * w - side * 0.6, -2.0)
                    cv.lock(p, f.pt(dx * w, height * l_ * 0.6), f.pt(dx * w + side * 0.8, height * l_), 1.3, 0.2, fm, 3, n=4,
                            grp=G_HAT)

    def fluffy_tail(self, cv: Canvas, rig: Rig, mat: str, length: float = 34.0, fat: float = 9.0, wag: float = 0.0,
                    grp: int = G_TAIL, lift: float = 1.0) -> None:
        """A big brush tail that rises behind the body and ends in a soft point.

        The tip colour comes from the material's fade, so the tail is one shape.
        """
        a = rig.torso.pt(-1.5, 2.0)
        sw = rig.sway * 1.1 + wag
        p = [a, (a[0] - length * 0.40, a[1] - 4.5), (a[0] - length * 0.72 + sw * 0.4, a[1] + length * 0.12 * lift),
             (a[0] - length * 0.70 + sw * 0.8, a[1] + length * 0.52 * lift),
             (a[0] - length * 0.44 + sw * 1.2, a[1] + length * (0.92 * lift) + rig.bounce * 0.6)]
        c = np.asarray(spline(p, n=5), dtype=np.float64)
        t = np.linspace(0.0, 1.0, len(c))
        d = np.gradient(c, axis=0)
        d /= np.maximum(np.hypot(d[:, 0], d[:, 1]), 1e-6)[:, None]
        wd = fat * (0.20 + 0.80 * np.sin(np.minimum(t * 1.45, 1.0) * math.pi / 2) ** 1.4) * (1.0 - t**3.2)
        lft = [(float(q[0] - e[1] * k), float(q[1] + e[0] * k)) for q, e, k in zip(c, d, wd)]
        rgt = [(float(q[0] + e[1] * k), float(q[1] - e[0] * k)) for q, e, k in zip(c, d, wd)]
        m = self.m(mat)
        cv.shape(lft + rgt[-2::-1], m, 2, grp=grp, form=1.0, bevel=fat * 0.62, lo=-0.24, hi=0.86)
        if cv.scale >= 0.75:  # fur: a few licks along the outer edge
            for i in (8, 12, 15):
                if i < len(c) - 3:
                    q0, q1 = lft[i], c[i + 3]
                    mid = (q0[0] * 0.45 + c[i][0] * 0.55, q0[1] * 0.45 + c[i][1] * 0.55)
                    cv.tone_curve((float(c[i - 2][0]), float(c[i - 2][1])), mid, (float(q1[0] * 0.5 + lft[i + 3][0] * 0.5),
                                  float(q1[1] * 0.5 + lft[i + 3][1] * 0.5)), -1, width=0.5, mats=m, grps=grp)
        cv.fade(m, a[1] + length * 0.42 * lift, a[1] + length * 0.66 * lift)

    def cape(self, cv: Canvas, rig: Rig, mat: str, length: float = 34.0, width: float = 13.0, shade: int = 2,
             flutter: float = 1.0, lining: Optional[str] = None) -> None:
        """A cloak hanging from the shoulders behind the body."""
        top_l = (rig.sh_n[0] - 1.0, rig.sh_n[1] + 2.4)
        top_r = (rig.sh_f[0] + 1.0, rig.sh_f[1] + 2.4)
        sw = rig.sway * flutter
        yb = max(1.6, top_l[1] - length) + abs(rig.bounce) * 0.4
        xl, xr = rig.hip[0] - width + sw * 1.3, rig.hip[0] + width * (0.4 + 0.6 * rig.far) + sw * 0.8
        n = 5
        hem: List[Point] = []
        for i in range(n):
            x0, x1 = xl + (xr - xl) * i / n, xl + (xr - xl) * (i + 1) / n
            hem += quad((x0, yb + 0.9), ((x0 + x1) * 0.5, yb - 1.8), (x1, yb + 0.9), 4)
        hem.append((xr, yb + 0.9))
        left = quad(top_l, (top_l[0] - 5.0 + sw * 0.3, (top_l[1] + yb) * 0.55), (xl, yb + 0.9), 6)
        right = quad((xr, yb + 0.9), (top_r[0] + 4.4 + sw * 0.3, (top_r[1] + yb) * 0.55), top_r, 6)
        m = self.m(lining or mat)
        cv.shape(left + hem + right + [top_r], m, shade, grp=G_BACK, form=1.0, bevel=3.4, hi=0.9)
        for k in (0.2, 0.4, 0.6, 0.8):
            t = (top_l[0] + (top_r[0] - top_l[0]) * k, top_l[1] - 8.0)
            b = (xl + (xr - xl) * k, yb + 1.0)
            cv.tone_curve(t, ((t[0] + b[0]) * 0.5 + sw * 0.3, (t[1] + b[1]) * 0.5), b, -1, width=0.9, mats=m, grps=G_BACK)

    def scarf_wrap(self, cv: Canvas, rig: Rig, mat: str, r: float = 3.2, w: float = 7.4) -> None:
        """A thick scarf loop around the neck, the chin sinking into it (draw from `collar`)."""
        n = rig.neck
        m = self.m(mat)
        pts = spline([(n[0] - w, n[1] - 0.6), (n[0] - w * 0.9, n[1] + r * 0.9), (n[0], n[1] + r * 1.15),
                      (n[0] + w * 0.86 * rig.far, n[1] + r * 0.9), (n[0] + w * rig.far, n[1] - 0.8),
                      (n[0] + w * 0.6 * rig.far, n[1] - r * 1.1), (n[0], n[1] - r * 1.45), (n[0] - w * 0.6, n[1] - r * 1.0)],
                     closed=True, n=4)
        cv.shape(pts, m, 2, grp=G_EXTRA, form=1.0, bevel=2.2, cast=1.2)
        cv.tone_curve((n[0] - w * 0.8, n[1] + 0.4), (n[0], n[1] - r * 1.1), (n[0] + w * 0.8 * rig.far, n[1] + 0.8), -1,
                      width=0.6, mats=m, grps=G_EXTRA)

    def scarf_tails(self, cv: Canvas, rig: Rig, mat: str, length: float = 26.0, width: float = 6.0,
                    angle: float = -1.15, n: int = 2, flap: float = 0.0) -> None:
        """Scarf ends streaming out behind the neck (draw from `back`)."""
        m = self.m(mat)
        for i in reversed(range(n)):
            a = (rig.neck[0] - 3.0, rig.neck[1] - 0.6)
            ang = angle - i * 0.34 + flap * (0.12 if i else -0.10) + rig.sway * 0.05
            ln = length * (1.0 - 0.20 * i)
            ux, uy = math.sin(ang), -math.cos(ang)
            nx, ny = -uy, ux
            top: List[Point] = []
            bot: List[Point] = []
            for j in range(9):
                t = j / 8.0
                wob = math.sin(t * 5.4 + flap * 1.6 + i * 1.7) * 2.1 * t + rig.sway * 0.7 * t * t
                c = (a[0] + ux * ln * t + nx * wob, a[1] + uy * ln * t + ny * wob + rig.bounce * t * t * 0.7 - 3.0 * t * t)
                k = width * 0.5 * (0.55 + 0.55 * t)
                top.append((c[0] + nx * k, c[1] + ny * k))
                bot.append((c[0] - nx * k, c[1] - ny * k))
            end = (0.5 * (top[-1][0] + bot[-1][0]) - ux * 3.0, 0.5 * (top[-1][1] + bot[-1][1]) - uy * 3.0)
            cv.shape(top + [end] + bot[::-1], m, 1 if i else 2, grp=G_BACK, form=1.0, bevel=2.0, lo=-0.2, hi=0.85)
            for k0, k1 in ((3, 5), (6, 8)):
                cv.tone_shape([top[k0], top[k1], bot[k1], bot[k0]], -1, mats=m, grps=G_BACK)

    def bow(self, cv: Canvas, c: Point, size: float, mat: str, rot: float = 0.0, grp: int = G_EXTRA,
            shade: int = 2, tails: float = 0.0) -> None:
        """A ribbon bow with full loops, a knot, and optional hanging ends."""
        f = Frame(c, rot)
        m = self.m(mat)
        s = size
        if tails > 0.0:
            for side in (-1, 1):
                cv.shape([f.pt(0, 0), f.pt(side * s * 0.75, -tails * 0.92), f.pt(side * s * 0.52, -tails * 0.80),
                          f.pt(side * s * 0.26, -tails), f.pt(side * -s * 0.05, -s * 0.2)], m, max(1, shade - 1), grp=grp,
                         form=1.0, bevel=1.0)
        for side in (-1, 1):
            loop = quad(f.pt(0, 0.14 * s), f.pt(side * s * 0.62, s * 0.92), f.pt(side * s * 1.12, s * 0.50), 5) \
                + quad(f.pt(side * s * 1.12, s * 0.50), f.pt(side * s * 1.22, -s * 0.12), f.pt(side * s * 0.98, -s * 0.50), 4) \
                + quad(f.pt(side * s * 0.98, -s * 0.50), f.pt(side * s * 0.5, -s * 0.55), f.pt(0, -0.14 * s), 4)
            cv.shape(loop, m, shade, grp=grp, form=1.0, bevel=s * 0.34, hi=0.8, cast=0.6)
            if cv.scale >= 0.8:
                cv.tone_curve(f.pt(side * s * 0.18, 0), f.pt(side * s * 0.45, s * 0.12), f.pt(side * s * 0.72, s * 0.05), -1,
                              width=0.5, mats=m, grps=grp)
        cv.ellipse(c[0], c[1], s * 0.26, s * 0.30, m, shade, rot=rot, grp=grp + 20, form=1.0, bevel=s * 0.2)

    def rod(self, cv: Canvas, hand: Point, direction: float, up: float, down: float, mat: str,
            r: float = 0.8, shade: int = 2, grp: int = G_PROP, **kw: object) -> Tuple[Point, Point]:
        """A straight held shaft. `direction` is measured from straight up, + toward +x.

        Returns (tip, butt)."""
        dx, dy = math.sin(direction), math.cos(direction)
        tip = (hand[0] + dx * up, hand[1] + dy * up)
        butt = (hand[0] - dx * down, hand[1] - dy * down)
        cv.capsule(butt, tip, cv.thin(r), cv.thin(r), self.m(mat), shade, grp=grp, **kw)  # type: ignore[arg-type]
        return tip, butt

    def grip(self, cv: Canvas, hand: Point, shade: int = 2) -> None:
        """Fingers closing over a prop that was just drawn on top of the hand."""
        cv.ellipse(hand[0], hand[1], self.hand_r * 0.95, self.hand_r * 0.85, self.m("skin"), shade, grp=G_HAND, form=0.8,
                   bevel=1.5, hi=0.9)

    def wide_sleeve(self, cv: Canvas, rig: Rig, sh: Point, el: Point, hand: Point, mat: str, drop: float = 9.0,
                    base: int = 2, grp: int = G_ARM_N, trim: Optional[str] = None) -> None:
        """A kimono sleeve: a bag of cloth that hangs from the forearm and opens at the wrist."""
        sw = rig.sway * 0.6
        dx, dy = hand[0] - el[0], hand[1] - el[1]
        ln = math.hypot(dx, dy) or 1.0
        ux, uy = dx / ln, dy / ln
        # The bag hangs down when the arm is level and trails off the wrist when it points down.
        level = abs(ux)
        side = 1.0 if ux > 0 else -1.0
        nx, ny = (uy, -ux) if ux >= 0 else (-uy, ux)
        w_up = (hand[0] - nx * 2.4, hand[1] - ny * 2.4)
        low = (hand[0] + nx * 2.4 - side * 1.0 * level + sw, hand[1] + ny * 2.4 - drop * (0.40 + 0.60 * level)
               + abs(rig.bounce) * 0.3)
        if level < 0.6:  # hanging arm: flare outwards instead
            out = drop * 0.36 * (1.0 - level)
            w_up = (w_up[0] - nx * out * 0.4 + ux, w_up[1] - ny * out * 0.4 + uy)
            low = (low[0] + nx * out, low[1] + ny * out)
        back = (el[0] + nx * 2.6 + sw * 0.5, el[1] + ny * 2.6 - drop * 0.30 * level)
        m = self.m(mat)
        top = (sh[0] - nx * 1.6, sh[1] - ny * 1.6)
        bot = (sh[0] + nx * 1.8, sh[1] + ny * 1.8 - 1.0)
        mouth_ = quad(w_up, (hand[0] + ux * 1.6, hand[1] + uy * 1.6 - 0.2 * drop), low, 4)
        pts = quad(top, (el[0] - nx * 2.9, el[1] - ny * 2.9), w_up, 6) + mouth_ + quad(low, back, bot, 7) + [bot]
        cv.shape(pts, m, base, grp=grp, form=1.0, bevel=2.6, cast=0.9 if base > 1 else 0.0, hi=0.85)
        if cv.scale >= 0.75:
            cv.tone_curve((el[0], el[1]), ((el[0] + back[0]) * 0.5, (el[1] + back[1]) * 0.5 - 1.0),
                          (low[0] * 0.55 + back[0] * 0.45, low[1] * 0.55 + back[1] * 0.45 + 1.2), -1, width=0.5, mats=m, grps=grp)
        if trim:
            cv.stroke(mouth_ + [low], self.m(trim), base, width=1.3, only=m, only_grp=grp)

    def stocking(self, cv: Canvas, far: bool, hipj: Point, knee: Point, cover: float, mat: str = "legwear",
                 band: Optional[str] = None) -> None:
        """Legwear reaching `cover` of the way up the thigh from the knee."""
        g = G_LEG_F if far else G_LEG_N
        r0, r1, _ = self.leg_r
        top = (knee[0] + (hipj[0] - knee[0]) * cover, knee[1] + (hipj[1] - knee[1]) * cover)
        ux, uy = knee[0] - hipj[0], knee[1] - hipj[1]
        ln = math.hypot(ux, uy) or 1.0
        ux, uy = ux / ln, uy / ln
        w = r0 + 1.5
        base = 1 if far else 2
        quad_ = [(top[0] - uy * w, top[1] + ux * w), (top[0] + uy * w, top[1] - ux * w),
                 (knee[0] + uy * w, knee[1] - ux * w), (knee[0] - uy * w, knee[1] + ux * w)]
        cv.poly(quad_, self.m(mat), base, only=self.m("skin"), only_grp=g)
        if band:
            b = 1.1
            cv.poly([quad_[0], quad_[1], (quad_[1][0] + ux * b, quad_[1][1] + uy * b),
                     (quad_[0][0] + ux * b, quad_[0][1] + uy * b)], self.m(band), base, only_grp=g)

    def band(self, cv: Canvas, rig: Rig, v0: float, v1: float, mat: str, shade: int = 2,
             grps: Sequence[int] = (G_TORSO, G_LOWER)) -> None:
        """A horizontal band (belt, obi, hem trim) painted across the torso between heights v0..v1."""
        t = rig.torso
        w = self.sh_w + 6.0
        m = self.m(mat)
        top = [t.pt(-w + 2.0 * w * i / 6, v1 + 0.55 * ((i - 3) / 3) ** 2) for i in range(7)]
        low = [t.pt(-w + 2.0 * w * i / 6, v0 + 0.55 * ((i - 3) / 3) ** 2) for i in range(6, -1, -1)]
        cv.shape(top + low, m, shade, only_grp=tuple(grps))
        edge = t.pt(-cv.light_dir * (self.waist_w + 0.5) * (1.0 if cv.light_dir > 0 else rig.far), (v0 + v1) * 0.5)
        cv.tone_ellipse(edge[0], edge[1], 2.0, (v1 - v0) * 0.8, -1, mats=m)

    def collar_cross(self, cv: Canvas, rig: Rig, mat: str, depth: float = 8.0, width: float = 1.4,
                     under: Optional[str] = None) -> None:
        """Kimono-style crossed collar."""
        t = rig.torso
        top = self.torso_len
        f = rig.far
        m = self.m(mat)
        cv.shape([t.pt(-3.4, top + 1.2), t.pt(0.5, top - depth * 0.62), t.pt(3.4 * f, top + 1.2)], self.m("skin"), 1,
                 only_grp=G_TORSO)
        if under:
            u = self.m(under)
            cv.stroke([t.pt(3.0 * f, top + 0.8), t.pt(0.2, top - depth * 0.66)], u, 2, width=width * 0.7, only_grp=G_TORSO)
        cv.stroke([t.pt(4.0 * f, top + 0.6), t.pt(-1.6, top - depth)], m, 1, width=width, only_grp=G_TORSO)
        cv.stroke([t.pt(-4.0, top + 0.6), t.pt(2.4 * f, top - depth)], m, 2, width=width, only_grp=G_TORSO)
