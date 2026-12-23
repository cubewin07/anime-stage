# anime-stage

Full-screen pixel-art anime chibis, softly shaded and fully animated, designed for spare terminal panels (such as **Herdr** panes).

![Four characters on the Sakura Twilight stage](docs/stage.png)

![The full cast of twelve](docs/cast.png)

Launch it in an unused terminal pane, pick one or multiple retro pixel-art anime characters from an interactive multi-select picker with a live preview, and let them take over 100% of the terminal window edge-to-edge.

## Features

- **Procedural Cel-Shaded Characters:** Every character is drawn from smooth signed-distance shapes posed on a continuous skeleton, then resolved into crisp pixel art at exactly the size the terminal needs — no sprite sheets and no rescaling, so every character shares one pixel grid at any pane size. Big layered anime eyes with catchlights and lashes, hair drawn as pointed locks that fade into a second colour, frills, ribbons and pleats, hand-picked shadow colours, warm plum line work instead of black outlines, form shading and cast shadows that follow the scene's key light, rim light, emissive glows, expressive faces, and eased keyframe motion played on twos with breathing, blinking, weight shifts and trailing hair, tails, sleeves and scarves.
- **Retro Kitty Pixel Grid + TrueColor Half-Block Fallback:** Automatically uses **Kitty Graphics Protocol** in **Herdr**, **Ghostty**, **Kitty**, and **WezTerm** (`--renderer auto`), rendering on a virtual pixel canvas of up to `640px` that always divides your pane by a whole number, so one drawn pixel is exactly 1×1, 2×2, 3×3 or 4×4 screen pixels and the art is never blurred, with zlib raw RGB transport (plus optional CRT scanlines via `c` / `--scanlines`), or falls back to 24-bit Unicode half-blocks (`▀`), where characters are redrawn natively for the coarser grid with simplified faces instead of being shrunk (`g` to toggle live).
- **Interactive Multi-Select Picker:** Browse all 12 built-in and custom characters with scrolling, view personality traits and quirks, toggle as many as you want with `Space`, and watch a **live animated preview** cycling through quirks, signatures, and emotes before launching.
- **Buddies:** By default the characters are calm companions in the spirit of Claude Code's `/buddy`: they hatch from an egg, rest beside your work, say something now and then, like being petted, and remember you. See [Buddies](#buddies).
- **Personality AI, Relationships & Chatter:** In the lively feel (`f` or `--feel lively`), the characters roam the stage. Each has traits (`energy`, `sociability`, `playfulness`, `focus`, `shyness`), drifting needs, moods, pair-specific interactions (spars, tea time, concerts, chases, and more), and speech-bubble chatter (`t` to toggle), alongside jump/dash physics, afterimages, and world-space VFX across 10 actions.
- **Work Companion:** With [Pulse](https://github.com/cubewin07/pulse) running, the characters react to your tests, builds, git activity and coding agents, sleep while you are away, and remind you to take a break (`w` to toggle). See [Work companion](#work-companion).
- **Two Full-Screen Layout Modes:**
  - **Stage Mode:** All selected characters share one animated pixel backdrop with subtle pixel contact shadows, afterimages, speech bubbles, and world VFX; rain, petals, and foreground framing draw in front of the characters.
  - **Grid Mode:** Automatically tiles 100% of the terminal into an edge-to-edge split mosaic so every selected character owns an animated full-bleed panel.
- **12 Original Pixel Characters:**
  - `kitsune` — **Sakura Kitsune**: Shrine maiden with twitching fox ears, swaying tail & glowing foxfire
  - `neko` — **Neko Hacker**: Cyberpunk twin-tail DJ with holographic decks, neon EQ bars & beats
  - `ronin` — **Storm Ronin**: Lightning iaijutsu swordsman with a billowing crimson scarf & cyan katana arc
  - `witch` — **Starlight Witch**: Pointed-hat magical girl with lavender locks, floating grimoire, star staff & runes
  - `mecha` — **Chibi Mecha**: Classic super-robot with golden V-fin, jet boosters & plasma beam saber
  - `slime` — **King Slime**: Classic RPG crystal-blue slime crowned with jeweled gold & sparkling bounce
  - `oni` — **Taiko Oni**: Horned festival taiko drummer in a happi coat with spinning drumsticks & shockwave rings
  - `idol` — **Starlight Idol**: Twin-tailed pop idol with star mic, spotlight & heart rain
  - `yurei` — **Lantern Yurei**: Shy floating ghost girl with a pale hitodama lantern & wisp swirl
  - `tengu` — **Crow Tengu**: Mountain tengu with crow wings, leaf fan & feather storm
  - `ninja` — **Shadow Ninja**: Scarf shinobi with twin kunai & smoke-bomb blitz
  - `dragon` — **Pocket Dragon**: Quadruped jade dragon whelp who chases its tail & breathes bubble-fire
- **8 Layered, Lit Backdrops:** static layers (sky, far/mid parallax, ground) are painted once per size and cached; only stars, glows and weather animate each frame. Each scene exports a key-light colour, direction and ambient tint for character lighting.
  - `sakura` — *Sakura Twilight*: dusk sky, hazy peaks, blossom trees, stone lanterns & drifting petals
  - `cyber` — *Cyber Rain*: neon-signed towers, rain, puddle ripples & wet street reflections
  - `rooftop` — *Starry Rooftop*: moonlit school rooftop, chain-link fence, city lights & shooting stars
  - `beach` — *Sunset Beach*: striped setting sun, shimmering sea, washing foam & a palm tree
  - `shrine` — *Shrine Dawn*: sunrise through a vermilion torii, misty peaks, cedars & falling leaves
  - `festival` — *Night Festival*: lantern strings, striped food stalls, pagoda silhouette & fireworks
  - `bamboo` — *Firefly Bamboo*: moonlit bamboo grove, mossy path, drifting mist & fireflies
  - `alley` — *Rainy Alley*: back-alley ramen stand, red lantern, steam, rain & puddle ripples
- **Bring Your Own Anime Clips (`anime-import`):** Import `.gif`, `.webp`, `.mp4`, `.mov`, or `.webm` files (with optional `--chroma-key`) into your character library.

## Quick Install

```bash
./scripts/install.sh
```

This syncs the Python environment with `uv` and symlinks `anime-stage` and `anime-import` into `~/.local/bin`.

## Usage

Open the interactive multi-select picker:

```bash
anime-stage
```

Or launch directly from the command line:

```bash
# Pick specific characters in Stage mode with optional CRT scanlines
anime-stage --chars kitsune,ronin,neko --mode stage --scene sakura --scanlines

# Tile all 12 characters edge-to-edge in Grid mode
anime-stage --all --mode grid

# Launch 3 random characters
anime-stage --random 3

# Roaming, chatting, sparring characters instead of calm buddies
anime-stage --all --feel lively

# List all available built-in & custom characters
anime-stage --list
```

### Importing Custom Anime GIFs or Videos

```bash
# Import an animated GIF with green-screen removal for Stage mode
anime-import ~/Downloads/frieren.gif --name "Frieren" --chroma-key 0,255,0

# Import a short anime MP4 clip (requires ffmpeg)
anime-import ~/Videos/clip.mp4 --name "Gojo" --fps 15 --max-frames 60

# Manage custom imports
anime-import --list
anime-import --remove frieren
```

Custom characters are stored in `~/.config/anime-stage/custom/` (overridable via `ANIME_STAGE_CONFIG_DIR`).

## Buddies

![Sakura being petted, with the card and a speech bubble](docs/buddy.png)

| Key | What it does |
| --- | --- |
| `Space` / `h` | Pet the buddy in focus |
| `t` | Talk to it |
| `Tab`, `←` / `→` | Put another buddy in focus |
| `i` | Show its card: rarity, personality, stats and your friendship |
| `m` | Mute speech |
| `f` | Switch to the lively feel and back |

- **They are yours.** Rarity (common to legendary), stats and a 1% chance of being shiny are rolled from your username, so they never change.
- **They hatch** the first time you meet them (`--no-hatch` to skip the egg).
- **They remember you.** Friendship grows a little on every day you spend together, with pets, commits and pushes, and (through Pulse) passing tests, from *new friend* to *inseparable*. It takes days, not a held key. From *best friend* on they say more personal things. All of this is stored in `~/.config/anime-stage/buddies.json`.
- **They follow your work** through Pulse, as described below, and comment in their own words. Lines that you set in `companion.toml` come first.
- **Without Pulse**, they follow your local Claude Code sessions instead: edits, test runs, errors, commits. Call one by name in a prompt ("Mochi, look at this") and it answers; that works with Pulse, too. anime-stage only reads the transcripts on your computer. It never shows their text, stores it or sends it anywhere. `--no-watch` turns this off, and so does turning off the work companion.

## Work companion

The characters react to what happens on your Mac, as reported by [Pulse](https://github.com/cubewin07/pulse), a local event bus. Install Pulse and its hooks for zsh, git and Claude Code; anime-stage needs no setup and connects by itself. Without Pulse, the stage runs as usual.

| What happens | Reaction |
| --- | --- |
| Tests, a build or CI pass | Everyone jumps with sparkles and gets excited |
| Tests, a build or CI fail | Everyone slumps and stays grumpy for a while |
| A command of 2 s or more ends | One character waves, or slumps if it failed |
| `git commit`, `git push` | The two closest characters high-five |
| A coding agent finishes | One character waves and names the repository (in the lively feel, half-block mode shows an icon instead of text) |
| **A coding agent waits for you** | One character comes to the front and waves until you answer |
| You are away from the Mac | Everyone sleeps |
| 90 minutes without a 5-minute break | Everyone stretches: "Break time?" |
| `pulse focus start 50m` | No reactions or bubbles until the session ends |
| Late at night | Everyone gets sleepy |

Turn it off with `--no-companion`, or with `w` while it runs. `?` shows whether Pulse is connected. All settings in `~/.config/anime-stage/companion.toml` are optional:

```toml
enabled = true
commands = false            # also: tests, builds, ci, git, agents, sleep_when_away
break_minutes = 90          # 0 for no reminder
late_night = "23:00-06:00"  # "" for never

[lines]                     # speech bubbles; an empty list for none
pass = ["Ship it!"]
agent_waiting = ["{repo} needs you!"]
# also: fail, fail_again, command, command_failed, commit, push, agent_done, break
```

anime-stage only listens. Pulse reports the name of a tool or repository, never command lines or prompts. `src/anime_stage/pulse_client.py` is an unchanged copy of the Pulse client for Python.

## Repository characters

One character per git repository. Its mood shows how that repository is doing, and its nameplate gives the details.

```bash
anime-stage --repos-dir ~/personal   # every git repository in there, up to three folders deep
anime-stage --repos                  # the ones listed in repos.toml
```

| Nameplate | When | Character |
| --- | --- | --- |
| thriving | A commit in the last 2 days | Excited, sparkles |
| at work | Uncommitted changes from the last day | Focused, keeps to itself |
| to push | Commits that no remote has for over a day | Waves; cheers when you push |
| steady | None of the others | Happy |
| quiet | No commit for over 14 days | Sleepy, a little dust |
| paused | `paused = true` | Sleeps, content |

`↑3` is commits to push, `↓2` commits to pull as of your last fetch, and `4h` the age of the last commit on any local branch. A change shows within two minutes. If a folder has more than 12 repositories, those in `repos.toml` and those with the newest commits are shown.

It only reads local git: no network, no fetch, and nothing in your repositories changes. It starts in Grid mode; `l` switches to one shared stage. `p`, `f` and `r` do nothing here.

`~/.config/anime-stage/repos.toml` is optional with `--repos-dir`:

```toml
[defaults]
dusty_after_days = 14    # also: thriving_days, unpushed_after_days, poll_seconds, hold_minutes, max_repos

[[repo]]
path = "~/personal/wallpaper"
character = "kitsune"    # see anime-stage --list; without it, one that follows from the name
name = "wallpaper"       # the nameplate; without it, the folder's name

[[repo]]
path = "~/personal/old-portfolio"
paused = true
```

`github`, `related` and `waiting_pr_days` are accepted but not used yet.

## Controls

### Picker Screen
| Key | Action |
| --- | --- |
| `↑` / `↓` or `j` / `k` | Move cursor |
| `Space` | Toggle character selection |
| `a` / `c` | Select all / Clear selection |
| `m` | Toggle Stage / Grid layout mode |
| `f` | Toggle buddy / lively feel |
| `b` | Cycle backdrop scene |
| `Enter` | Launch full-screen stage |
| `q` / `Esc` | Quit |

### Full-Screen Playback
| Key | Action |
| --- | --- |
| `p` | Re-open character picker |
| `f` | Toggle buddy / lively feel |
| `l` | Toggle Stage vs. Grid layout |
| `b` | Cycle animated backdrop |
| `g` | Toggle Retro Kitty Pixel vs. Half-Block renderer |
| `c` | Toggle retro CRT scanlines (Kitty mode) |
| `r` | Randomize active characters |
| `w` | Toggle the work companion |
| `+` / `-` | Adjust animation speed |
| `?` | Toggle corner keybind overlay |
| `q` / `Esc` / `Ctrl-C` | Exit and restore terminal |

The keys for buddies are [above](#buddies). In the lively feel:

| Key | Action |
| --- | --- |
| `Space` | Trigger ultimate special burst |
| `d` | Group dance party |
| `n` | Trigger next dynamic action for everyone |
| `t` | Toggle character speech-bubble chatter |

## Development

```bash
uv sync --dev
uv run pytest -v
uv run anime-stage --smoke-test
```

### How characters are drawn

Characters are code, not bitmaps. The pipeline lives in `src/anime_stage/engine/`:

| Module | Role |
|---|---|
| `raster.py` | Smooth shapes (splines, ellipses, tapered capsules, ribbons) point-sampled onto an indexed canvas of material, tone and part-group buffers, with form shading, cast shadows and two-colour fades |
| `cel.py` | Resolves the indexed canvas to RGBA: key-light rim, separation lines between overlapping parts, colour fades, ambient tint, coloured outline and glow |
| `pose.py` / `motion.py` | Continuous joint-angle poses, eased keyframes and the shared motion library (idle, walk, dash, jump, dance, wave, sleep, …) |
| `figure.py` | The chibi `Humanoid`: skeleton solve with ground contact, body, face and expressions, plus a hair (fringe, locks, tresses), clothing and accessory toolkit |
| `character.py` | Binds a figure, its materials and its motions, and caches finished frames; in the live app it also caps how much new drawing one tick may do, so a big cast never stalls the animation |

Each file in `src/anime_stage/roster/` subclasses `Humanoid` (or draws its own body, like the slime and the dragon), overrides the hooks it needs (`hair_back`, `hair_front`, `outfit`, `lower_garment`, `collar`, `headwear`, `held`, …), adds its signature motions and registers a `CharacterDef`.

Render a contact sheet of every action while you work on a character:

```bash
uv run python scripts/render-sheet sheet.png kitsune witch --size 96 --cols 5
uv run python scripts/render-sheet faces.png kitsune --size 112 --expressions
```
