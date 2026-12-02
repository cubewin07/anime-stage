from anime_stage.engine.animation import K, clip
from anime_stage.roster import M, CharacterDef, Traits, register

register(
    CharacterDef(
        id="ronin",
        name="Storm Ronin",
        tagline="Stoic wandering swordsman whose iaijutsu splits the thunder",
        home_scene="rooftop",
        parts_file="ronin.parts",
        materials=[
            M("hair", (58, 64, 132)),
            M("iris", (120, 170, 255)),
            M("scarf", (214, 36, 52)),
            M("top", (52, 58, 84)),
            M("sleeve", (52, 58, 84)),
            M("trim", (30, 30, 40)),
            M("bottom", (74, 72, 92)),
            M("legwear", (74, 72, 92)),
            M("shoe", (60, 48, 40)),
            M("hilt", (46, 34, 30)),
            M("guard", (220, 180, 80)),
            M("steel", (200, 210, 228), value_span=0.25),
            M("edge", (150, 220, 255), emissive=True),
            M("sheath", (40, 32, 44)),
        ],
        traits=Traits(energy=0.45, sociability=0.3, playfulness=0.2, focus=0.95, shyness=0.35),
        default_expression="focused",
        defaults={"arm_l": "hold", "prop_l": "saya"},
        sway_bones={"hair_back": 0.5, "back": 1.0},
        accent=(150, 200, 255),
        vfx="lightning",
        quirk="meditates, polishing his blade",
        signature="Raijin Iaijutsu",
        chatter=("...", "Steel decides.", "Hmph.", "The storm waits.", "Again."),
        clips={
            "signature": clip(
                "signature",
                [
                    {"arm_r": K(v="hold"), "arm_l": K(v="hold"), "leg_l": K(v="spread"), "head": K(dy=1),
                     "torso": K(dy=1)},
                    {"arm_r": K(v="fwd"), "prop": K(v="katana"), "arm_l": K(v="back"), "leg_l": K(v="spread"),
                     "leg_r": K(v="tuck"), "torso": K(dx=1), "head": K(dx=1), "back": K(v="swayl")},
                    {"arm_r": K(v="out"), "prop": K(v="katana"), "arm_l": K(v="back"), "leg_l": K(v="spread"),
                     "torso": K(dx=2), "head": K(dx=2), "back": K(v="swayl")},
                    {"arm_r": K(v="up"), "prop": K(v="katanaup"), "arm_l": K(v="hold"), "leg_l": K(v="spread")},
                ],
                fps=6.0,
                loop=True,
                expression="angry",
            ),
            "quirk": clip(
                "quirk",
                [
                    {"leg_l": K(v="sit"), "leg_r": K(v="sit"), "arm_l": K(v="hold"), "arm_r": K(v="hold"),
                     "prop_l": K(hide=True)},
                    {"leg_l": K(v="sit"), "leg_r": K(v="sit"), "arm_l": K(v="hold"), "arm_r": K(v="hold"),
                     "prop_l": K(hide=True), "head": K(dy=1)},
                ],
                fps=0.8,
                expression="calm",
            ),
            "dash": clip(
                "dash",
                [
                    {"leg_l": K(v="spread"), "leg_r": K(v="tuck"), "arm_l": K(v="hold"), "arm_r": K(v="back"),
                     "head": K(dx=1, dy=1), "torso": K(dx=1), "back": K(v="swayl")},
                    {"leg_l": K(v="tuck"), "leg_r": K(v="spread"), "arm_l": K(v="hold"), "arm_r": K(v="back"),
                     "head": K(dx=1), "torso": K(dx=1), "back": K(v="swayl")},
                ],
                fps=12.0,
                expression="focused",
            ),
        },
    )
)
