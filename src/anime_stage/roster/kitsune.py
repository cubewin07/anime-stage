from anime_stage.engine.animation import K, clip
from anime_stage.roster import M, CharacterDef, Traits, register

register(
    CharacterDef(
        id="kitsune",
        name="Sakura Kitsune",
        tagline="Mischievous shrine fox maiden with a fluffy tail, paper fan & foxfire",
        home_scene="sakura",
        parts_file="kitsune.parts",
        materials=[
            M("hair", (255, 168, 206)),
            M("iris", (255, 176, 48)),
            M("fur", (255, 138, 56)),
            M("cream", (255, 238, 214)),
            M("top", (250, 246, 255), value_span=0.18),
            M("sleeve", (250, 246, 255), value_span=0.18),
            M("trim", (226, 46, 78)),
            M("bottom", (212, 34, 66)),
            M("legwear", (212, 34, 66)),
            M("shoe", (246, 240, 232)),
            M("wood", (168, 104, 62)),
        ],
        traits=Traits(energy=0.65, sociability=0.7, playfulness=0.9, focus=0.35, shyness=0.1),
        default_expression="happy",
        sway_bones={"hair_back": 1.0, "tail": 1.0},
        accent=(255, 165, 210),
        vfx="foxfire",
        quirk="grooms her tail, ears twitching",
        signature="Foxfire Fan Dance",
        chatter=("Kon kon~!", "Tail floof check!", "Fox magic time!", "Hehe, gotcha~", "Shrine snacks?"),
        clips={
            "idle": clip(
                "idle",
                [
                    {}, {}, {"head": K(dy=1), "arm_l": K(dy=1), "arm_r": K(dy=1)},
                    {"head": K(dy=1), "arm_l": K(dy=1), "arm_r": K(dy=1), "hat": K(v="twitch")},
                    {}, {}, {"head": K(dy=1), "arm_l": K(dy=1), "arm_r": K(dy=1)},
                    {"head": K(dy=1), "arm_l": K(dy=1), "arm_r": K(dy=1)},
                ],
                fps=2.6,
            ),
            "signature": clip(
                "signature",
                [
                    {"arm_r": K(v="up"), "prop": K(v="fan"), "arm_l": K(v="out"), "leg_l": K(v="spread"),
                     "head": K(dx=-1)},
                    {"arm_r": K(v="up", dy=-1), "prop": K(v="fan"), "arm_l": K(v="out"), "leg_l": K(v="spread"),
                     "head": K(dx=-1), "tail": K(v="swayr")},
                    {"arm_r": K(v="wave"), "prop": K(v="fan"), "arm_l": K(v="hip"), "leg_r": K(v="lift"),
                     "tail": K(v="swayl")},
                    {"arm_r": K(v="out"), "prop": K(v="fan"), "arm_l": K(v="up"), "prop_l": K(v="ofuda"),
                     "leg_r": K(v="lift"), "head": K(dx=1)},
                ],
                fps=5.0,
                expression="wink",
            ),
            "quirk": clip(
                "quirk",
                [
                    {"arm_l": K(v="fwd"), "arm_r": K(v="hip"), "head": K(dx=1, dy=1), "tail": K(v="swayr", dx=1)},
                    {"arm_l": K(v="fwd", dy=1), "arm_r": K(v="hip"), "head": K(dx=1, dy=1), "tail": K(v="swayr")},
                    {"arm_l": K(v="fwd"), "arm_r": K(v="hip"), "head": K(dx=1, dy=1), "tail": K(v="swayr", dx=1),
                     "hat": K(v="twitch")},
                    {"arm_l": K(v="fwd", dy=1), "arm_r": K(v="hip"), "head": K(dx=1, dy=1), "tail": K(v="swayr")},
                ],
                fps=3.0,
                expression="joy",
            ),
            "dance": clip(
                "dance",
                [
                    {"arm_r": K(v="up"), "prop": K(v="fan"), "arm_l": K(v="hip"), "leg_l": K(v="lift"),
                     "torso": K(dx=-1), "head": K(dx=-1), "tail": K(v="swayr")},
                    {"arm_r": K(v="out"), "prop": K(v="fan"), "arm_l": K(v="out"), "head": K(dy=1)},
                    {"arm_l": K(v="up"), "arm_r": K(v="hip"), "leg_r": K(v="lift"), "torso": K(dx=1),
                     "head": K(dx=1), "tail": K(v="swayl")},
                    {"arm_r": K(v="out"), "prop": K(v="fan"), "arm_l": K(v="out"), "head": K(dy=1)},
                ],
                fps=5.0,
                expression="sing",
            ),
        },
    )
)
