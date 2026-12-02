from anime_stage.engine.animation import K, clip
from anime_stage.engine.rig import Bone, Skeleton
from anime_stage.roster import M, CharacterDef, Traits, register

SLIME_SKELETON = Skeleton(
    [
        Bone("root"),
        Bone("body", parent="root", part="body", z=10, offset=(0, 0)),
        Bone("eyes", parent="body", anchor="eyes", part="eyes", z=20),
        Bone("mouth", parent="body", anchor="mouth", part="mouth", z=20),
        Bone("cheek", parent="body", anchor="cheek", part="cheek", z=21),
        Bone("hat", parent="body", anchor="hat", part="hat", z=30),
        Bone("fx", parent="body", anchor="fx", part="fx", z=40),
    ]
)
SLIME_SLOTS = {"body": "body", "eyes": "eyes", "mouth": "mouth", "cheek": "cheek", "hat": "hat", "fx": "fx"}
SLIME_DEFAULTS = {"body": "base", "hat": "base", "eyes": "open", "mouth": "small", "cheek": "soft"}


def B(v: str, **kw: int) -> dict:
    return {"body": K(v=v), **{k: K(dy=d) for k, d in kw.items()}}


SLIME_CLIPS = {
    "idle": clip("idle", [B("base"), B("base"), B("squish"), B("base")], fps=2.4),
    "walk": clip("walk", [B("squish"), B("base"), B("stretch"), B("base")], fps=7.0),
    "dash": clip("dash", [B("squish"), B("stretch")], fps=12.0, expression="focused"),
    "jump": clip("jump", [B("squish"), B("stretch"), B("base"), B("squish")], loop=False, expression="joy"),
    "dance": clip(
        "dance",
        [B("squish"), {"body": K(v="stretch"), "hat": K(v="tilt")}, B("base"), {"body": K(v="base", dx=1)}],
        fps=5.0,
        expression="sing",
    ),
    "wave": clip("wave", [B("base"), {"body": K(v="base"), "hat": K(v="tilt")}], fps=4.0, expression="joy"),
    "sleep": clip("sleep", [B("melt"), B("melt")], fps=0.8, expression="asleep"),
    "signature": clip(
        "signature",
        [B("squish"), {"body": K(v="stretch"), "hat": K(dy=-3)}, {"body": K(v="stretch"), "hat": K(dy=-2)},
         B("base")],
        fps=6.0,
        expression="excited",
    ),
    "special": clip("special", [B("squish"), B("stretch")], fps=8.0, expression="excited"),
    "quirk": clip(
        "quirk",
        [B("base"), B("squish"), B("melt"), B("melt"), B("squish"), B("stretch")],
        fps=2.5,
        expression="smug",
    ),
}

register(
    CharacterDef(
        id="slime",
        name="King Slime",
        tagline="Jiggly crowned slime monarch who rules by bouncing",
        home_scene="beach",
        parts_file="slime.parts",
        materials=[
            M("slime", (70, 180, 255)),
            M("iris", (40, 70, 170)),
            M("gold", (255, 206, 70)),
            M("ruby", (230, 40, 80)),
        ],
        skeleton=SLIME_SKELETON,
        base_clips=SLIME_CLIPS,
        base_defaults=SLIME_DEFAULTS,
        flipped=(),
        slots=SLIME_SLOTS,
        sway_bones={},
        traits=Traits(energy=0.6, sociability=0.85, playfulness=0.8, focus=0.2, shyness=0.05),
        default_expression="happy",
        accent=(120, 200, 255),
        vfx="bubbles",
        quirk="melts into a puddle and reforms",
        signature="Royal Bounce",
        chatter=("Bloop!", "Bow to the jiggle", "Royal decree: snacks", "Squish!", "*wobble*"),
    )
)
