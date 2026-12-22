# anime-stage

Full-screen 16-bit retro pixel-art animated anime characters designed for spare terminal panels (such as **Herdr** panes).

![Four characters on the Sakura Twilight stage](docs/stage.png)

![The full cast of twelve](docs/cast.png)

Launch it in an unused terminal pane, pick one or multiple retro pixel-art anime characters from an interactive multi-select picker with a live preview, and let them take over 100% of the terminal window edge-to-edge.

## Features

- **Procedural Cel-Shaded Characters:** Every character is drawn from smooth signed-distance shapes posed on a continuous skeleton, then resolved into crisp pixel art at exactly the size the terminal needs — no sprite sheets and no rescaling, so every character shares one pixel grid at any pane size. Hue-shifted material ramps, form shading and cast shadows that follow the scene's key light, coloured selective outlines, rim light, emissive glows, a ¾ view with anime eyes and expressions, and eased keyframe motion played on twos with breathing, blinking, weight shifts and trailing hair, tails, sleeves and scarves.
- **Retro Kitty Pixel Grid + TrueColor Half-Block Fallback:** Automatically uses **Kitty Graphics Protocol** in **Herdr**, **Ghostty**, **Kitty**, and **WezTerm** (`--renderer auto`), rendering on a `320px` virtual pixel canvas with dynamic integer upscaling from the terminal's pixel size and zlib raw RGB transport (plus optional CRT scanlines via `c` / `--scanlines`), or falls back to 24-bit Unicode half-blocks (`▀`), where characters are redrawn natively for the coarser grid with simplified faces instead of being shrunk (`g` to toggle live).
- **Interactive Multi-Select Picker:** Browse all 12 built-in and custom characters with scrolling, view personality traits and quirks, toggle as many as you want with `Space`, and watch a **live animated preview** cycling through quirks, signatures, and emotes before launching.
- **Personality AI, Relationships & Chatter:** Each character has traits (`energy`, `sociability`, `playfulness`, `focus`, `shyness`), drifting needs, moods, pair-specific interactions (spars, tea time, concerts, chases, and more), and speech-bubble chatter (`t` to toggle), alongside jump/dash physics, afterimages, and world-space VFX across 10 actions.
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
  - `idol` — **Starlight Idol**: Twin-bun pop idol with star mic, spotlight & heart rain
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

## Work companion

The characters react to what happens on your Mac, as reported by [Pulse](https://github.com/cubewin07/pulse), a local event bus. Install Pulse and its hooks for zsh, git and Claude Code; anime-stage needs no setup and connects by itself. Without Pulse, the stage runs as usual.

| What happens | Reaction |
| --- | --- |
| Tests, a build or CI pass | Everyone jumps with sparkles and gets excited |
| Tests, a build or CI fail | Everyone slumps and stays grumpy for a while |
| A command of 2 s or more ends | One character waves, or slumps if it failed |
| `git commit`, `git push` | The two closest characters high-five |
| A coding agent finishes | One character waves and names the repository (text needs the Kitty renderer; half-block mode shows an icon) |
| **A coding agent waits for you** | One character walks to the front and waves until you answer |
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

## Controls

### Picker Screen
| Key | Action |
| --- | --- |
| `↑` / `↓` or `j` / `k` | Move cursor |
| `Space` | Toggle character selection |
| `a` / `c` | Select all / Clear selection |
| `m` | Toggle Stage / Grid layout mode |
| `b` | Cycle backdrop scene |
| `Enter` | Launch full-screen stage |
| `q` / `Esc` | Quit |

### Full-Screen Playback
| Key | Action |
| --- | --- |
| `p` | Re-open character picker |
| `l` | Toggle Stage vs. Grid layout |
| `b` | Cycle animated backdrop |
| `Space` | Trigger ultimate special burst |
| `d` | Group dance party |
| `n` | Trigger next dynamic action for everyone |
| `g` | Toggle Retro Kitty Pixel vs. Half-Block renderer |
| `c` | Toggle retro CRT scanlines (Kitty mode) |
| `r` | Randomize active characters |
| `t` | Toggle character speech-bubble chatter |
| `w` | Toggle the work companion |
| `+` / `-` | Adjust animation speed |
| `?` | Toggle corner keybind overlay |
| `q` / `Esc` / `Ctrl-C` | Exit and restore terminal |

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
| `raster.py` | Signed-distance shapes (ellipses, tapered capsules, polygons, ribbons) point-sampled onto an indexed canvas of material, tone and part-group buffers, with form shading and cast shadows |
| `cel.py` | Resolves the indexed canvas to RGBA: key-light rim, separation lines between overlapping parts, ambient tint, coloured outline and glow |
| `pose.py` / `motion.py` | Continuous joint-angle poses, eased keyframes and the shared motion library (idle, walk, dash, jump, dance, wave, sleep, …) |
| `figure.py` | The chibi `Humanoid`: skeleton solve with ground contact, body, face and expressions, plus a hair and accessory toolkit |
| `character.py` | Binds a figure, its materials and its motions, and caches finished frames |

Each file in `src/anime_stage/roster/` subclasses `Humanoid` (or draws its own body, like the slime and the dragon), overrides the hooks it needs (`hair_front`, `outfit`, `headwear`, `held`, …), adds its signature motions and registers a `CharacterDef`.

Render a contact sheet of every action while you work on a character:

```bash
uv run python scripts/render-sheet sheet.png kitsune witch --size 96 --cols 5
uv run python scripts/render-sheet faces.png kitsune --size 112 --expressions
```
