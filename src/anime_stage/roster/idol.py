from anime_stage.engine.animation import K, clip
from anime_stage.roster import M, CharacterDef, Traits, register

register(
    CharacterDef(
        id="idol",
        name="Starlight Idol",
        tagline="Twin-bun pop idol with a star mic who turns every stage into an encore",
        home_scene="festival",
        parts_file="idol.parts",
        materials=[
            M("hair", (255, 218, 98)),
            M("iris", (78, 174, 255)),
            M("ribbon", (255, 78, 152)),
            M("top", (255, 114, 178)),
            M("sleeve", (255, 146, 198)),
            M("trim", (255, 224, 96)),
            M("bottom", (255, 84, 156)),
            M("legwear", (250, 246, 255), value_span=0.18),
            M("shoe", (236, 62, 134)),
            M("mic", (128, 134, 160)),
            M("star", (255, 236, 112), emissive=True),
        ],
        traits=Traits(energy=0.85, sociability=0.95, playfulness=0.8, focus=0.5, shyness=0.05),
        default_expression="happy",
        defaults={"arm_r": "hold", "prop": "mic"},
        sway_bones={"hair_back": 1.0, "back": 0.9},
        accent=(255, 128, 206),
        vfx="spotlight",
        quirk="practises idol poses and waves to the crowd",
        signature="Spotlight Encore",
        chatter=("Thank you all~!", "Encore! Encore!", "Wave your glowsticks!", "Love & sparkle~!", "Ready, set, sing!"),
        clips={
            "idle": clip(
                "idle",
                [
                    {"arm_r": K(v="hold"), "arm_l": K(v="hip")},
                    {"arm_r": K(v="hold", dy=-1), "arm_l": K(v="hip"), "head": K(dy=1)},
                    {"arm_r": K(v="hold"), "arm_l": K(v="hip"), "hat": K(v="wink")},
                    {"arm_r": K(v="hold"), "arm_l": K(v="hip"), "head": K(dy=1)},
                ],
                fps=3.4,
            ),
            "quirk": clip(
                "quirk",
                [
                    {"arm_r": K(v="wave"), "prop": K(v="mic"), "arm_l": K(v="hip"), "head": K(dx=1), "hat": K(v="wink")},
                    {"arm_r": K(v="wave", dy=-1), "prop": K(v="mic"), "arm_l": K(v="out"), "head": K(dx=1)},
                    {"arm_r": K(v="hold"), "prop": K(v="mic"), "arm_l": K(v="wave"), "leg_l": K(v="lift")},
                    {"arm_r": K(v="up"), "prop": K(v="mic"), "arm_l": K(v="hip"), "hat": K(v="wink")},
                ],
                fps=4.0,
                expression="wink",
            ),
            "signature": clip(
                "signature",
                [
                    {"arm_r": K(v="up"), "prop": K(v="mic"), "arm_l": K(v="up"), "prop_l": K(v="glow"),
                     "leg_l": K(v="lift"), "head": K(dx=-1)},
                    {"arm_r": K(v="hold"), "prop": K(v="mic"), "arm_l": K(v="out"), "prop_l": K(v="glow"),
                     "torso": K(dy=-1), "head": K(dy=-1)},
                    {"arm_r": K(v="up"), "prop": K(v="mic"), "arm_l": K(v="wave"), "prop_l": K(v="glow"),
                     "leg_r": K(v="lift"), "head": K(dx=1), "hat": K(v="wink")},
                ],
                fps=5.5,
                expression="sing",
            ),
            "dance": clip(
                "dance",
                [
                    {"arm_r": K(v="up"), "prop": K(v="mic"), "arm_l": K(v="out"), "prop_l": K(v="glow"),
                     "leg_l": K(v="lift"), "torso": K(dx=-1), "head": K(dx=-1)},
                    {"arm_r": K(v="hold"), "prop": K(v="mic"), "arm_l": K(v="hip"), "head": K(dy=1)},
                    {"arm_l": K(v="up"), "prop_l": K(v="glow"), "arm_r": K(v="out"), "prop": K(v="mic"),
                     "leg_r": K(v="lift"), "torso": K(dx=1), "head": K(dx=1)},
                    {"arm_r": K(v="hold"), "prop": K(v="mic"), "arm_l": K(v="hip"), "head": K(dy=1)},
                ],
                fps=5.5,
                expression="sing",
            ),
        },
    )
)
