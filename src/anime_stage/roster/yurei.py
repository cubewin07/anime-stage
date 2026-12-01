from anime_stage.engine.animation import K, clip
from anime_stage.roster import M, CharacterDef, Traits, register

register(
    CharacterDef(
        id="yurei",
        name="Lantern Yurei",
        tagline="Shy floating ghost girl who drifts behind friends with a pale hitodama lantern",
        home_scene="bamboo",
        parts_file="yurei.parts",
        materials=[
            M("hair", (142, 180, 224)),
            M("iris", (110, 226, 232)),
            M("skin", (232, 236, 250), hue_shift=0.02, value_span=0.16, sat_boost=0.06),
            M("top", (226, 234, 250), value_span=0.18),
            M("sleeve", (226, 234, 250), value_span=0.18),
            M("trim", (94, 152, 212)),
            M("bottom", (204, 218, 244), value_span=0.18),
            M("legwear", (190, 208, 240), value_span=0.18),
            M("shoe", (204, 218, 244), value_span=0.18),
            M("wood", (134, 92, 62)),
            M("wisp", (110, 248, 224), emissive=True),
        ],
        traits=Traits(energy=0.35, sociability=0.2, playfulness=0.35, focus=0.55, shyness=0.95),
        style={"leg_l": ["yurei.leg"], "leg_r": ["yurei.leg"]},
        default_expression="shy",
        defaults={"leg_l": "ghost", "leg_r": "ghost", "arm_r": "fwd", "prop": "lantern"},
        sway_bones={"hair_back": 1.2},
        accent=(120, 242, 224),
        vfx="wisps",
        levitates=True,
        quirk="fades into thin air and peeks out shyly",
        signature="Hitodama Wisp Swirl",
        chatter=("U-um... boo...", "D-don't look at me...", "*floats quietly*", "Cold lantern...", "Eep?!"),
        clips={
            "idle": clip(
                "idle",
                [
                    {"root": K(dy=-2), "arm_r": K(v="fwd"), "prop": K(v="lantern"), "leg_l": K(v="ghost"), "leg_r": K(v="ghost")},
                    {"root": K(dy=-3), "arm_r": K(v="fwd"), "prop": K(v="lantern"), "leg_l": K(v="ghost"), "leg_r": K(v="ghost")},
                    {"root": K(dy=-2), "arm_r": K(v="fwd"), "prop": K(v="lantern"), "leg_l": K(v="ghost"), "leg_r": K(v="ghost")},
                    {"root": K(dy=-1), "arm_r": K(v="fwd"), "prop": K(v="lantern"), "leg_l": K(v="ghost"), "leg_r": K(v="ghost")},
                ],
                fps=2.4,
            ),
            "walk": clip(
                "walk",
                [
                    {"root": K(dy=-3), "arm_r": K(v="fwd"), "prop": K(v="lantern"), "arm_l": K(v="back"),
                     "leg_l": K(v="ghost"), "leg_r": K(v="ghost"), "head": K(dx=1)},
                    {"root": K(dy=-2), "arm_r": K(v="fwd"), "prop": K(v="lantern"), "arm_l": K(v="back"),
                     "leg_l": K(v="ghost"), "leg_r": K(v="ghost")},
                ],
                fps=4.0,
            ),
            "quirk": clip(
                "quirk",
                [
                    {"root": K(dy=-3), "arm_l": K(v="hold"), "arm_r": K(v="fwd"), "prop": K(v="lantern"),
                     "leg_l": K(v="peek"), "leg_r": K(v="peek"), "head": K(dy=1)},
                    {"root": K(dy=-3), "torso": K(hide=True), "arm_l": K(hide=True), "arm_r": K(hide=True),
                     "leg_l": K(v="peek"), "leg_r": K(hide=True), "prop": K(v="lantern")},
                    {"root": K(dy=-2), "arm_l": K(v="hold"), "arm_r": K(v="fwd"), "prop": K(v="lantern"),
                     "leg_l": K(v="ghost"), "leg_r": K(v="ghost")},
                ],
                fps=2.2,
                expression="shy",
            ),
            "signature": clip(
                "signature",
                [
                    {"root": K(dy=-3), "arm_r": K(v="up"), "prop": K(v="lantern"), "arm_l": K(v="out"),
                     "leg_l": K(v="ghost"), "leg_r": K(v="ghost")},
                    {"root": K(dy=-4), "arm_r": K(v="up"), "prop": K(v="lantern"), "arm_l": K(v="up"),
                     "leg_l": K(v="ghost"), "leg_r": K(v="ghost"), "head": K(dy=-1)},
                ],
                fps=4.5,
                expression="surprised",
            ),
            "sleep": clip(
                "sleep",
                [
                    {"root": K(dy=-2), "arm_l": K(v="hold"), "arm_r": K(v="hold"), "prop": K(v="lantern"),
                     "leg_l": K(v="ghost"), "leg_r": K(v="ghost"), "head": K(dx=1, dy=2)},
                    {"root": K(dy=-1), "arm_l": K(v="hold"), "arm_r": K(v="hold"), "prop": K(v="lantern"),
                     "leg_l": K(v="ghost"), "leg_r": K(v="ghost"), "head": K(dx=1, dy=3)},
                ],
                fps=1.0,
                expression="asleep",
            ),
        },
    )
)
