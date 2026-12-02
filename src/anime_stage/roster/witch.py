from anime_stage.engine.animation import K, clip
from anime_stage.roster import M, CharacterDef, Traits, register

register(
    CharacterDef(
        id="witch",
        name="Starlight Witch",
        tagline="Bookish star witch who rides moonbeams and calls down starfall",
        home_scene="shrine",
        parts_file="witch.parts",
        materials=[
            M("hair", (196, 170, 255)),
            M("iris", (120, 90, 230)),
            M("hat", (78, 56, 150)),
            M("gold", (255, 206, 84)),
            M("cape", (64, 44, 128)),
            M("lining", (210, 50, 90)),
            M("top", (120, 84, 200)),
            M("sleeve", (120, 84, 200)),
            M("bottom", (96, 64, 176)),
            M("legwear", (52, 40, 70)),
            M("shoe", (84, 54, 44)),
            M("wood", (150, 96, 56)),
            M("star", (255, 236, 120), emissive=True),
            M("book", (150, 40, 70)),
            M("paper", (250, 240, 214), value_span=0.2),
        ],
        traits=Traits(energy=0.35, sociability=0.55, playfulness=0.45, focus=0.85, shyness=0.4),
        default_expression="neutral",
        sway_bones={"hair_back": 1.0, "back": 1.0},
        z_overrides={"back": 2},
        accent=(200, 170, 255),
        vfx="stars",
        levitates=True,
        quirk="reads a floating grimoire",
        signature="Starfall Circle",
        chatter=("By the stars!", "Footnote 47...", "Hat stays ON.", "Tea, anyone?", "Twinkle twinkle~"),
        clips={
            "idle": clip(
                "idle",
                [
                    {}, {"hat": K(v="bob")},
                    {"head": K(dy=1), "arm_l": K(dy=1), "arm_r": K(dy=1)},
                    {"head": K(dy=1), "arm_l": K(dy=1), "arm_r": K(dy=1)},
                ],
                fps=2.2,
            ),
            "signature": clip(
                "signature",
                [
                    {"arm_r": K(v="up"), "prop": K(v="raised"), "arm_l": K(v="out"), "head": K(dy=-1)},
                    {"arm_r": K(v="up", dy=-1), "prop": K(v="raised"), "arm_l": K(v="out"), "head": K(dy=-1),
                     "hat": K(v="bob")},
                    {"arm_r": K(v="up"), "prop": K(v="raised"), "arm_l": K(v="up"), "head": K(dy=-1)},
                ],
                fps=5.0,
                expression="excited",
            ),
            "quirk": clip(
                "quirk",
                [
                    {"arm_l": K(v="fwd"), "prop_l": K(v="book"), "head": K(dy=1)},
                    {"arm_l": K(v="fwd", dy=-1), "prop_l": K(v="book", dy=-1), "head": K(dy=1)},
                    {"arm_l": K(v="fwd"), "prop_l": K(v="book"), "head": K(dy=1), "hat": K(v="bob")},
                ],
                fps=1.6,
                expression="focused",
            ),
        },
    )
)
