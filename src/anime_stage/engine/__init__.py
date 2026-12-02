"""Hi-bit pixel-art character engine: material ramps, part rigs, finishing passes."""

from anime_stage.engine.palette import Light, Material, MaterialTable, NEUTRAL_LIGHT, build_ramp
from anime_stage.engine.parts import Part, PartLibrary, parse_parts
from anime_stage.engine.rig import Bone, BonePose, Composed, IndexedCanvas, Pose, Skeleton, compose
from anime_stage.engine.finish import finish
from anime_stage.engine.downsample import half_scale
from anime_stage.engine.cache import LRUCache

__all__ = [
    "Bone",
    "BonePose",
    "Composed",
    "IndexedCanvas",
    "LRUCache",
    "Light",
    "Material",
    "MaterialTable",
    "NEUTRAL_LIGHT",
    "Part",
    "PartLibrary",
    "Pose",
    "Skeleton",
    "build_ramp",
    "compose",
    "finish",
    "half_scale",
    "parse_parts",
]
