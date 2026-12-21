# Slitherin

A 2D Snake game built with Python, [pygame-ce](https://pyga.me/), and NumPy. All graphics and sound effects are generated procedurally in code (no external image or audio assets).

![Slitherin title screen](Media/Title.webp)

## Features

- Smooth 60 FPS interpolated movement on a fixed grid (fair collisions, fluid visuals).
- Input buffering (up to 3 queued turns) and a short grace window (~85 ms) before lethal collisions.
- Combo multiplier (`x1`–`x5`) with rising chimes and visual feedback (particles, shockwaves, floating scores, brief hit-stop).
- 5 game modes, 3 speed presets (`Chill`, `Normal`, `Fast`), and 3 themes (`Botanical`, `Cyber`, `Obsidian`).
- Animated title screen with a live AI snake running at your selected mode and speed.
- Procedural sound effects synthesized via NumPy (`pygame.mixer`).
- Per-mode high scores saved to `highscores.json`.

## Game Modes

| Key | Mode | Rules |
| --- | --- | --- |
| `1` | **Classic** | Walled arena with gradual speed ramp. |
| `2` | **Wrap** | Borderless edges that wrap across opposite sides. |
| `3` | **Portals** | Two pairs of portals teleport you across the board. |
| `4` | **Gauntlet** | Obstacles spawn as you eat (checked for reachability). |
| `5` | **Zen** | Borderless, no game over. |

## Pickups

Timed pickups spawn alongside regular food:
V
- **Golden Star** — `40 × combo` points, grows by 2.
- **Chrono** — slows movement by 38% for 6.5 s.
- **Shield** — absorbs one fatal hit.
- **Ghost** — pass through your own body for 5.5 s.

## Controls

| Key | Action |
| --- | --- |
| `WASD` / `Arrow Keys` | Move |
| `Space` / `P` | Start / Pause / Resume |
| `R` | Restart |
| `T` | Cycle theme |
| `G` | Toggle grid |
| `M` | Mute / unmute audio |
| `1`–`5` | Select mode on the menu |
| `Esc` | Pause / back to menu / quit |

Menu and HUD controls also work with the mouse.

## Run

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

High scores are stored in `highscores.json` in the repo root (or `~/.local/share/slitherin/highscores.json` — `%USERPROFILE%\.local\share\slitherin\highscores.json` on Windows — when installed outside the repo).

## Tests

```bash
uv run python -m unittest discover -s tests -v
```

## Layout

```text
pyproject.toml        # uv config and `slitherin` entry point
main.py               # Direct entry point
run.sh                # Launcher script
src/slitherin/
  __init__.py         # Exports main()
  app.py              # Main loop, state machine, input, FX routing
  audio.py            # Procedural NumPy SFX
  config.py           # Modes, speeds, timings, paths
  effects.py          # Particles, shockwaves, floating text, screen shake
  engine.py           # Grid simulation, input queue, AI demo, high scores
  renderer.py         # Snake, arena, portals, HUD, menus
  sprites.py          # Cached textures, logo, food/wall sprites, rounded corners
  themes.py           # Botanical, Cyber, and Obsidian palettes
tests/
  test_engine.py
```

## License

This project is licensed under the MIT License. See the [LICENSE](LICENSE) file for details.