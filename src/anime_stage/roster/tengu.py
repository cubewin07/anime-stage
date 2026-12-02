from anime_stage.engine.animation import K, clip
from anime_stage.roster import M, CharacterDef, Traits, register

register(
    CharacterDef(
        id="tengu",
        name="Crow Tengu",
        tagline="Mischievous winged mountain tengu wielding a gale-summoning leaf fan",
        home_scene="bamboo",
        parts_file="tengu.parts",
        materials=[
            M("hair", (46, 52, 74)),
            M("iris", (255, 194, 52)),
            M("cap", (208, 42, 54)),
            M("wing", (36, 42, 66)),
            M("top", (54, 96, 84)),
            M("sleeve", (54, 96, 84)),
            M("trim", (242, 236, 224), value_span=0.18),
            M("bottom", (44, 48, 68)),
            M("legwear", (240, 238, 246), value_span=0.16),
            M("shoe", (152, 88, 52)),
            M("wood", (138, 88, 52)),
            M("leaf", (62, 184, 96)),
        ],
        traits=Traits(energy=0.8, sociability=0.45, playfulness=0.85, focus=0.6, shyness=0.1),
        default_expression="smug",
        defaults={"arm_r": "hold", "prop": "fan", "back": "base"},
        sway_bones={"hair_back": 0.6, "back": 1.0},
        accent=(126, 214, 152),
        vfx="feathers",
        quirk="preens her crow wings and hops about",
        signature="Gale Feather Storm",
        chatter=("Caw! Outta my way!", "Nice hat you got...", "Feel the gale!", "Mountain boss here.", "Feather check!"),
        clips={
            "idle": clip(
                "idle",
                [
                    {"back": K(v="base")},
                    {"back": K(v="base"), "head": K(dy=1), "arm_l": K(dy=1), "arm_r": K(dy=1)},
                    {"back": K(v="flap"), "head": K(dy=0)},
                    {"back": K(v="base"), "head": K(dy=1)},
                ],
                fps=3.2,
            ),
            "quirk": clip(
                "quirk",
                [
                    {"back": K(v="flap"), "arm_l": K(v="hip"), "arm_r": K(v="hold"), "head": K(dx=-1), "leg_l": K(v="lift")},
                    {"back": K(v="swayl"), "arm_l": K(v="hip"), "arm_r": K(v="wave"), "head": K(dx=-1, dy=-1)},
                    {"back": K(v="flap"), "arm_l": K(v="out"), "arm_r": K(v="hold"), "leg_r": K(v="lift"), "root": K(dy=-2)},
                    {"back": K(v="base"), "arm_l": K(v="hip"), "arm_r": K(v="hold")},
                ],
                fps=5.0,
                expression="smug",
            ),
            "signature": clip(
                "signature",
                [
                    {"back": K(v="flap"), "arm_r": K(v="up"), "prop": K(v="fan"), "arm_l": K(v="out"),
                     "leg_l": K(v="spread"), "root": K(dy=-2)},
                    {"back": K(v="flap"), "arm_r": K(v="fwd"), "prop": K(v="fan"), "arm_l": K(v="back"),
                     "leg_r": K(v="tuck"), "torso": K(dx=1), "head": K(dx=1), "root": K(dy=-3)},
                    {"back": K(v="swayr"), "arm_r": K(v="out"), "prop": K(v="fan"), "arm_l": K(v="up"),
                     "leg_l": K(v="spread")},
                ],
                fps=6.5,
                expression="excited",
            ),
            "jump": clip(
                "jump",
                [
                    {"leg_l": K(v="step"), "leg_r": K(v="step"), "back": K(v="base"), "head": K(dy=1)},
                    {"leg_l": K(v="tuck"), "leg_r": K(v="tuck"), "arm_l": K(v="up"), "arm_r": K(v="up"),
                     "back": K(v="flap"), "head": K(dy=-1)},
                    {"leg_l": K(v="tuck"), "leg_r": K(v="lift"), "arm_l": K(v="out"), "arm_r": K(v="up"),
                     "back": K(v="flap")},
                    {"leg_l": K(v="stand"), "leg_r": K(v="lift"), "back": K(v="base")},
                ],
                loop=False,
                expression="joy",
            ),
        },
    )
)
