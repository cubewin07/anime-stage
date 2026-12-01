"""Text-authored indexed pixel parts (`.parts` files) and a compiled part library.

File format
-----------
    // comment lines start with //
    [legend]
    a = hair:0          glyph = material:shade   (shade 0 darkest .. 4 brightest)

    [part head.front pivot=12,20 anchor.neck=12,21 mirror=x line=1]
    ..aabb..
    .abbbba.

A part block ends at a blank line or the next header. Built-in glyphs:
    .  transparent            o  explicit line pixel (coloured from neighbours)
    #  ink:1                  @  white:4 (eye highlight)
    _  transparent, and in a `base=` overlay also clears the inherited pixel

Header options:
    pivot=x,y         attach point placed at the parent bone's anchor (default: bottom centre)
    anchor.NAME=x,y   attach points for child bones
    mirror=x | x1     rows hold the left half; mirrored to the right (x1 shares the centre column)
    line=0|1          draw automatic separation lines where the part overlaps earlier parts
    base=OTHER        start from another part's pixels; `.` keeps, `_` clears, other glyphs paint
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

import numpy as np

from anime_stage.engine.palette import EMPTY, LINE, MaterialTable

Point = Tuple[int, int]

BUILTIN_GLYPHS: Dict[str, Tuple[str, int]] = {
    "#": ("ink", 1),
    "@": ("white", 4),
}
_CLEAR = "."
_ERASE = "_"
_LINE_GLYPH = "o"


@dataclass
class RawPart:
    name: str
    rows: List[str]
    legend: Dict[str, Tuple[str, int]]
    pivot: Optional[Point] = None
    anchors: Dict[str, Point] = field(default_factory=dict)
    line: bool = True
    base: Optional[str] = None
    source: str = "<memory>"

    @property
    def size(self) -> Tuple[int, int]:
        return len(self.rows), (len(self.rows[0]) if self.rows else 0)


@dataclass(frozen=True)
class Part:
    """A compiled part: material ids + shade indices, pivot and anchors."""

    name: str
    mat: np.ndarray  # (h, w) uint8 material id (0 = empty, 1 = line)
    shade: np.ndarray  # (h, w) uint8 0..4
    pivot: Point
    anchors: Dict[str, Point]
    line: bool = True

    @property
    def h(self) -> int:
        return int(self.mat.shape[0])

    @property
    def w(self) -> int:
        return int(self.mat.shape[1])

    def anchor(self, name: Optional[str]) -> Point:
        if name is None:
            return self.pivot
        return self.anchors.get(name, self.pivot)

    def flipped(self) -> "Part":
        """Mirror horizontally around the pixel grid; pivot/anchors follow."""
        w = self.w
        return Part(
            name=self.name + "~flip",
            mat=self.mat[:, ::-1].copy(),
            shade=self.shade[:, ::-1].copy(),
            pivot=(w - 1 - self.pivot[0], self.pivot[1]),
            anchors={k: (w - 1 - x, y) for k, (x, y) in self.anchors.items()},
            line=self.line,
        )


_HEADER_RE = re.compile(r"^\[(\w+)(?:\s+([^\]]*))?\]\s*$")


def _parse_point(text: str, where: str) -> Point:
    try:
        xs, ys = text.split(",")
        return int(xs), int(ys)
    except ValueError as exc:
        raise ValueError(f"{where}: bad point {text!r}") from exc


def _apply_mirror(rows: List[str], mode: str) -> List[str]:
    if mode == "x":
        return [r + r[::-1] for r in rows]
    if mode == "x1":
        return [r + r[-2::-1] for r in rows]
    raise ValueError(f"Unknown mirror mode {mode!r}")


def parse_parts(text: str, source: str = "<memory>") -> List[RawPart]:
    """Parse `.parts` text into raw (uncompiled) parts."""
    legend: Dict[str, Tuple[str, int]] = {}
    parts: List[RawPart] = []
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i].rstrip()
        i += 1
        if not line or line.lstrip().startswith("//"):
            continue
        m = _HEADER_RE.match(line.strip())
        if not m:
            raise ValueError(f"{source}:{i}: expected a [section] header, got {line!r}")
        kind, opts = m.group(1), (m.group(2) or "").split()
        block: List[str] = []
        while i < len(lines):
            row = lines[i].rstrip()
            if not row or _HEADER_RE.match(row.strip()):
                break
            i += 1
            if row.lstrip().startswith("//"):
                continue
            block.append(row.split("  //")[0].rstrip())

        if kind == "legend":
            for entry in block:
                for chunk in entry.split(";"):
                    chunk = chunk.strip()
                    if not chunk:
                        continue
                    glyph, _, spec = (s.strip() for s in chunk.partition("="))
                    mat, _, shade = spec.partition(":")
                    if len(glyph) != 1:
                        raise ValueError(f"{source}: legend glyph must be 1 char: {chunk!r}")
                    legend[glyph] = (mat.strip(), int(shade or 2))
            continue

        if kind != "part" or not opts:
            raise ValueError(f"{source}:{i}: unknown section [{kind}]")

        name = opts[0]
        raw = RawPart(name=name, rows=[], legend=dict(legend), source=source)
        mirror = None
        for opt in opts[1:]:
            key, _, val = opt.partition("=")
            where = f"{source}:{name}"
            if key == "pivot":
                raw.pivot = _parse_point(val, where)
            elif key.startswith("anchor."):
                raw.anchors[key[len("anchor."):]] = _parse_point(val, where)
            elif key == "mirror":
                mirror = val
            elif key == "line":
                raw.line = val not in ("0", "false", "no")
            elif key == "base":
                raw.base = val
            else:
                raise ValueError(f"{where}: unknown option {key!r}")

        rows = block
        if mirror:
            rows = _apply_mirror(rows, mirror)
        width = max((len(r) for r in rows), default=0)
        raw.rows = [r.ljust(width, _CLEAR) for r in rows]
        parts.append(raw)
    return parts


class PartLibrary:
    """Holds raw parts from one or more files and compiles them per material table."""

    def __init__(self, raw_parts: Iterable[RawPart] = ()) -> None:
        self._raw: Dict[str, RawPart] = {}
        self._compiled: Dict[Tuple[int, str], Part] = {}
        self._flipped: Dict[Tuple[int, str], Part] = {}
        self.add(raw_parts)

    @classmethod
    def from_files(cls, *paths: Path) -> "PartLibrary":
        lib = cls()
        for p in paths:
            lib.add(parse_parts(Path(p).read_text(encoding="utf-8"), source=str(p)))
        return lib

    @classmethod
    def from_text(cls, *texts: str) -> "PartLibrary":
        lib = cls()
        for t in texts:
            lib.add(parse_parts(t))
        return lib

    def add(self, raw_parts: Iterable[RawPart]) -> None:
        for rp in raw_parts:
            self._raw[rp.name] = rp
        self._compiled.clear()
        self._flipped.clear()

    def names(self) -> List[str]:
        return list(self._raw.keys())

    def has(self, name: str) -> bool:
        return name in self._raw

    def _resolved_rows(self, name: str, seen: Tuple[str, ...] = ()) -> Tuple[List[str], RawPart]:
        rp = self._raw.get(name)
        if rp is None:
            raise KeyError(f"Unknown part {name!r}")
        if rp.base is None:
            return rp.rows, rp
        if rp.base in seen:
            raise ValueError(f"Cyclic base= chain at {name!r}")
        base_rows, _ = self._resolved_rows(rp.base, seen + (name,))
        h = max(len(base_rows), len(rp.rows))
        w = max(len(base_rows[0]) if base_rows else 0, len(rp.rows[0]) if rp.rows else 0)
        out: List[str] = []
        for y in range(h):
            b = base_rows[y].ljust(w, _CLEAR) if y < len(base_rows) else _CLEAR * w
            o = rp.rows[y].ljust(w, _CLEAR) if y < len(rp.rows) else _CLEAR * w
            row = []
            for bc, oc in zip(b, o):
                if oc == _CLEAR:
                    row.append(bc)
                elif oc == _ERASE:
                    row.append(_CLEAR)
                else:
                    row.append(oc)
            out.append("".join(row))
        return out, rp

    def _base_legend(self, rp: RawPart) -> Dict[str, Tuple[str, int]]:
        legend: Dict[str, Tuple[str, int]] = {}
        chain: List[RawPart] = []
        cur: Optional[RawPart] = rp
        while cur is not None and cur not in chain:
            chain.append(cur)
            cur = self._raw.get(cur.base) if cur.base else None
        for p in reversed(chain):
            legend.update(p.legend)
        return legend

    def get(self, name: str, table: MaterialTable) -> Part:
        key = (id(table), name)
        hit = self._compiled.get(key)
        if hit is not None:
            return hit
        rows, rp = self._resolved_rows(name)
        legend = {**BUILTIN_GLYPHS, **self._base_legend(rp)}
        h = len(rows)
        w = len(rows[0]) if rows else 0
        mat = np.zeros((h, w), dtype=np.uint8)
        shade = np.zeros((h, w), dtype=np.uint8)
        for y, row in enumerate(rows):
            for x, ch in enumerate(row):
                if ch in (_CLEAR, _ERASE, " "):
                    continue
                if ch == _LINE_GLYPH:
                    mat[y, x] = LINE
                    continue
                spec = legend.get(ch)
                if spec is None:
                    raise KeyError(f"{rp.source}:{name}: unknown glyph {ch!r} at ({x},{y})")
                mat[y, x] = table.id_of(spec[0])
                shade[y, x] = max(0, min(4, spec[1]))
        pivot = rp.pivot if rp.pivot is not None else (w // 2, h - 1)
        anchors = dict(rp.anchors)
        # Inherit anchors from the base chain when not overridden.
        cur = rp
        while cur.base:
            parent = self._raw.get(cur.base)
            if parent is None:
                break
            for k, v in parent.anchors.items():
                anchors.setdefault(k, v)
            if rp.pivot is None and parent.pivot is not None:
                pivot = parent.pivot
            cur = parent
        part = Part(name=name, mat=mat, shade=shade, pivot=pivot, anchors=anchors, line=rp.line)
        self._compiled[key] = part
        return part

    def get_flipped(self, name: str, table: MaterialTable) -> Part:
        key = (id(table), name)
        hit = self._flipped.get(key)
        if hit is None:
            hit = self.get(name, table).flipped()
            self._flipped[key] = hit
        return hit


def empty_mask(part: Part) -> np.ndarray:
    return part.mat == EMPTY
