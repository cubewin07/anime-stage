from anime_stage.engine.animation import K, clip
from anime_stage.roster import M, CharacterDef, Traits, register

_BOB = {"head": K(dy=1), "hat": K(v="beat")}

register(
    CharacterDef(
        id="neko",
        name="Neko Hacker",
        tagline="Cyber DJ catgirl who drops beats from a holo-deck between hacks",
        home_scene="cyber",
        parts_file="neko.parts",
        materials=[
            M("hair", (236, 72, 196)),
            M("iris", (60, 230, 200)),
            M("fur", (236, 72, 196)),
            M("phone", (40, 38, 58), value_span=0.2),
            M("neon", (0, 230, 255), emissive=True),
            M("holo", (255, 92, 220), emissive=True),
            M("top", (52, 46, 82)),
            M("sleeve", (52, 46, 82)),
            M("trim", (0, 200, 235)),
            M("bottom", (255, 92, 170)),
            M("legwear", (40, 36, 60)),
            M("shoe", (240, 240, 250), value_span=0.2),
        ],
        traits=Traits(energy=0.8, sociability=0.6, playfulness=0.75, focus=0.6, shyness=0.25),
        default_expression="smug",
        sway_bones={"hair_back": 1.0, "tail": 1.0},
        accent=(0, 230, 255),
        vfx="neon",
        quirk="nods to the beat and checks her holo-phone",
        signature="Holo-Deck Drop",
        chatter=("Nya~ drop it!", "Bass go brrr", "Hacking... nya.", "Ping me later", "BPM: 174!"),
        clips={
            "idle": clip(
                "idle",
                [{}, _BOB, {}, _BOB, {}, {"head": K(dy=1), "arm_l": K(dy=1), "arm_r": K(dy=1)}],
                fps=4.0,
            ),
            "signature": clip(
                "signature",
                [
                    {"arm_l": K(v="fwd"), "arm_r": K(v="fwd"), "prop": K(v="deck"), "head": K(dy=1),
                     "hat": K(v="beat")},
                    {"arm_l": K(v="fwd", dy=1), "arm_r": K(v="fwd"), "prop": K(v="deckb")},
                    {"arm_l": K(v="fwd"), "arm_r": K(v="fwd", dy=1), "prop": K(v="deck"), "head": K(dy=1),
                     "hat": K(v="beat")},
                    {"arm_l": K(v="up"), "arm_r": K(v="fwd"), "prop": K(v="deckb"), "head": K(dx=-1)},
                ],
                fps=6.0,
                expression="excited",
            ),
            "quirk": clip(
                "quirk",
                [
                    {"arm_r": K(v="hold"), "prop": K(v="phone"), "arm_l": K(v="hip"), "head": K(dy=1)},
                    {"arm_r": K(v="hold"), "prop": K(v="phone"), "arm_l": K(v="hip"), "head": K(dy=1),
                     "tail": K(v="swayr")},
                    {"arm_r": K(v="hold"), "prop": K(v="phone"), "arm_l": K(v="hip"), "head": K(dy=1),
                     "hat": K(v="beat")},
                ],
                fps=2.5,
                expression="focused",
            ),
        },
    )
)
