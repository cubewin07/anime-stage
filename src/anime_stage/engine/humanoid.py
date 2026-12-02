"""Shared front-view humanoid skeleton and its base animation clip library."""

from __future__ import annotations

from typing import Dict

from anime_stage.engine.animation import K, Clip, clip
from anime_stage.engine.rig import Bone, Skeleton

HUMANOID = Skeleton(
    [
        Bone("root"),
        Bone("torso", parent="root", part="torso", z=40, offset=(0, -14)),
        Bone("leg_l", parent="torso", anchor="hip_l", part="leg", z=30),
        Bone("leg_r", parent="torso", anchor="hip_r", part="leg", z=30),
        Bone("head", parent="torso", anchor="neck", part="head", z=60),
        Bone("hair_back", parent="head", anchor="hb", part="hairb", z=5),
        Bone("eyes", parent="head", anchor="eyes", part="eyes", z=70),
        Bone("mouth", parent="head", anchor="mouth", part="mouth", z=70),
        Bone("cheek", parent="head", anchor="cheek", part="cheek", z=71),
        Bone("hair_front", parent="head", anchor="hf", part="hairf", z=80),
        Bone("hat", parent="head", anchor="hat", part="hat", z=85),
        Bone("tail", parent="torso", anchor="tail", part="tail", z=10),
        Bone("back", parent="torso", anchor="back", part="back", z=8),
        Bone("arm_l", parent="torso", anchor="sh_l", part="arm", z=90),
        Bone("arm_r", parent="torso", anchor="sh_r", part="arm", z=90),
        Bone("prop", parent="arm_r", anchor="hand", part="prop", z=95),
        Bone("prop_l", parent="arm_l", anchor="hand", part="propl", z=95),
        Bone("fx", parent="head", anchor="fx", part="fx", z=99),
    ]
)

# Default variant for each bone when a clip does not specify one.
HUMANOID_DEFAULTS: Dict[str, str] = {
    "torso": "base",
    "head": "base",
    "hair_back": "base",
    "hair_front": "base",
    "hat": "base",
    "tail": "base",
    "back": "base",
    "leg_l": "stand",
    "leg_r": "stand",
    "arm_l": "down",
    "arm_r": "down",
    "prop": "base",
    "prop_l": "base",
    "eyes": "open",
    "mouth": "small",
    "cheek": "soft",
}

# Bones mirrored by default (authored as right-side parts).
HUMANOID_FLIPPED = ("leg_l", "arm_l", "prop_l")


def _sym(arm_l: str, arm_r: str, **extra: object) -> Dict:
    fr = {"arm_l": K(v=arm_l), "arm_r": K(v=arm_r)}
    fr.update(extra)  # type: ignore[arg-type]
    return fr


HUMANOID_CLIPS: Dict[str, Clip] = {
    # Breathing: shoulders and head settle 1px on the exhale.
    "idle": clip(
        "idle",
        [
            {},
            {},
            {"head": K(dy=1), "arm_l": K(dy=1), "arm_r": K(dy=1)},
            {"head": K(dy=1), "arm_l": K(dy=1), "arm_r": K(dy=1)},
        ],
        fps=2.6,
    ),
    "walk": clip(
        "walk",
        [
            {"leg_r": K(v="lift"), "arm_l": K(v="swing"), "arm_r": K(v="back"), "head": K(dy=-1)},
            {"head": K(dy=0)},
            {"leg_l": K(v="lift"), "arm_r": K(v="swing"), "arm_l": K(v="back"), "head": K(dy=-1)},
            {"head": K(dy=0)},
        ],
        fps=7.5,
    ),
    "dash": clip(
        "dash",
        [
            {"leg_l": K(v="spread"), "leg_r": K(v="tuck"), "arm_l": K(v="back"), "arm_r": K(v="back"),
             "head": K(dx=1, dy=1), "torso": K(dx=1)},
            {"leg_l": K(v="tuck"), "leg_r": K(v="spread"), "arm_l": K(v="back"), "arm_r": K(v="back"),
             "head": K(dx=1), "torso": K(dx=1)},
        ],
        fps=12.0,
        expression="focused",
    ),
    "jump": clip(
        "jump",
        [
            {"leg_l": K(v="step"), "leg_r": K(v="step"), "arm_l": K(v="back"), "arm_r": K(v="back"),
             "head": K(dy=1)},
            {"leg_l": K(v="tuck"), "leg_r": K(v="tuck"), "arm_l": K(v="up"), "arm_r": K(v="up"),
             "head": K(dy=-1)},
            {"leg_l": K(v="tuck"), "leg_r": K(v="lift"), "arm_l": K(v="out"), "arm_r": K(v="up")},
            {"leg_l": K(v="stand"), "leg_r": K(v="lift"), "arm_l": K(v="out"), "arm_r": K(v="out")},
        ],
        loop=False,
        expression="joy",
    ),
    "dance": clip(
        "dance",
        [
            {"arm_r": K(v="up"), "arm_l": K(v="hip"), "leg_l": K(v="lift"), "torso": K(dx=-1), "head": K(dx=-1)},
            {"arm_r": K(v="out"), "arm_l": K(v="out"), "head": K(dy=1)},
            {"arm_l": K(v="up"), "arm_r": K(v="hip"), "leg_r": K(v="lift"), "torso": K(dx=1), "head": K(dx=1)},
            {"arm_r": K(v="out"), "arm_l": K(v="out"), "head": K(dy=1)},
        ],
        fps=5.0,
        expression="sing",
    ),
    "wave": clip(
        "wave",
        [
            {"arm_r": K(v="wave"), "arm_l": K(v="hip")},
            {"arm_r": K(v="wave", dx=1, dy=-1), "arm_l": K(v="hip"), "head": K(dx=1)},
        ],
        fps=4.5,
        expression="joy",
    ),
    "sleep": clip(
        "sleep",
        [
            {"leg_l": K(v="sit"), "leg_r": K(v="sit"), "arm_l": K(v="hold"), "arm_r": K(v="hold"),
             "head": K(dx=2, dy=3), "torso": K(dy=0)},
            {"leg_l": K(v="sit"), "leg_r": K(v="sit"), "arm_l": K(v="hold"), "arm_r": K(v="hold"),
             "head": K(dx=2, dy=4), "torso": K(dy=1)},
        ],
        fps=0.9,
        expression="asleep",
    ),
    "signature": clip(
        "signature",
        [
            {"arm_r": K(v="up"), "arm_l": K(v="out"), "leg_l": K(v="spread")},
            {"arm_r": K(v="up", dy=-1), "arm_l": K(v="out"), "leg_l": K(v="spread"), "head": K(dy=-1)},
        ],
        fps=6.0,
        expression="excited",
    ),
    "special": clip(
        "special",
        [
            {"arm_r": K(v="up"), "arm_l": K(v="up"), "leg_l": K(v="spread"), "leg_r": K(v="spread")},
            {"arm_r": K(v="up", dy=-1), "arm_l": K(v="up", dy=-1), "leg_l": K(v="spread"),
             "leg_r": K(v="spread"), "head": K(dy=-1)},
        ],
        fps=8.0,
        expression="excited",
    ),
    "quirk": clip(
        "quirk",
        [
            {"arm_r": K(v="hip"), "arm_l": K(v="hip")},
            {"arm_r": K(v="hip"), "arm_l": K(v="hip"), "head": K(dx=-1)},
            {"arm_r": K(v="hip"), "arm_l": K(v="hip")},
            {"arm_r": K(v="hip"), "arm_l": K(v="hip"), "head": K(dx=1)},
        ],
        fps=2.0,
        expression="smug",
    ),
}
