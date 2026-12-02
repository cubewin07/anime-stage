from anime_stage.engine.animation import K, clip
from anime_stage.roster import M, CharacterDef, Traits, register

register(
    CharacterDef(
        id="oni",
        name="Taiko Oni",
        tagline="Horned festival taiko drummer whose thunderous beats shake the matsuri",
        home_scene="festival",
        parts_file="oni.parts",
        materials=[
            M("hair", (224, 48, 62)),
            M("iris", (255, 196, 48)),
            M("skin", (245, 190, 152), hue_shift=0.03, value_span=0.22, sat_boost=0.10),
            M("horn", (248, 210, 90)),
            M("top", (54, 68, 156)),
            M("sleeve", (54, 68, 156)),
            M("trim", (236, 62, 74)),
            M("bottom", (42, 46, 78)),
            M("legwear", (42, 46, 78)),
            M("shoe", (158, 98, 58)),
            M("wood", (166, 108, 64)),
            M("drum", (196, 44, 54)),
            M("gold", (248, 206, 72)),
        ],
        traits=Traits(energy=0.9, sociability=0.85, playfulness=0.75, focus=0.4, shyness=0.05),
        default_expression="excited",
        defaults={"arm_r": "hold", "arm_l": "hold", "prop": "bachi", "prop_l": "bachi"},
        sway_bones={"hair_back": 0.8},
        accent=(255, 110, 72),
        vfx="taiko",
        quirk="spins her drumsticks in a festival flourish",
        signature="Taiko Thunder Beat",
        chatter=("DON DON KA!", "Festival time!", "Feel that bass!", "Matsuri hype!", "One more beat!"),
        clips={
            "idle": clip(
                "idle",
                [
                    {"arm_r": K(v="hold"), "arm_l": K(v="hold")},
                    {"arm_r": K(v="hold", dy=-1), "arm_l": K(v="hold"), "head": K(dy=1)},
                    {"arm_r": K(v="hold"), "arm_l": K(v="hold", dy=-1)},
                    {"arm_r": K(v="hold"), "arm_l": K(v="hold"), "head": K(dy=1), "hat": K(v="tilt")},
                ],
                fps=3.5,
            ),
            "quirk": clip(
                "quirk",
                [
                    {"arm_r": K(v="wave"), "prop": K(v="bachispin"), "arm_l": K(v="hip"), "head": K(dx=-1)},
                    {"arm_r": K(v="wave", dy=-1), "prop": K(v="bachi"), "arm_l": K(v="hip"), "head": K(dx=1)},
                    {"arm_r": K(v="wave"), "prop": K(v="bachispin"), "arm_l": K(v="hold"), "hat": K(v="tilt")},
                    {"arm_r": K(v="up"), "prop": K(v="bachi"), "arm_l": K(v="up")},
                ],
                fps=6.0,
                expression="smug",
            ),
            "signature": clip(
                "signature",
                [
                    {"arm_r": K(v="up"), "prop": K(v="bachi"), "arm_l": K(v="fwd"), "prop_l": K(v="bachi"),
                     "leg_l": K(v="spread"), "torso": K(dy=-1), "head": K(dy=-1)},
                    {"arm_r": K(v="fwd"), "prop": K(v="taiko"), "arm_l": K(v="fwd", dy=1), "prop_l": K(v="bachi"),
                     "leg_l": K(v="spread"), "torso": K(dy=1), "head": K(dy=1)},
                    {"arm_r": K(v="fwd"), "prop": K(v="taiko"), "arm_l": K(v="up"), "prop_l": K(v="bachi"),
                     "leg_r": K(v="spread"), "torso": K(dy=0)},
                ],
                fps=6.5,
                expression="excited",
            ),
            "dance": clip(
                "dance",
                [
                    {"arm_r": K(v="up"), "arm_l": K(v="hip"), "leg_l": K(v="lift"), "torso": K(dx=-1)},
                    {"arm_r": K(v="fwd"), "arm_l": K(v="fwd"), "head": K(dy=1)},
                    {"arm_l": K(v="up"), "arm_r": K(v="hip"), "leg_r": K(v="lift"), "torso": K(dx=1)},
                    {"arm_r": K(v="fwd"), "arm_l": K(v="fwd"), "head": K(dy=1)},
                ],
                fps=5.5,
                expression="joy",
            ),
        },
    )
)
