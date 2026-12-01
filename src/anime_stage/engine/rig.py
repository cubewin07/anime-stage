"""Bone hierarchy rig that composes indexed pixel parts into an indexed sprite canvas."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

from anime_stage.engine.palette import EMPTY, FIRST_MATERIAL, LINE, MaterialTable
from anime_stage.engine.parts import Part, PartLibrary

Point = Tuple[int, int]

SPRITE_SIZE = 64

# Sentinel meaning "use the bone's default part".
DEFAULT = "<default>"


@dataclass(frozen=True)
class Bone:
    """A node in the rig. Its part's pivot sits at the parent's `anchor` (+ offset)."""

    name: str
    parent: Optional[str] = None
    anchor: Optional[str] = None
    part: Optional[str] = None
    z: int = 0
    offset: Point = (0, 0)


@dataclass(frozen=True)
class BonePose:
    dx: int = 0
    dy: int = 0
    part: Optional[str] = DEFAULT  # None hides the part (children still attach)
    flip: bool = False
    z: Optional[int] = None


@dataclass
class Pose:
    bones: Dict[str, BonePose] = field(default_factory=dict)
    root: Point = (0, 0)

    def get(self, name: str) -> BonePose:
        return self.bones.get(name, _NEUTRAL)

    def with_bone(self, name: str, **changes: object) -> "Pose":
        cur = self.get(name)
        data = {
            "dx": cur.dx,
            "dy": cur.dy,
            "part": cur.part,
            "flip": cur.flip,
            "z": cur.z,
        }
        data.update(changes)
        new = dict(self.bones)
        new[name] = BonePose(**data)  # type: ignore[arg-type]
        return Pose(bones=new, root=self.root)

    def nudge(self, name: str, dx: int = 0, dy: int = 0) -> "Pose":
        cur = self.get(name)
        return self.with_bone(name, dx=cur.dx + dx, dy=cur.dy + dy)

    def key(self) -> Tuple:
        return (self.root, tuple(sorted((k, v.dx, v.dy, v.part, v.flip, v.z) for k, v in self.bones.items())))


_NEUTRAL = BonePose()


class Skeleton:
    """Ordered bones (parents before children) with a material table and part library."""

    def __init__(self, bones: Sequence[Bone]) -> None:
        self.bones: List[Bone] = list(bones)
        self._by_name: Dict[str, Bone] = {}
        for b in self.bones:
            if b.parent is not None and b.parent not in self._by_name:
                raise ValueError(f"Bone {b.name!r} declared before its parent {b.parent!r}")
            if b.name in self._by_name:
                raise ValueError(f"Duplicate bone {b.name!r}")
            self._by_name[b.name] = b

    def __contains__(self, name: str) -> bool:
        return name in self._by_name

    def bone(self, name: str) -> Bone:
        return self._by_name[name]

    def names(self) -> List[str]:
        return [b.name for b in self.bones]


@dataclass
class IndexedCanvas:
    """Indexed sprite: material id, shade index, and line-colour source material."""

    mat: np.ndarray
    shade: np.ndarray
    aux: np.ndarray

    @classmethod
    def blank(cls, h: int = SPRITE_SIZE, w: int = SPRITE_SIZE) -> "IndexedCanvas":
        z = lambda: np.zeros((h, w), dtype=np.uint8)  # noqa: E731
        return cls(z(), z(), z())

    @property
    def shape(self) -> Tuple[int, int]:
        return int(self.mat.shape[0]), int(self.mat.shape[1])

    def copy(self) -> "IndexedCanvas":
        return IndexedCanvas(self.mat.copy(), self.shade.copy(), self.aux.copy())

    def filled(self) -> np.ndarray:
        return self.mat != EMPTY

    def flipped(self) -> "IndexedCanvas":
        return IndexedCanvas(self.mat[:, ::-1].copy(), self.shade[:, ::-1].copy(), self.aux[:, ::-1].copy())


@dataclass
class Composed:
    canvas: IndexedCanvas
    points: Dict[str, Point]  # "bone" -> world pivot, "bone.anchor" -> world anchor


def _neighbour_material(mat: np.ndarray, mask: np.ndarray) -> np.ndarray:
    """For each pixel, a material id from a 4-neighbour inside `mask` (0 if none)."""
    out = np.zeros_like(mat)
    h, w = mat.shape
    src = np.where(mask, mat, 0)
    for sy, sx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
        shifted = np.zeros_like(src)
        ys = slice(max(0, sy), h + min(0, sy))
        yd = slice(max(0, -sy), h + min(0, -sy))
        xs = slice(max(0, sx), w + min(0, sx))
        xd = slice(max(0, -sx), w + min(0, -sx))
        shifted[yd, xd] = src[ys, xs]
        take = (out == 0) & (shifted != 0)
        out[take] = shifted[take]
    return out


def _dilate4(mask: np.ndarray) -> np.ndarray:
    d = mask.copy()
    d[1:, :] |= mask[:-1, :]
    d[:-1, :] |= mask[1:, :]
    d[:, 1:] |= mask[:, :-1]
    d[:, :-1] |= mask[:, 1:]
    return d


def _stamp(canvas: IndexedCanvas, part: Part, x0: int, y0: int) -> None:
    h, w = canvas.shape
    ph, pw = part.h, part.w
    cx0, cy0 = max(0, x0), max(0, y0)
    cx1, cy1 = min(w, x0 + pw), min(h, y0 + ph)
    if cx1 <= cx0 or cy1 <= cy0:
        return
    sx0, sy0 = cx0 - x0, cy0 - y0
    sx1, sy1 = sx0 + (cx1 - cx0), sy0 + (cy1 - cy0)
    pm = part.mat[sy0:sy1, sx0:sx1]
    ps = part.shade[sy0:sy1, sx0:sx1]
    region_m = canvas.mat[cy0:cy1, cx0:cx1]
    region_s = canvas.shade[cy0:cy1, cx0:cx1]
    region_a = canvas.aux[cy0:cy1, cx0:cx1]
    mask = pm != EMPTY

    if part.line:
        # Separation line where this part borders earlier, already-painted parts.
        pad = 1
        big = np.zeros((pm.shape[0] + 2 * pad, pm.shape[1] + 2 * pad), dtype=bool)
        big[pad:-pad, pad:-pad] = mask & (pm != LINE)
        ring_big = _dilate4(big) & ~big
        bx0, by0 = cx0 - pad, cy0 - pad
        # Clip the ring window to the canvas.
        rx0, ry0 = max(0, bx0), max(0, by0)
        rx1, ry1 = min(w, bx0 + big.shape[1]), min(h, by0 + big.shape[0])
        ring = ring_big[ry0 - by0 : ry1 - by0, rx0 - bx0 : rx1 - bx0]
        under = canvas.mat[ry0:ry1, rx0:rx1]
        hit = ring & (under >= FIRST_MATERIAL)
        if np.any(hit):
            mat_big = np.zeros_like(big, dtype=np.uint8)
            mat_big[pad:-pad, pad:-pad] = np.where(mask & (pm != LINE), pm, 0)
            src_big = _neighbour_material(mat_big, big)
            src = src_big[ry0 - by0 : ry1 - by0, rx0 - bx0 : rx1 - bx0]
            canvas.mat[ry0:ry1, rx0:rx1][hit] = LINE
            canvas.aux[ry0:ry1, rx0:rx1][hit] = src[hit]
            canvas.shade[ry0:ry1, rx0:rx1][hit] = 0

    region_m[mask] = pm[mask]
    region_s[mask] = ps[mask]
    region_a[mask] = 0


def compose(
    skeleton: Skeleton,
    library: PartLibrary,
    table: MaterialTable,
    pose: Pose,
    size: Tuple[int, int] = (SPRITE_SIZE, SPRITE_SIZE),
    origin: Optional[Point] = None,
) -> Composed:
    """Resolve bone transforms for `pose` and paint parts in z order onto an indexed canvas."""
    h, w = size
    ox, oy = origin if origin is not None else (w // 2, h - 2)
    ox += pose.root[0]
    oy += pose.root[1]

    world: Dict[str, Point] = {}
    placed: List[Tuple[int, int, Part, int, int]] = []  # (z, order, part, x0, y0)
    points: Dict[str, Point] = {}
    parts_by_bone: Dict[str, Tuple[Optional[Part], int, int]] = {}

    for order, bone in enumerate(skeleton.bones):
        bp = pose.get(bone.name)
        part_name = bone.part if bp.part == DEFAULT else bp.part
        part: Optional[Part] = None
        if part_name is not None:
            if not library.has(part_name):
                raise KeyError(f"Bone {bone.name!r}: part {part_name!r} missing from library")
            part = library.get_flipped(part_name, table) if bp.flip else library.get(part_name, table)

        if bone.parent is None:
            ax, ay = ox, oy
        else:
            ppart, px0, py0 = parts_by_bone[bone.parent]
            if ppart is None:
                ax, ay = world[bone.parent]
            else:
                lx, ly = ppart.anchor(bone.anchor)
                ax, ay = px0 + lx, py0 + ly
        wx = ax + bone.offset[0] + bp.dx
        wy = ay + bone.offset[1] + bp.dy
        world[bone.name] = (wx, wy)
        points[bone.name] = (wx, wy)

        if part is None:
            parts_by_bone[bone.name] = (None, wx, wy)
            continue
        x0 = wx - part.pivot[0]
        y0 = wy - part.pivot[1]
        parts_by_bone[bone.name] = (part, x0, y0)
        for aname, (lx, ly) in part.anchors.items():
            points[f"{bone.name}.{aname}"] = (x0 + lx, y0 + ly)
        z = bp.z if bp.z is not None else bone.z
        placed.append((z, order, part, x0, y0))

    canvas = IndexedCanvas.blank(h, w)
    for _, _, part, x0, y0 in sorted(placed, key=lambda p: (p[0], p[1])):
        _stamp(canvas, part, x0, y0)
    return Composed(canvas=canvas, points=points)
