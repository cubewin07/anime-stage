# anime-stage

Full-screen 16-bit retro pixel-art animated anime characters designed for spare terminal panels (such as **Herdr** panes).

Launch it in an unused terminal pane, pick one or multiple retro pixel-art anime characters from an interactive multi-select picker with a live preview, and let them take over 100% of the terminal window edge-to-edge.

## Features

- **16-Bit Retro Pixel-Art Engine:** Hand-crafted `32×32` SNES/GBA-style animated anime sprites, Bayer-dithered pixel backdrops, crisp pixel VFX, and exact integer nearest-neighbor scaling (zero mixels, zero blurry smoothing).
- **Retro Kitty Pixel Grid + TrueColor Half-Block Fallback:** Automatically uses **Kitty Graphics Protocol** in **Herdr**, **Ghostty**, **Kitty**, and **WezTerm** (`--renderer auto`), rendering on a unified `192px` virtual pixel grid upscaled `3× NEAREST` (with optional CRT scanlines via `c` / `--scanlines`), or fall back to crisp 24-bit Unicode half-blocks (`▀`) everywhere else (`g` to toggle live).
- **Interactive Multi-Select Picker:** Browse all built-in and custom characters, toggle as many as you want with `Space`, and watch a **live animated preview** cycling through poses before launching.
- **Expressive Multi-Frame Poses & World-Space VFX:** True frame-by-frame pixel sprite animation across 9 actions—**walk cycles**, **jumps** with squash-and-stretch physics, **dashes** with tinted afterimages, **rhythm dances**, **waves**, **naps** with floating `Zzz`, **signature moves** (foxfire, neon DJ decks, lightning katana slashes, star runes, plasma beam sabers, royal slime crown sparkles), and **paired social interactions**.
- **Two Full-Screen Layout Modes:**
  - **Stage Mode:** All selected characters share one Bayer-dithered animated pixel backdrop with subtle pixel contact shadows, afterimages, and world VFX.
  - **Grid Mode:** Automatically tiles 100% of the terminal into an edge-to-edge split mosaic so every selected character owns an animated full-bleed panel.
- **6 Hand-Crafted 32×32 Pixel Characters:**
  - `kitsune` — **Sakura Kitsune**: Shrine maiden with twitching fox ears, swaying tail & glowing foxfire
  - `neko` — **Neko Hacker**: Cyberpunk twin-tail DJ with holographic decks, neon EQ bars & beats
  - `ronin` — **Storm Ronin**: Lightning iaijutsu swordsman with a billowing crimson scarf & cyan katana arc
  - `witch` — **Starlight Witch**: Pointed-hat magical girl with lavender locks, star staff & golden runes
  - `mecha` — **Chibi Mecha**: Classic super-robot with golden V-fin, jet boosters & emerald beam saber
  - `slime` — **King Slime**: Classic RPG crystal-blue slime crowned with jeweled gold & sparkling bounce
- **5 Bayer-Dithered Backdrops:** `sakura` (*Sakura Twilight*), `cyber` (*Cyber Rain*), `rooftop` (*Starry Rooftop*), `beach` (*Sunset Beach*), `shrine` (*Shrine Dawn*).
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

# Tile all 6 characters edge-to-edge in Grid mode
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
| `+` / `-` | Adjust animation speed |
| `?` | Toggle corner keybind overlay |
| `q` / `Esc` / `Ctrl-C` | Exit and restore terminal |

## Development

```bash
uv sync --dev
uv run pytest -v
uv run anime-stage --smoke-test
```
