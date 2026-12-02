from anime_stage.engine.animation import K, clip
from anime_stage.roster import M, CharacterDef, Traits, register

register(
    CharacterDef(
        id="mecha",
        name="Chibi Mecha",
        tagline="Pocket super-robot with a jet pack, LED visor and beam saber",
        home_scene="cyber",
        parts_file="mecha.parts",
        materials=[
            M("armor", (238, 240, 250), value_span=0.22),
            M("blue", (52, 104, 230)),
            M("red", (226, 46, 62)),
            M("metal", (120, 128, 150)),
            M("skin", (150, 156, 176)),  # exposed joints on the base arms/legs
            M("visor", (24, 30, 52)),
            M("led", (80, 255, 200), emissive=True),
            M("core", (90, 210, 255), emissive=True),
            M("gold", (255, 200, 60)),
            M("flame", (255, 150, 40), emissive=True),
            M("beam", (255, 90, 160), emissive=True),
            M("top", (52, 104, 230)),
            M("sleeve", (52, 104, 230)),
            M("bottom", (238, 240, 250), value_span=0.22),
            M("legwear", (52, 104, 230)),
            M("shoe", (226, 46, 62)),
        ],
        style={
            "eyes": ["mecha.eyes"],
            "mouth": [],
            "cheek": [],
            "hair_front": [],
            "hair_back": [],
        },
        traits=Traits(energy=0.75, sociability=0.55, playfulness=0.5, focus=0.7, shyness=0.15),
        default_expression="neutral",
        sway_bones={},
        accent=(90, 210, 255),
        vfx="thrusters",
        quirk="runs a diagnostics scan",
        signature="Jet Boost Saber",
        chatter=("BEEP BOOP.", "Systems: OK!", "Target locked.", "Boost ready!", "01101000 01101001"),
        clips={
            "jump": clip(
                "jump",
                [
                    {"leg_l": K(v="step"), "leg_r": K(v="step"), "arm_l": K(v="back"), "arm_r": K(v="back"),
                     "head": K(dy=1)},
                    {"leg_l": K(v="tuck"), "leg_r": K(v="tuck"), "arm_l": K(v="up"), "arm_r": K(v="up"),
                     "back": K(v="boost")},
                    {"leg_l": K(v="tuck"), "leg_r": K(v="lift"), "arm_l": K(v="out"), "arm_r": K(v="up"),
                     "back": K(v="boost")},
                    {"leg_l": K(v="stand"), "leg_r": K(v="lift"), "arm_l": K(v="out"), "arm_r": K(v="out")},
                ],
                loop=False,
                expression="excited",
            ),
            "signature": clip(
                "signature",
                [
                    {"arm_r": K(v="up"), "prop": K(v="saber"), "arm_l": K(v="out"), "leg_l": K(v="spread"),
                     "back": K(v="boost")},
                    {"arm_r": K(v="up", dy=-1), "prop": K(v="saber"), "arm_l": K(v="out"),
                     "leg_l": K(v="spread"), "back": K(v="boost"), "head": K(dy=-1)},
                    {"arm_r": K(v="fwd"), "prop": K(v="saber"), "arm_l": K(v="back"), "leg_r": K(v="tuck"),
                     "back": K(v="boost")},
                ],
                fps=6.0,
                expression="angry",
            ),
            "quirk": clip(
                "quirk",
                [
                    {"arm_l": K(v="hip"), "arm_r": K(v="hip"), "head": K(dx=-1)},
                    {"arm_l": K(v="hip"), "arm_r": K(v="hip"), "head": K(dx=1)},
                    {"arm_l": K(v="hip"), "arm_r": K(v="wave")},
                ],
                fps=2.5,
                expression="focused",
            ),
            "dash": clip(
                "dash",
                [
                    {"leg_l": K(v="spread"), "leg_r": K(v="tuck"), "arm_l": K(v="back"), "arm_r": K(v="back"),
                     "head": K(dx=1), "torso": K(dx=1), "back": K(v="boost")},
                    {"leg_l": K(v="tuck"), "leg_r": K(v="spread"), "arm_l": K(v="back"), "arm_r": K(v="back"),
                     "head": K(dx=1), "torso": K(dx=1), "back": K(v="boost")},
                ],
                fps=12.0,
                expression="focused",
            ),
        },
    )
)
