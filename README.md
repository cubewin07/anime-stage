# anime-stage

Full-screen 24-bit TrueColor animated anime characters designed for spare terminal panels (such as **Herdr** panes).

Launch it in an unused terminal pane, pick one or multiple animated anime characters from an interactive multi-select picker with a live preview, and let them take over 100% of the terminal window edge-to-edge.

## Features

- **Full-Bleed 24-bit Rendering:** Uses TrueColor Unicode half-blocks (`▀`) with synchronized output (`\x1b[?2026h`/`l`), alternate screen buffer, and `SIGWINCH` live resize so every pixel of the terminal is painted with zero margins or flicker.
- **Interactive Multi-Select Picker:** Browse all built-in and custom characters, toggle as many as you want with `Space`, and watch a **live animated preview** before launching.
- **Two Full-Screen Layout Modes:**
  - **Stage Mode:** All selected characters roam together across one shared animated anime backdrop, auto-scaled to fill the pane and exchanging cute pixel emotes (`♥`, `♪`, `✦`) when they cross paths.
  - **Grid Mode:** Automatically tiles 100% of the terminal into an edge-to-edge split mosaic so every selected character gets its own full-bleed panel.
- **6 Built-In Animated Anime Characters:**
  - `kitsune` — **Sakura Kitsune**: Shrine fox maiden with twitching ears, wagging tail, and orbiting spirit orbs
  - `neko` — **Neko Hacker**: Cyberpunk catgirl with glowing headphones, bobbing beat, and holographic glyphs
  - `ronin` — **Storm Ronin**: Lightning katana swordsman with a flowing multi-segment crimson scarf
  - `witch` — **Starlight Witch**: Floating magical girl casting twinkling pastel stars
  - `mecha` — **Chibi Mecha**: Armored guardian with scanning emerald visor and flickering thrusters
  - `slime` — **Slime & Kodama**: Bouncy isekai slime paired with a floating forest spirit
- **5 Animated Backdrops:** `sakura` (*Sakura Twilight*), `cyber` (*Cyber Rain*), `rooftop` (*Starry Rooftop*), `beach` (*Sunset Beach*), `shrine` (*Shrine Dawn*).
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
# Pick specific characters in Stage mode
anime-stage --chars kitsune,ronin,neko --mode stage --scene sakura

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
| `Space` | Trigger special animation burst |
| `r` | Randomize active characters |
| `+` / `-` | Adjust animation speed |
| `?` | Toggle corner keybind overlay |
| `q` / `Esc` / `Ctrl-C` | Exit and restore terminal |

## Development

```bash
uv sync --dev
uv run pytest
uv run anime-stage --smoke-test
```
