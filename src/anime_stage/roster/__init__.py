"""Built-in character roster: definitions, personalities, and rig construction."""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Dict, List, Mapping, Optional, Sequence, Tuple

from anime_stage.engine.animation import Clip
from anime_stage.engine.character import CharacterRig
from anime_stage.engine.humanoid import HUMANOID, HUMANOID_CLIPS, HUMANOID_DEFAULTS, HUMANOID_FLIPPED
from anime_stage.engine.palette import Material, MaterialTable
from anime_stage.engine.parts import PartLibrary, parse_parts
from anime_stage.engine.rig import Skeleton

RGB = Tuple[int, int, int]

ASSET_DIR = Path(__file__).resolve().parent.parent / "assets" / "parts"

# Generic slot name for each humanoid bone (part names are "<prefix>.<slot>.<variant>").
HUMANOID_SLOTS: Dict[str, str] = {
    "torso": "torso",
    "head": "head",
    "leg_l": "leg",
    "leg_r": "leg",
    "arm_l": "arm",
    "arm_r": "arm",
    "hair_front": "hairf",
    "hair_back": "hairb",
    "eyes": "eyes",
    "mouth": "mouth",
    "cheek": "cheek",
    "fx": "fx",
    "hat": "hat",
    "tail": "tail",
    "back": "back",
    "prop": "prop",
    "prop_l": "propl",
}


@dataclass(frozen=True)
class Traits:
    """Personality knobs in 0..1 that drive the behaviour brain."""

    energy: float = 0.5
    sociability: float = 0.5
    playfulness: float = 0.5
    focus: float = 0.5
    shyness: float = 0.2


@dataclass
class CharacterDef:
    id: str
    name: str
    tagline: str
    home_scene: str
    materials: Sequence[Material]
    parts_file: str
    traits: Traits = field(default_factory=Traits)
    clips: Mapping[str, Clip] = field(default_factory=dict)
    defaults: Mapping[str, str] = field(default_factory=dict)
    style: Mapping[str, Sequence[str]] = field(default_factory=dict)
    skeleton: Skeleton = HUMANOID
    base_clips: Mapping[str, Clip] = field(default_factory=lambda: HUMANOID_CLIPS)
    base_defaults: Mapping[str, str] = field(default_factory=lambda: HUMANOID_DEFAULTS)
    flipped: Sequence[str] = HUMANOID_FLIPPED
    slots: Mapping[str, str] = field(default_factory=lambda: HUMANOID_SLOTS)
    use_base_body: bool = True
    sway_bones: Mapping[str, float] = field(default_factory=lambda: {"hair_back": 1.0})
    default_expression: str = "neutral"
    mood_expressions: Mapping[str, str] = field(default_factory=dict)
    accent: RGB = (255, 220, 140)  # afterimage tint / UI accent
    vfx: str = "sparkle"
    levitates: bool = False
    quirk: str = "stretches"
    signature: str = "signature move"
    chatter: Sequence[str] = ()
    z_overrides: Mapping[str, int] = field(default_factory=dict)

    def rig(self) -> CharacterRig:
        return _build_rig(self.id)


_REGISTRY: Dict[str, CharacterDef] = {}


def register(defn: CharacterDef) -> CharacterDef:
    _REGISTRY[defn.id] = defn
    return defn


def _make_rig(defn: CharacterDef) -> CharacterRig:
    lib = PartLibrary()
    if defn.use_base_body:
        lib.add(parse_parts((ASSET_DIR / "base_body.parts").read_text(encoding="utf-8"), "base_body.parts"))
    path = ASSET_DIR / defn.parts_file
    lib.add(parse_parts(path.read_text(encoding="utf-8"), str(path)))
    table = MaterialTable.build(defn.materials)
    style: Dict[str, List[str]] = {
        bone: [f"{defn.id}.{slot}", slot] for bone, slot in defn.slots.items()
    }
    for bone, prefixes in defn.style.items():
        style[bone] = list(prefixes)
    defaults = {**defn.base_defaults, **defn.defaults}
    clips = {**defn.base_clips, **defn.clips}
    rig = CharacterRig(
        char_id=defn.id,
        skeleton=defn.skeleton,
        library=lib,
        table=table,
        style=style,
        defaults=defaults,
        clips=clips,
        flipped=defn.flipped,
        sway_bones=defn.sway_bones,
        default_expression=defn.default_expression,
        z_overrides=defn.z_overrides,
    )
    return rig


@lru_cache(maxsize=None)
def _build_rig(char_id: str) -> CharacterRig:
    return _make_rig(_REGISTRY[char_id])


def get(char_id: str) -> Optional[CharacterDef]:
    _ensure_loaded()
    return _REGISTRY.get(char_id)


def all_defs() -> List[CharacterDef]:
    _ensure_loaded()
    return list(_REGISTRY.values())


ROSTER_ORDER = (
    "kitsune", "neko", "ronin", "witch", "mecha", "slime",
    "oni", "idol", "yurei", "tengu", "ninja", "dragon",
)

_loaded = False


def _ensure_loaded() -> None:
    global _loaded
    if _loaded:
        return
    _loaded = True
    import importlib

    for cid in ROSTER_ORDER:
        try:
            importlib.import_module(f"anime_stage.roster.{cid}")
        except ModuleNotFoundError as exc:
            if exc.name != f"anime_stage.roster.{cid}":
                raise
    # Keep registry in canonical order.
    ordered = {cid: _REGISTRY[cid] for cid in ROSTER_ORDER if cid in _REGISTRY}
    ordered.update({k: v for k, v in _REGISTRY.items() if k not in ordered})
    _REGISTRY.clear()
    _REGISTRY.update(ordered)


def M(name: str, rgb: RGB, emissive: bool = False, **kw: float) -> Material:
    return Material.from_base(name, rgb, emissive=emissive, **kw)
