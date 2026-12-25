# Slitherin

A 2D Snake game built with Python, [pygame-ce](https://pyga.me/), and NumPy. All graphics and sound effects are generated procedurally in code (no external image or audio assets).

Full showcase video (with procedural audio): 

https://github.com/user-attachments/assets/e6ab70ff-a975-4b8a-8918-68adadaa29f5


![Slitherin gameplay demo](Media/DemoPlay.gif)

## Features

- Smooth 60 FPS interpolated movement on a fixed grid (fair collisions, fluid visuals).
- Input buffering (up to 3 queued turns) and a short grace window (~85 ms) before lethal collisions.
- Combo multiplier (`x1`–`x5`) with rising chimes and visual feedback (particles, shockwaves, floating scores, brief hit-stop).
- 8 game modes (scrollable menu), 3 speed presets (`Chill`, `Normal`, `Fast`), and 6 themes (`Botanical`, `Cyber`, `Obsidian`, `Sakura`, `Arctic`, `Sunset`).
- Animated title screen with a live AI snake running at your selected mode and speed.(Playable Main Menu? we will see...)
- Multi-tier edibles, rare penalty-free **Shrink Tonic**, and shadow **Cursed** risk-reward items with randomized spawn pacing.
- Procedural sound effects and theme-matched seamless background music loops synthesized via NumPy (`pygame.mixer`).
- Per-mode high scores saved to `highscores.json`.

## Game Modes

| Key | Mode | Rules |
| --- | --- | --- |
| `1` | **Blitz** | High-speed wrapping feast with extra food, faster Golden Stars, and longer combo window. |
| `2` | **Chaos** | Wrap edges, non-lethal tail bites, 1 portal pair, periodic walls, and up to 2 specials + 2 cursed items at once. |
| `3` | **Classic** | Walled arena with gradual speed ramp. |
| `4` | **Gauntlet** | Obstacles spawn as you eat (checked for reachability). |
| `5` | **Portals** | Two pairs of portals teleport you across the board. |
| `6` | **Tail Bite** | Walled arena where biting your own body severs the tail and deducts score proportionally. |
| `7` | **Wrap** | Borderless edges that wrap across opposite sides. |
| `8` | **Zen** | Borderless, no game over, no Cursed items. |

## Edibles & Pickups

Regular edibles come in 3 value tiers (`+10`, `+20`, `+35` × combo) with theme-matched shapes and randomized spawn pacing:

- **Fruit** (`Botanical`, `Sakura`): Apple → Twin Cherries → Watermelon Slice
- **Energy** (`Cyber`, `Sunset`): Pulse Orb → Hex Cell → Nova Diamond
- **Jewels** (`Obsidian`, `Arctic`): Ruby Pentagon → Emerald Shard → Amethyst / Sapphire Octagon

Timed items spawn alongside them:

- **Golden Star:** `40 × combo` points, grows by 2.
- **Chrono:** slows movement by 38% for 6.5 s.
- **Shield:** absorbs one fatal hit or purifies a Cursed edible.
- **Ghost:** pass through your own body for 5.5 s.
- **Shrink Tonic:** rare potion that trims length by 3 with no point loss (`+15 × combo`).
- **Cursed Items:** alluring shadow-smoke twins of regular edibles (deduct points, break combo, shrink length) and power-ups — **Bloat Tonic** (`-25` pts, `+3` length), **Haste** (`-20` pts, `1.38×` speed for `5.5 s`), and **Invert** (`-25` pts, flipped controls for `4.5 s`).

See [GAMEINFO.md](GAMEINFO.md) for exact spawn weights, timers, scoring formulas, shield rules, and soundtrack details.

## Themes

![All 6 Slitherin themes](Media/All-Theme.png)

## Controls

| Key | Action |
| --- | --- |
| `WASD` / `Arrow Keys` | Move |
| `Space` / `P` | Start / Pause / Resume |
| `R` | Restart |
| `T` | Cycle theme |
| `G` | Toggle grid |
| `M` | Mute / unmute audio |
| `Scroll` / `↑` `↓` / `1`–`8` | Browse and select mode on the menu |
| `Esc` | Pause / back to menu / quit |

Menu and HUD controls also work with the mouse.

## Run

### Prebuilt downloads

Prebuilt binaries are available on [Releases](https://github.com/nazdridoy/slitherin/releases):

- **Windows (x64):** `Slitherin-<version>-windows-x64.exe` (click **More info > Run anyway** if SmartScreen prompts for an unsigned binary).
- **Linux (x86_64):** `Slitherin-<version>-linux-x86_64.AppImage` (run `chmod +x` before launching).
- **macOS (Apple Silicon):** `Slitherin-<version>-macos-arm64.dmg` (if Gatekeeper warns about an unidentified developer, right-click the app and choose **Open**, or run `xattr -cr /Applications/Slitherin.app`).

### Run from source

Requires [uv](https://docs.astral.sh/uv/) (`uv` installs Python 3.13+ automatically if needed). Uses `pygame-ce` (not legacy `pygame`) for modern Python wheel support.

### 1. Install `uv`

**Linux / macOS**

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Or on macOS with Homebrew: `brew install uv`.

**Windows (PowerShell)**

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

Or with winget: `winget install --id=astral-sh.uv -e`.

### 2. Clone and run

Works the same on Linux, macOS, and Windows:

```bash
git clone https://github.com/nazdridoy/slitherin.git
cd slitherin
uv run slitherin
```

Alternatives:

- **All platforms:** `uv run python main.py`
- **Linux / macOS:** `./run.sh` (if needed, run `chmod +x run.sh` first)

High scores are stored in `highscores.json` in the repo root when run from source. In prebuilt binaries (or when installed outside the repo), they are saved in:

- **Linux:** `~/.local/share/slitherin/highscores.json` (or `$XDG_DATA_HOME/slitherin/highscores.json`)
- **macOS:** `~/Library/Application Support/slitherin/highscores.json`
- **Windows:** `%APPDATA%\slitherin\highscores.json`

## Tests

```bash
uv run python -m unittest discover -s tests -v
```

## Layout

```text
pyproject.toml        # uv config and `slitherin` entry point
GAMEINFO.md           # Detailed game mechanics reference
main.py               # Direct entry point
run.sh                # Launcher script
src/slitherin/
  __init__.py         # Exports main() and __version__
  app.py              # Main loop, state machine, input, FX routing
  audio.py            # Procedural NumPy SFX and music crossfader
  config.py           # Version, modes, speeds, timings, paths
  effects.py          # Particles, shockwaves, floating text, screen shake
  engine.py           # Grid simulation, input queue, AI demo, high scores
  music.py            # Procedural theme-matched background music loops
  renderer.py         # Snake, arena, portals, HUD, menus
  sprites.py          # Cached textures, logo, food/wall sprites, rounded corners
  themes.py           # Botanical, Cyber, Obsidian, Sakura, Arctic, Sunset palettes
tests/
  test_engine.py
  test_music.py
```

## License

This project is licensed under the MIT License. See the [LICENSE](LICENSE) file for details.