from anime_stage.engine.animation import K, clip
from anime_stage.engine.rig import Bone, Skeleton
from anime_stage.roster import M, CharacterDef, Traits, register

DRAGON_SKELETON = Skeleton(
    [
        Bone("root"),
        Bone("body", parent="root", part="body", z=30, offset=(0, -5)),
        Bone("tail", parent="body", anchor="tail", part="tail", z=10),
        Bone("wing", parent="body", anchor="wing", part="wing", z=20),
        Bone("leg_b", parent="body", anchor="leg_b", part="leg", z=25),
        Bone("leg_f", parent="body", anchor="leg_f", part="leg", z=35),
        Bone("head", parent="body", anchor="neck", part="head", z=50),
        Bone("horn", parent="head", anchor="horn", part="horn", z=55),
        Bone("eyes", parent="head", anchor="eyes", part="eyes", z=60),
        Bone("mouth", parent="head", anchor="mouth", part="mouth", z=60),
        Bone("cheek", parent="head", anchor="cheek", part="cheek", z=61),
        Bone("fx", parent="head", anchor="fx", part="fx", z=90),
        Bone("breath", parent="head", anchor="breath", part="breath", z=95),
    ]
)

DRAGON_SLOTS = {
    "body": "body",
    "tail": "tail",
    "wing": "wing",
    "leg_b": "leg",
    "leg_f": "leg",
    "head": "head",
    "horn": "horn",
    "eyes": "eyes",
    "mouth": "mouth",
    "cheek": "cheek",
    "fx": "fx",
    "breath": "breath",
}

DRAGON_DEFAULTS = {
    "body": "base",
    "tail": "base",
    "wing": "base",
    "leg_b": "stand",
    "leg_f": "stand",
    "head": "base",
    "horn": "base",
    "eyes": "open",
    "mouth": "smile",
    "cheek": "soft",
}


def D(**kw: K) -> dict:
    return dict(kw)


DRAGON_CLIPS = {
    "idle": clip(
        "idle",
        [
            {},
            {"head": K(dy=1), "wing": K(v="flap")},
            {"head": K(dy=1)},
            {"tail": K(v="swayl")},
        ],
        fps=3.0,
    ),
    "walk": clip(
        "walk",
        [
            {"leg_f": K(v="lift"), "leg_b": K(v="step"), "head": K(dy=-1), "tail": K(v="swayr")},
            {"leg_f": K(v="stand"), "leg_b": K(v="stand"), "head": K(dy=0), "wing": K(v="flap")},
            {"leg_f": K(v="step"), "leg_b": K(v="lift"), "head": K(dy=-1), "tail": K(v="swayl")},
            {"leg_f": K(v="stand"), "leg_b": K(v="stand"), "head": K(dy=0)},
        ],
        fps=7.5,
    ),
    "dash": clip(
        "dash",
        [
            {"leg_f": K(v="tuck"), "leg_b": K(v="tuck"), "wing": K(v="flap"), "head": K(dx=2), "tail": K(v="swayr")},
            {"leg_f": K(v="step"), "leg_b": K(v="lift"), "wing": K(v="base"), "head": K(dx=1), "tail": K(v="swayl")},
        ],
        fps=12.0,
        expression="excited",
    ),
    "jump": clip(
        "jump",
        [
            {"leg_f": K(v="step"), "leg_b": K(v="step"), "head": K(dy=1)},
            {"leg_f": K(v="tuck"), "leg_b": K(v="tuck"), "wing": K(v="flap"), "head": K(dy=-1)},
            {"leg_f": K(v="lift"), "leg_b": K(v="tuck"), "wing": K(v="flap")},
            {"leg_f": K(v="stand"), "leg_b": K(v="stand"), "wing": K(v="base")},
        ],
        loop=False,
        expression="joy",
    ),
    "dance": clip(
        "dance",
        [
            {"leg_f": K(v="lift"), "head": K(dx=-1), "wing": K(v="flap"), "tail": K(v="swayl")},
            {"head": K(dy=1), "wing": K(v="base")},
            {"leg_b": K(v="lift"), "head": K(dx=1), "wing": K(v="flap"), "tail": K(v="swayr")},
            {"head": K(dy=1), "wing": K(v="base")},
        ],
        fps=5.5,
        expression="sing",
    ),
    "wave": clip(
        "wave",
        [
            {"leg_f": K(v="lift", dy=-2), "head": K(dy=-1), "wing": K(v="flap")},
            {"leg_f": K(v="lift", dy=-3), "head": K(dx=1, dy=-1), "wing": K(v="base")},
        ],
        fps=4.5,
        expression="joy",
    ),
    "sleep": clip(
        "sleep",
        [
            {"body": K(v="curl"), "leg_f": K(hide=True), "leg_b": K(hide=True), "head": K(dx=1, dy=3),
             "tail": K(v="swayl", dx=2, dy=2)},
            {"body": K(v="curl"), "leg_f": K(hide=True), "leg_b": K(hide=True), "head": K(dx=1, dy=4),
             "tail": K(v="swayl", dx=2, dy=2)},
        ],
        fps=0.9,
        expression="asleep",
    ),
    "signature": clip(
        "signature",
        [
            {"head": K(dx=-1, dy=-1), "wing": K(v="flap"), "leg_f": K(v="step")},
            {"head": K(dx=1), "breath": K(v="fire"), "wing": K(v="flap"), "tail": K(v="swayr")},
            {"head": K(dx=2, dy=-1), "breath": K(v="fire", dx=1), "wing": K(v="base"), "leg_f": K(v="lift")},
        ],
        fps=6.0,
        expression="excited",
    ),
    "special": clip(
        "special",
        [
            {"head": K(dx=1), "breath": K(v="fire"), "wing": K(v="flap"), "leg_f": K(v="tuck"), "leg_b": K(v="tuck")},
            {"head": K(dx=2, dy=-1), "breath": K(v="fire"), "wing": K(v="base")},
        ],
        fps=7.5,
        expression="excited",
    ),
    "quirk": clip(
        "quirk",
        [
            {"head": K(dx=-2), "tail": K(v="swayl", dx=2), "leg_f": K(v="lift"), "wing": K(v="flap")},
            {"head": K(dx=2), "tail": K(v="swayr", dx=-1), "leg_b": K(v="lift"), "wing": K(v="base")},
            {"body": K(v="curl"), "leg_f": K(hide=True), "leg_b": K(hide=True), "head": K(dx=-1, dy=2),
             "tail": K(v="swayl", dx=2, dy=1)},
        ],
        fps=4.0,
        expression="happy",
    ),
}

register(
    CharacterDef(
        id="dragon",
        name="Pocket Dragon",
        tagline="Cheeky jade dragon whelp who chases its tail and breathes bubble-fire",
        home_scene="alley",
        parts_file="dragon.parts",
        materials=[
            M("scale", (64, 206, 134)),
            M("belly", (255, 238, 186)),
            M("horn", (255, 198, 64)),
            M("wing", (255, 136, 78)),
            M("iris", (255, 182, 42)),
            M("fire", (255, 132, 48), emissive=True),
            M("bubble", (118, 240, 255), emissive=True),
        ],
        skeleton=DRAGON_SKELETON,
        base_clips=DRAGON_CLIPS,
        base_defaults=DRAGON_DEFAULTS,
        flipped=(),
        slots=DRAGON_SLOTS,
        sway_bones={"tail": 1.0},
        traits=Traits(energy=0.85, sociability=0.7, playfulness=0.95, focus=0.25, shyness=0.1),
        default_expression="happy",
        accent=(86, 230, 152),
        vfx="bubblefire",
        quirk="chases its tail and curls up for a nap",
        signature="Bubble-Fire Breath",
        chatter=("Rawr!", "*sniffs ramen*", "Shiny?!", "Bloop-fwoosh!", "Tail caught!"),
    )
)
