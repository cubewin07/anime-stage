"""Built-in character roster: definitions, personalities, and character construction."""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

from anime_stage.engine.character import Character
from anime_stage.engine.motion import Motion
from anime_stage.engine.palette import Material, MaterialTable

RGB = Tuple[int, int, int]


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
    figure: Callable[[MaterialTable], Any]  # figure class (Humanoid subclass or custom)
    motions: Mapping[str, Motion] = field(default_factory=dict)
    traits: Traits = field(default_factory=Traits)
    mood_expressions: Mapping[str, str] = field(default_factory=dict)
    accent: RGB = (255, 220, 140)  # afterimage tint / UI accent
    vfx: str = "sparkle"
    levitates: bool = False
    quirk: str = "stretches"
    signature: str = "signature move"
    chatter: Sequence[str] = ()

    def character(self) -> Character:
        return _build(self.id)


_REGISTRY: Dict[str, CharacterDef] = {}


def register(defn: CharacterDef) -> CharacterDef:
    _REGISTRY[defn.id] = defn
    return defn


def make_character(defn: CharacterDef) -> Character:
    table = MaterialTable.build(defn.materials)
    return Character(defn.id, defn.figure(table), table, defn.motions)


@lru_cache(maxsize=None)
def _build(char_id: str) -> Character:
    return make_character(_REGISTRY[char_id])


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


def ramp(name: str, colors: Sequence[RGB], emissive: bool = False) -> Material:
    return Material.from_ramp(name, colors, emissive=emissive)


def soft(name: str, base: RGB, shadow: RGB, **kw: RGB) -> Material:
    """Hand-picked base and shadow colours; `tip` makes the material fade into a second colour."""
    return Material.soft(name, base, shadow, **kw)
