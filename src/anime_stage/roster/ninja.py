from anime_stage.engine.animation import K, clip
from anime_stage.roster import M, CharacterDef, Traits, register

register(
    CharacterDef(
        id="ninja",
        name="Shadow Ninja",
        tagline="Silent scarf shinobi who vanishes in smoke and strikes with twin kunai",
        home_scene="bamboo",
        parts_file="ninja.parts",
        materials=[
            M("hair", (222, 228, 244), value_span=0.22),
            M("iris", (56, 228, 186)),
            M("mask", (38, 44, 68)),
            M("plate", (166, 174, 198), value_span=0.24),
            M("scarf", (42, 168, 178)),
            M("top", (38, 44, 66)),
            M("sleeve", (38, 44, 66)),
            M("trim", (56, 180, 184)),
            M("bottom", (32, 38, 58)),
            M("legwear", (46, 52, 74)),
            M("shoe", (30, 32, 46)),
            M("steel", (206, 214, 232), value_span=0.25),
            M("smoke", (196, 206, 224), value_span=0.20),
        ],
        style={"mouth": ["ninja.mouth"]},
        traits=Traits(energy=0.75, sociability=0.25, playfulness=0.4, focus=0.9, shyness=0.45),
        default_expression="focused",
        defaults={"mouth": "mask", "arm_l": "hold", "arm_r": "hold", "prop": "kunai", "back": "base"},
        sway_bones={"hair_back": 0.5, "back": 1.0},
        accent=(86, 226, 212),
        vfx="smoke",
        quirk="vanishes in a puff of smoke and peeks out",
        signature="Smoke-Bomb Kunai Blitz",
        chatter=("...", "*poof*", "Behind you.", "Shadow style.", "Mission awaits."),
        clips={
            "quirk": clip(
                "quirk",
                [
                    {"leg_l": K(v="sit"), "leg_r": K(v="sit"), "arm_l": K(v="hold"), "arm_r": K(v="hold"),
                     "head": K(dy=2), "fx": K(v="smoke", dx=-6, dy=6)},
                    {"torso": K(hide=True), "head": K(hide=True), "hair_front": K(hide=True), "hair_back": K(hide=True),
                     "hat": K(hide=True), "eyes": K(hide=True), "mouth": K(hide=True), "cheek": K(hide=True),
                     "arm_l": K(hide=True), "arm_r": K(hide=True), "leg_l": K(hide=True), "leg_r": K(hide=True),
                     "back": K(hide=True), "prop": K(hide=True), "fx": K(v="smoke", dx=-8, dy=8)},
                    {"arm_l": K(v="hold"), "arm_r": K(v="hold"), "prop": K(v="kunai")},
                ],
                fps=2.0,
                expression="focused",
            ),
            "signature": clip(
                "signature",
                [
                    {"arm_r": K(v="back"), "arm_l": K(v="fwd"), "prop": K(v="kunai"), "prop_l": K(v="kunai"),
                     "leg_l": K(v="spread"), "torso": K(dy=1), "head": K(dy=1)},
                    {"arm_r": K(v="fwd"), "arm_l": K(v="back"), "prop": K(v="kunai"), "prop_l": K(v="kunai"),
                     "leg_l": K(v="spread"), "leg_r": K(v="tuck"), "torso": K(dx=2), "head": K(dx=2),
                     "back": K(v="swayl"), "fx": K(v="smoke", dx=-12, dy=10)},
                    {"arm_r": K(v="out"), "arm_l": K(v="up"), "prop": K(v="kunai"), "prop_l": K(v="kunai"),
                     "leg_r": K(v="spread"), "back": K(v="swayl")},
                ],
                fps=7.5,
                expression="angry",
            ),
            "dash": clip(
                "dash",
                [
                    {"leg_l": K(v="spread"), "leg_r": K(v="tuck"), "arm_l": K(v="back"), "arm_r": K(v="back"),
                     "prop": K(v="kunai"), "head": K(dx=1, dy=1), "torso": K(dx=1), "back": K(v="swayl")},
                    {"leg_l": K(v="tuck"), "leg_r": K(v="spread"), "arm_l": K(v="back"), "arm_r": K(v="back"),
                     "prop": K(v="kunai"), "head": K(dx=1), "torso": K(dx=1), "back": K(v="swayl")},
                ],
                fps=12.0,
                expression="focused",
            ),
        },
    )
)
