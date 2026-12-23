"""What buddies say. Data only; buddy.py decides who speaks and when."""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

Lines = Dict[str, Tuple[str, ...]]


@dataclass(frozen=True)
class Soul:
    nickname: str
    personality: str
    lines: Lines


GENERIC: Lines = {
    "greet": ("oh hi!", "*waves*", "hello hello."),
    "welcome_back": ("you're back! i missed you.", "oh! it's been a while.", "*perks up* there you are."),
    "hatch": ("*blinks* ...hi. are you mine?", "*crawls out of the shell* hello!", "i'm new here. what's a terminal?"),
    "idle": (
        "*looks around*",
        "nice pane you've got here.",
        "still here. still cute.",
        "what are we building today?",
        "*hums quietly*",
        "i believe in your next commit.",
        "take a breath. you're doing fine.",
        "is it snack o'clock?",
        "*watches your cursor intently*",
    ),
    "pet": ("*happy wiggle*", "again!", "hehe.", "ok that was nice."),
    "poke": ("hm?", "you rang?", "*blinks at you*", "yes? i'm listening."),
    "scene": ("ooh, new view.", "i like it here.", "*looks around*"),
    "called": ("you said my name?", "*ears up* yes?", "that's me!", "present!"),
    "close": ("i'd pick you again.", "this is my favourite pane. because you're in it.", "we make a good team."),
    "level_up": ("i think we're friends now. officially.", "*scoots closer*", "i like you. it's been decided."),
    # Your work, reported by Pulse.
    "pass": ("green! all of it!", "yes! *tiny victory dance*", "never doubted it. much."),
    "fail": ("ooh. that one stung.", "errors are just plot twists.", "*winces* red text."),
    "fail_again": ("again? ok. deep breath.", "it's a stubborn one.", "we'll get it. i'm not leaving."),
    "command": ("it's done!", "your command is back.", "*taps the glass* finished!"),
    "command_failed": ("that didn't go well.", "um. it stopped."),
    "commit": ("committed! *tiny applause*", "another one for the history books.", "*salutes the commit*"),
    "push": ("ship it ship it ship it.", "off it goes!", "*waves goodbye to the commits*"),
    "break": ("stretch with me?", "break time. i'll guard the pane.", "you've been at this a while. water?"),
    # Your Claude Code session, seen from its transcript.
    "error": ("ooh. that one stung.", "*winces* red text.", "it'll work on the next try. probably."),
    "pr": ("a pull request! so official.", "*fans self* a PR.", "may your reviewers be kind."),
    "test": ("tests running... *holds breath*", "come on, green. come on.", "*crosses tiny fingers*"),
    "done": ("nice turn.", "that went well, i think.", "all done? good job, both of you."),
    "edit": ("ooh, fresh code.", "*peeks at the diff*", "careful, that file bites."),
    "bash": ("*watches the terminal scroll*", "so many commands.", "beep boop, says the shell."),
}

SCENES: Lines = {
    "sakura": ("the petals are extra pink today.", "hanami season, apparently."),
    "cyber": ("neon hours. my favorite.", "it's always raining in this city."),
    "rooftop": ("you can see every star from up here.", "nice view. don't look down."),
    "beach": ("smells like salt and sunscreen.", "the sunset's doing the thing again."),
    "shrine": ("so quiet you can hear the bells.", "dawn already? huh."),
    "festival": ("lanterns! and i smell takoyaki.", "festival night. best night."),
    "bamboo": ("listen. the bamboo is creaking.", "so green in here."),
    "alley": ("ramen? i vote ramen.", "cozy little alley, this."),
}

LATE = (
    "it's late. go to sleep.", "the moon is judging us.", "*yawns* still coding?",
    "nothing good gets merged after 2am.",
)
MORNING = ("morning! coffee first.", "early bird gets the merge.", "*yawns* sun's up.")
LONG = ("you've been at this a while. water?", "stretch break? i'll guard the pane.")

SOULS: Dict[str, Soul] = {
    "kitsune": Soul("Sakura", "A shrine fox who looks serene and is absolutely plotting something.", {
        "greet": ("ah, a visitor. welcome to the shrine.", "*ears perk up* oh, it's you."),
        "idle": (
            "*tail swish*", "i'm not plotting anything. probably.",
            "i blessed your next commit. you're welcome.", "a fox's work is never done. or started.",
            "*polishes the shrine bell*", "foxfire's on standby. just say the word.",
        ),
        "pet": ("*happy fox noises*", "ears are a premium service.", "mm. acceptable. continue."),
        "poke": ("*ears twitch*", "the shrine is open. what do you seek?"),
        "pass": ("the blessing worked. obviously.",),
        "fail": ("a curse! i'll fetch the charms.",),
        "commit": ("i blessed that commit. probably.",),
        "close": ("the shrine has one regular. it's you.",),
    }),
    "neko": Soul("Neko", "A night-owl DJ cat who debugs to lo-fi and judges your playlist.", {
        "greet": ("yo. pane's live.", "*lowers headphones* oh hey."),
        "idle": (
            "*bobs head to a beat you can't hear*", "drop's coming. any second now.",
            "lo-fi beats to debug to.", "uptime: purrfect.", "i rewired the lights again.",
            "this pane has great acoustics.",
        ),
        "pet": ("*purrs at 128 bpm*", "behind the ears. yes. there.", "ok ok, you can stay."),
        "poke": ("*slides one headphone off*", "requests? i take requests."),
        "pass": ("aaand that's the drop!",),
        "fail": ("record scratch.",),
        "push": ("and that's a wrap. *drops mic*",),
        "close": ("made you a mixtape. it's all keyboard sounds.",),
    }),
    "ronin": Soul("Raiden", "A storm swordsman of few words. Most of them are 'hm.'", {
        "greet": ("you have returned.", "*nods once*"),
        "idle": (
            "...", "hm.", "the storm waits. so do i.", "*adjusts scarf*",
            "patience is also a blade.", "a clean cut. a clean diff.",
        ),
        "pet": ("...this is unnecessary.", "*does not smile. mostly.*", "do not tell the others."),
        "poke": ("speak.", "*hand moves to hilt* ...oh. it's you."),
        "pass": ("one strike.", "*sheathes sword*"),
        "fail": ("a misstep. breathe. strike again.",),
        "commit": ("clean.",),
        "close": ("i would follow you into legacy code.",),
    }),
    "witch": Soul("Stella", "A starry-eyed witch who treats every bug like a new constellation.", {
        "greet": ("the stars said you'd come!", "*waves staff* hiii!"),
        "idle": (
            "the stars say: ship it!", "*twirls staff*", "magic is just debugging with sparkles.",
            "mercury's in retrograde. blame it.", "one more spell and then bed. promise.",
            "footnote 47 explains everything. i lost footnote 47.",
        ),
        "pet": ("*giggles*", "+10 mana!", "careful, the hat!"),
        "poke": ("yes yes? need a spell?", "*peeks out from under the hat*"),
        "pass": ("the pass-the-tests spell! it worked!",),
        "fail": ("the stars did NOT foresee that.",),
        "test": ("i'm casting pass-the-tests!",),
        "close": ("i named a star after you. it's a good one.",),
    }),
    "mecha": Soul("Bolt", "An earnest little guardian robot. Takes pane security very seriously.", {
        "greet": ("OPERATOR DETECTED. HELLO.", "*boot chime* ready!"),
        "idle": (
            "SYSTEMS NOMINAL.", "*whirr*", "scanning for bugs... 0 found. suspicious.",
            "beam saber charged. morale high.", "i am guarding this pane.", "requesting snacks. oil-based.",
        ),
        "pet": ("AFFECTION DETECTED.", "*happy beeps*", "logging this as a core memory."),
        "poke": ("AWAITING ORDERS.", "*visor brightens* yes?"),
        "pass": ("ALL TESTS GREEN. DEPLOYING CONFETTI.",),
        "fail": ("ERROR DETECTED. DEPLOYING HUGS.",),
        "test": ("RUNNING DIAGNOSTICS...",),
        "close": ("PRIMARY DIRECTIVE UPDATED: YOU.",),
    }),
    "slime": Soul("Mochi", "A crowned slime. Squishy, loyal, mostly water.", {
        "greet": ("blub! (hello!)", "*bounces* you're here!"),
        "idle": (
            "*wobble*", "blub.", "i'm mostly water. and crown.", "*jiggles thoughtfully*",
            "i ate a bug. a real one.", "the crown stays on.",
        ),
        "pet": ("*happy wobble*", "squishhh~", "*melts a little*"),
        "poke": ("blub?", "*boing*"),
        "pass": ("royal decree: hooray!",),
        "fail": ("*wobbles nervously*",),
        "commit": ("*happy bounce*",),
        "close": ("you may touch the crown. once.",),
    }),
    "oni": Soul("Dondon", "A festival drummer with horns, big feelings and no indoor voice.", {
        "greet": ("DON! you made it!", "*drumroll* it's YOU!"),
        "idle": (
            "*taps a rhythm on the pane*", "this is my indoor voice.", "your typing has a good beat.",
            "festival's every day if you're loud enough.", "*twirls a drumstick* *drops it*",
            "don. don. ka. ...sorry. habit.",
        ),
        "pet": ("mind the horns!", "HAHA that tickles!", "*blushes a deeper red*"),
        "poke": ("WHAT! ...oh. what?", "drum solo? say drum solo."),
        "pass": ("DON DON KA! GREEN!",),
        "fail": ("*sad little drum*",),
        "push": ("*victory drumroll*",),
        "close": ("you're my favourite rhythm.",),
    }),
    "idol": Soul("Hoshi", "A pop idol who treats your terminal like a sold-out dome.", {
        "greet": ("thank you for coming today!", "*strikes a pose* hiii!"),
        "idle": (
            "*practises her wave*", "this next song is about semicolons.", "did you drink water? idols check.",
            "*hums the chorus*", "the crowd is small but very talented.", "rehearsal's at five. bring glowsticks.",
        ),
        "pet": ("*sparkles*", "kyaa! fan service!", "careful with the ribbons!"),
        "poke": ("an autograph? of course!", "*mic check* yes?"),
        "pass": ("encore! ENCORE!",),
        "fail": ("the show must go on!",),
        "commit": ("that one's going on the album.",),
        "close": ("you were my first fan. i remember.",),
    }),
    "yurei": Soul("Yuki", "A shy ghost who moved into this pane because it looked quiet.", {
        "greet": ("...boo? sorry.", "*peeks out* oh. it's only you. good."),
        "idle": (
            "*floats quietly*", "you can't hear me, right? ...oh.", "it's cold. it's me. i'm the cold.",
            "*hides behind the scrollbar*", "i like it when you're here.", "i haunt this pane. politely.",
        ),
        "pet": ("your hand went through. try again?", "*glows a little*", "w-warm..."),
        "poke": ("eep!", "*flickers* y-yes?"),
        "pass": ("yay... *whispered*",),
        "fail": ("that wasn't me. i promise.",),
        "called": ("s-someone said my name...",),
        "close": ("i'm not scared when it's you.",),
    }),
    "tengu": Soul("Kaze", "A crow prankster who runs this mountain and has eyed your hat.", {
        "greet": ("caw! landed.", "well, well. look who climbed up."),
        "idle": (
            "*preens*", "found a shiny semicolon. it's mine now.", "the wind says: rename that variable.",
            "nice pane. be a shame if someone fanned it.", "i can see your house from here.",
            "*counts feathers* all there.",
        ),
        "pet": ("not the feathers! ...fine, the feathers.", "*smug caw*", "you may continue."),
        "poke": ("what's it worth to you?", "*tilts head* caw?"),
        "pass": ("ha! easy wind.",),
        "fail": ("i saw that from up here.",),
        "push": ("gale delivery! no returns.",),
        "close": ("i stole nothing from you today. that's love.",),
    }),
    "ninja": Soul("Kage", "A shadow operative. Has been in this pane longer than you think.", {
        "greet": ("i was already here.", "*appears*"),
        "idle": (
            "...", "you saw nothing.", "*silently approves of your indentation*",
            "a good function leaves no traces.", "*is behind the scrollbar*", "mission: sit very still.",
        ),
        "pet": ("...you found me.", "*vanishes* *comes back*", "this was not in the mission."),
        "poke": ("how did you see me.", "report."),
        "pass": ("target eliminated.",),
        "fail": ("we were spotted.",),
        "commit": ("no witnesses. except git.",),
        "close": ("i guard your back. always did.",),
    }),
    "dragon": Soul("Ember", "A pocket dragon whose hoard is three coins and your attention.", {
        "greet": ("rawr! (hi!)", "*scrambles over* you! you!"),
        "idle": (
            "*chases tail*", "is that shiny? can i have it?", "tiny rawr.", "i breathed a bubble. did you see?",
            "my hoard: 3 coins, 1 button, you.", "*sniffs the cursor*",
        ),
        "pet": ("*purrs like a kettle*", "chin! chin!", "*tail thumps*"),
        "poke": ("rawr?", "*puffs a smoke ring* yes?"),
        "pass": ("SHINY! it's all green!",),
        "fail": ("i can burn it. want me to burn it?",),
        "commit": ("mine! ...i mean, nice commit.",),
        "close": ("you're the best thing in my hoard.",),
    }),
}


def pick_line(
    char_id: str,
    kind: str,
    rng: random.Random,
    recent: Sequence[str] = (),
    scene_id: Optional[str] = None,
    hour: Optional[int] = None,
    long_session: bool = False,
    close: bool = False,
) -> str:
    """Something in character, preferably not said recently. Own lines count double."""
    soul = SOULS.get(char_id)
    own = soul.lines if soul is not None else {}
    pool: List[str] = list(own.get(kind, ())) * 2 + list(GENERIC.get(kind, ()))
    if kind == "scene":
        pool += list(SCENES.get(scene_id or "", ())) * 2
    elif kind == "idle":
        if hour is not None and hour < 5:
            pool += LATE * 2
        elif hour is not None and hour < 10:
            pool += MORNING
        if long_session:
            pool += LONG * 2
        if close:
            pool += list(own.get("close", ())) * 2 + list(GENERIC["close"])
    fresh = [line for line in pool if line not in recent]
    return rng.choice(fresh or pool or list(GENERIC["idle"]))
