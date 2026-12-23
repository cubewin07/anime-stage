"""Hue-shifted material ramps, material tables, and scene lighting parameters."""

from __future__ import annotations

import colorsys
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np

RGB = Tuple[int, int, int]

RAMP_STEPS = 5  # shade 0 = deepest shadow, 2 = base, 4 = brightest highlight

# Material id 0 is "no pixel"; real materials start at 1.
EMPTY = 0
FIRST_MATERIAL = 1

INK_RGB: RGB = (24, 16, 38)
LINE_RGB: RGB = (72, 20, 74)  # line work leans towards this plum, never black


def _clamp01(v: float) -> float:
    return 0.0 if v < 0.0 else 1.0 if v > 1.0 else v


def _shift_hue(h: float, toward: float, amount: float) -> float:
    """Move hue h (0..1) toward hue `toward` along the shortest arc by `amount` (0..1 turns)."""
    diff = ((toward - h + 0.5) % 1.0) - 0.5
    step = max(-abs(amount), min(abs(amount), diff))
    return (h + step) % 1.0


def build_ramp(
    base: RGB,
    steps: int = RAMP_STEPS,
    hue_shift: float = 0.045,
    value_span: float = 0.30,
    sat_boost: float = 0.12,
    cool_hue: float = 0.70,
    warm_hue: float = 0.13,
) -> np.ndarray:
    """Build a hue-shifted shading ramp centred on `base`.

    Shadows drift toward a cool hue (blue/violet) with more saturation and lower value;
    highlights drift toward a warm hue (gold) with less saturation and higher value.
    Returns a (steps, 3) uint8 array, darkest first.
    """
    r, g, b = (c / 255.0 for c in base)
    h, s, v = colorsys.rgb_to_hsv(r, g, b)
    mid = (steps - 1) / 2.0
    out = np.zeros((steps, 3), dtype=np.uint8)
    for i in range(steps):
        k = (i - mid) / max(1.0, mid)  # -1 .. +1
        if k < 0:
            hh = _shift_hue(h, cool_hue, hue_shift * -k) if s > 0.06 else h
            ss = _clamp01(s + sat_boost * -k)
            vv = _clamp01(v - value_span * -k * (0.6 + 0.4 * v))
        elif k > 0:
            hh = _shift_hue(h, warm_hue, hue_shift * k) if s > 0.06 else h
            ss = _clamp01(s - sat_boost * 1.4 * k)
            vv = _clamp01(v + (1.0 - v) * 0.75 * k + value_span * 0.25 * k)
        else:
            hh, ss, vv = h, s, v
        rr, gg, bb = colorsys.hsv_to_rgb(hh, ss, vv)
        out[i] = (int(round(rr * 255)), int(round(gg * 255)), int(round(bb * 255)))
    return out


def flat_ramp(rgb: RGB, steps: int = RAMP_STEPS) -> np.ndarray:
    return np.tile(np.array(rgb, dtype=np.uint8), (steps, 1))


@dataclass(frozen=True)
class Material:
    """A named shading ramp. Emissive materials ignore ambient light and rim tinting."""

    name: str
    ramp: np.ndarray
    emissive: bool = False
    tip: Optional[np.ndarray] = None  # ramp this material fades into (hair ends, hems)

    @classmethod
    def soft(cls, name: str, base: RGB, shadow: RGB, tip: Optional[RGB] = None,
             tip_shadow: Optional[RGB] = None, shine: Optional[RGB] = None, line: Optional[RGB] = None) -> "Material":
        """An illustrator's ramp: chosen base and shadow colours, line work in a dark plum of
        the same hue instead of black, and a highlight that stays coloured."""
        def steps(b: RGB, s: RGB) -> np.ndarray:
            ln = line if line is not None else blend(s, LINE_RGB, 0.52)
            hi = shine if shine is not None else blend(b, (255, 255, 255), 0.62)
            return np.array([ln, s, b, blend(b, hi, 0.42), hi], dtype=np.uint8)

        end = None
        if tip is not None:
            end = steps(tip, tip_shadow if tip_shadow is not None else blend(tip, shadow, 0.55))
        return cls(name=name, ramp=steps(base, shadow), tip=end)

    @classmethod
    def from_base(cls, name: str, base: RGB, emissive: bool = False, **ramp_kw: float) -> "Material":
        return cls(name=name, ramp=build_ramp(base, **ramp_kw), emissive=emissive)

    @classmethod
    def from_ramp(cls, name: str, colors: Sequence[RGB], emissive: bool = False) -> "Material":
        arr = np.array(colors, dtype=np.uint8).reshape(-1, 3)
        if arr.shape[0] != RAMP_STEPS:
            # Resample to RAMP_STEPS by nearest index.
            idx = np.round(np.linspace(0, arr.shape[0] - 1, RAMP_STEPS)).astype(int)
            arr = arr[idx]
        return cls(name=name, ramp=arr, emissive=emissive)


# Materials every table provides so shared parts can always reference them.
STANDARD_MATERIALS: Tuple[Material, ...] = (
    Material.from_ramp("ink", [(30, 14, 40), (52, 26, 58), (72, 40, 76), (96, 60, 98), (126, 88, 126)]),
    Material.from_ramp(
        "white", [(150, 136, 188), (206, 200, 232), (236, 234, 250), (252, 250, 255), (255, 255, 255)]
    ),
    # Anime skin: shadows stay warm and rosy instead of drifting grey.
    Material.from_ramp(
        "skin", [(176, 92, 104), (246, 190, 178), (255, 229, 214), (255, 240, 230), (255, 250, 245)]
    ),
    Material.from_ramp(
        "blush", [(232, 112, 124), (246, 142, 150), (255, 172, 170), (255, 196, 188), (255, 212, 200)]
    ),
    Material.from_base("tear", (150, 210, 255)),
    Material.from_base("anger", (230, 50, 60)),
    Material.from_ramp("mouth", [(120, 36, 62), (168, 60, 82), (214, 92, 108), (250, 140, 146), (255, 190, 186)]),
    Material.from_ramp(
        "glow", [(255, 210, 120), (255, 232, 160), (255, 246, 200), (255, 252, 232), (255, 255, 255)], emissive=True
    ),
)


@dataclass
class MaterialTable:
    """Maps material names to compact integer ids and resolves shades to RGB."""

    materials: List[Material] = field(default_factory=list)
    _index: Dict[str, int] = field(default_factory=dict, repr=False)

    @classmethod
    def build(cls, materials: Iterable[Material]) -> "MaterialTable":
        table = cls()
        for m in STANDARD_MATERIALS:
            table.add(m)
        for m in materials:
            table.add(m)  # character materials override standard ones of the same name
        return table

    def add(self, material: Material) -> int:
        if material.name in self._index:
            mid = self._index[material.name]
            self.materials[mid - FIRST_MATERIAL] = material
            return mid
        if len(self.materials) + FIRST_MATERIAL > 255:
            raise ValueError("Too many materials in table")
        self.materials.append(material)
        mid = len(self.materials) - 1 + FIRST_MATERIAL
        self._index[material.name] = mid
        return mid

    def id_of(self, name: str) -> int:
        try:
            return self._index[name]
        except KeyError as exc:
            raise KeyError(f"Unknown material {name!r}") from exc

    def has(self, name: str) -> bool:
        return name in self._index

    def lut(self) -> np.ndarray:
        """(256, RAMP_STEPS, 3) uint8 lookup table indexed by [material_id, shade]."""
        lut = np.zeros((256, RAMP_STEPS, 3), dtype=np.uint8)
        for i, m in enumerate(self.materials):
            lut[i + FIRST_MATERIAL] = m.ramp
        return lut

    def tip_lut(self) -> np.ndarray:
        """Like `lut`, with the ramps that fading materials end in."""
        lut = self.lut()
        for i, m in enumerate(self.materials):
            if m.tip is not None:
                lut[i + FIRST_MATERIAL] = m.tip
        return lut

    def emissive_mask(self) -> np.ndarray:
        mask = np.zeros(256, dtype=bool)
        for i, m in enumerate(self.materials):
            mask[i + FIRST_MATERIAL] = m.emissive
        return mask

    def swapped(self, overrides: Dict[str, Material]) -> "MaterialTable":
        """Return a copy with some materials replaced (palette swap) keeping ids stable."""
        clone = MaterialTable(list(self.materials), dict(self._index))
        for m in overrides.values():
            clone.add(m)
        return clone


@dataclass(frozen=True)
class Light:
    """Scene lighting fed into the finishing pass."""

    key: RGB = (255, 244, 220)
    direction: int = 1  # +1 = light from the right, -1 = from the left
    ambient: RGB = (255, 255, 255)
    rim_strength: float = 0.45

    def cache_key(self) -> Tuple[int, ...]:
        return (*self.key, self.direction, *self.ambient, int(self.rim_strength * 100))


NEUTRAL_LIGHT = Light()


def blend(a: RGB, b: RGB, t: float) -> RGB:
    return tuple(int(round(x + (y - x) * t)) for x, y in zip(a, b))  # type: ignore[return-value]


def darken(rgb: RGB, amount: float, toward: Optional[RGB] = None) -> RGB:
    target = toward if toward is not None else INK_RGB
    return blend(rgb, target, amount)
