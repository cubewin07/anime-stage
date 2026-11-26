# anime-stage

Full-screen 24-bit TrueColor animated anime characters designed for spare terminal panels (such as **Herdr** panes).

Launch it in an unused terminal pane, pick one or multiple animated anime characters from an interactive multi-select picker with a live preview, and let them take over 100% of the terminal window edge-to-edge.

## Features

- **HD Kitty Graphics + TrueColor Half-Block Fallback:** Automatically uses **HD Kitty Graphics Protocol** in **Herdr**, **Ghostty**, **Kitty**, and **WezTerm** (`--renderer auto`) for crisp, studio-quality cel-shaded anime characters at ~520px resolution, with a zero-dependency 24-bit Unicode half-block (`▀`) fallback everywhere else (toggle live anytime with `g`).
- **Interactive Multi-Select Picker:** Browse all built-in and custom characters, toggle as many as you want with `Space`, and watch a **live animated preview** cycling through poses before launching.
- **Expressive Actions & World-Space VFX:** Characters don't just walk—they **jump** with squash-and-stretch physics, **dash** with tinted afterimages, **dance** to floating notes, **wave**, **nap** with floating `Zzz`, launch **signature moves** (iaijutsu lightning slashes, levitating star spells, holographic DJ decks, thruster beams, shrine fan dances), and trigger **paired social interactions** (greet, cheer jump, duet dance, playful tag).
- **Two Full-Screen Layout Modes:**
  - **Stage Mode:** All selected characters share one animated anime backdrop, auto-scaled to fill the pane with dynamic ground shadows, afterimages, and foreground/background particle VFX.
  - **Grid Mode:** Automatically tiles 100% of the terminal into an edge-to-edge split mosaic so every selected character owns an animated full-bleed panel.
- **6 Built-In Animated Anime Characters:**
  - `kitsune` — **Sakura Kitsune**: Shrine fox maiden with twitching ears, wagging tail, foxfire & fan dance
  - `neko` — **Neko Hacker**: Cyberpunk catgirl DJing with holographic decks, neon EQ bars & beats
  - `ronin` — **Storm Ronin**: Lightning iaijutsu swordsman with a streaming crimson scarf & slash arcs
  - `witch` — **Starlight Witch**: Levitating magical girl casting glowing magic circles & starfall
  - `mecha` — **Chibi Mecha**: Jet-boosting guardian with scanning visor beam & energy barrier
  - `slime` — **Slime & Kodama**: Squishy bouncing isekai slime paired with a playful forest spirit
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
| `Space` | Trigger ultimate special burst |
| `d` | Group dance party |
| `n` | Trigger next dynamic action for everyone |
| `g` | Toggle HD Kitty Graphics vs. Half-Block renderer |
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
