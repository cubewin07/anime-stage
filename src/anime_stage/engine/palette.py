"""Hue-shifted material ramps, material tables, and scene lighting parameters."""

from __future__ import annotations

import colorsys
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np

RGB = Tuple[int, int, int]

RAMP_STEPS = 5  # shade 0 = deepest shadow, 2 = base, 4 = brightest highlight

# Reserved material ids inside indexed canvases.
EMPTY = 0
LINE = 1
FIRST_MATERIAL = 2

INK_RGB: RGB = (24, 16, 38)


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
    Material.from_ramp("ink", [(14, 8, 26), (24, 16, 38), (36, 26, 54), (52, 40, 74), (70, 56, 96)]),
    Material.from_ramp(
        "white", [(170, 176, 214), (206, 210, 236), (236, 238, 250), (250, 250, 255), (255, 255, 255)]
    ),
    # Anime skin: shadows stay warm and rosy instead of drifting grey.
    Material.from_ramp(
        "skin", [(196, 120, 128), (240, 178, 160), (255, 224, 200), (255, 238, 222), (255, 250, 244)]
    ),
    Material.from_ramp(
        "blush", [(226, 110, 128), (244, 132, 148), (255, 150, 160), (255, 178, 176), (255, 204, 196)]
    ),
    Material.from_base("tear", (150, 210, 255)),
    Material.from_base("anger", (230, 50, 60)),
    Material.from_base("mouth", (196, 70, 98)),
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
        lut[LINE] = INK_RGB
        for i, m in enumerate(self.materials):
            lut[i + FIRST_MATERIAL] = m.ramp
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
