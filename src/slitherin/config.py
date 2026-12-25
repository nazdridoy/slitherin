"""Core constants, modes, presets, and configuration."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import os
from pathlib import Path
import sys

APP_VERSION = "0.3.1"
WINDOW_TITLE = "Slitherin - Modern 2D Snake"
DEFAULT_WIDTH = 1200
DEFAULT_HEIGHT = 820
MIN_WIDTH = 860
MIN_HEIGHT = 620
FPS = 60

# Grid dimensions (comfortable 4:3 arcade ratio)
GRID_COLS = 22
GRID_ROWS = 16

# Top HUD height reserved inside window
HUD_HEIGHT = 76
ARENA_MARGIN_X = 44
ARENA_MARGIN_BOTTOM = 36

# Gameplay timings (tiles per second)
BASE_TICKS_PER_SEC = {
    "chill": 5.5,
    "normal": 7.5,
    "fast": 11.0,
}
MAX_SPEED_BONUS = {
    "chill": 2.8,
    "normal": 5.8,
    "fast": 7.5,
}
SPEED_RAMP_PER_APPLE = 0.11

# Input & fairness tuning
MAX_INPUT_QUEUE = 3
COYOTE_GRACE_SEC = 0.085  # Grace window right before lethal collision
COMBO_WINDOW_SEC = 4.2
MAX_COMBO = 5

# Power-up & pacing durations (seconds)
CHRONO_DURATION_SEC = 6.5
CHRONO_SPEED_MULT = 0.62
HASTE_DURATION_SEC = 5.5
HASTE_SPEED_MULT = 1.38
GHOST_DURATION_SEC = 5.5
INVERT_DURATION_SEC = 4.5
GOLDEN_LIFETIME_SEC = 9.0
SPECIAL_LIFETIME_SEC = 10.5
TIER3_LIFETIME_SEC = 13.0
CURSED_LIFETIME_SEC = 10.5
SHRINK_LIFETIME_SEC = 11.0
MIN_SNAKE_LENGTH = 3

# Persistence
def _user_data_dir() -> Path:
    if sys.platform == "win32":
        base = os.environ.get("APPDATA")
        return (Path(base) / "slitherin") if base else (Path.home() / ".local" / "share" / "slitherin")
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "slitherin"
    xdg = os.environ.get("XDG_DATA_HOME")
    return (Path(xdg) / "slitherin") if xdg else (Path.home() / ".local" / "share" / "slitherin")


def _default_highscore_file() -> Path:
    if getattr(sys, "frozen", False):
        return _user_data_dir() / "highscores.json"
    local = Path.cwd() / "highscores.json"
    if local.exists():
        return local
    repo_root = Path(__file__).resolve().parent.parent.parent
    if (repo_root / "highscores.json").exists() or (repo_root / "pyproject.toml").exists():
        return repo_root / "highscores.json"
    return _user_data_dir() / "highscores.json"


ROOT_DIR = Path(__file__).resolve().parent.parent.parent
HIGHSCORE_FILE = _default_highscore_file()


class GameMode(str, Enum):
    CLASSIC = "classic"
    WRAP = "wrap"
    PORTALS = "portals"
    WALLS = "walls"
    ZEN = "zen"
    TAILBITE = "tailbite"
    BLITZ = "blitz"
    CHAOS = "chaos"


@dataclass(frozen=True)
class ModeInfo:
    id: GameMode
    label: str
    short: str
    description: str
    hotkey: str


MODES: tuple[ModeInfo, ...] = (
    ModeInfo(
        GameMode.BLITZ,
        "Blitz",
        "BLITZ",
        "Fast wrap feast. Chain massive combos.",
        "1",
    ),
    ModeInfo(
        GameMode.CHAOS,
        "Chaos",
        "CHAOS",
        "Wrap, tail bite, portals & item frenzy!",
        "2",
    ),
    ModeInfo(
        GameMode.CLASSIC,
        "Classic",
        "CLASSIC",
        "Walled arena. Don't crash.",
        "3",
    ),
    ModeInfo(
        GameMode.WALLS,
        "Gauntlet",
        "GAUNTLET",
        "Walls spawn as you eat.",
        "4",
    ),
    ModeInfo(
        GameMode.PORTALS,
        "Portals",
        "PORTALS",
        "Warp between twin portals.",
        "5",
    ),
    ModeInfo(
        GameMode.TAILBITE,
        "Tail Bite",
        "TAIL BITE",
        "Bite your tail to sever it—costs score.",
        "6",
    ),
    ModeInfo(
        GameMode.WRAP,
        "Wrap",
        "WRAP",
        "Loop through the edges.",
        "7",
    ),
    ModeInfo(
        GameMode.ZEN,
        "Zen",
        "ZEN",
        "No walls. No game over.",
        "8",
    ),
)

SPEED_PRESETS: tuple[tuple[str, str], ...] = (
    ("chill", "CHILL"),
    ("normal", "NORMAL"),
    ("fast", "FAST"),
)


class AppState(str, Enum):
    MENU = "menu"
    PLAYING = "playing"
    PAUSED = "paused"
    GAME_OVER = "game_over"


class FoodKind(str, Enum):
    APPLE = "apple"
    GOLDEN = "golden"
    CHRONO = "chrono"
    SHIELD = "shield"
    GHOST = "ghost"
    SHRINK = "shrink"
    CURSED = "cursed"
    BLOAT = "bloat"
    HASTE = "haste"
    INVERT = "invert"


CURSED_FOOD_KINDS: tuple[FoodKind, ...] = (
    FoodKind.CURSED,
    FoodKind.BLOAT,
    FoodKind.HASTE,
    FoodKind.INVERT,
)


# Regular edible tiers: (variant_id, base_points, growth, spawn_weight)
REGULAR_FOOD_TIERS: tuple[tuple[str, int, int, float], ...] = (
    ("tier1", 10, 1, 0.62),
    ("tier2", 20, 1, 0.28),
    ("tier3", 35, 2, 0.10),
)

# Cursed/shadow penalties: (variant_id, point_penalty, shrink_amount, spawn_weight)
CURSED_FOOD_TIERS: tuple[tuple[str, int, int, float], ...] = (
    ("tier1", 15, 2, 0.55),
    ("tier2", 25, 2, 0.30),
    ("tier3", 35, 3, 0.15),
)


Direction = tuple[int, int]
GridPos = tuple[int, int]

DIR_UP: Direction = (0, -1)
DIR_DOWN: Direction = (0, 1)
DIR_LEFT: Direction = (-1, 0)
DIR_RIGHT: Direction = (1, 0)

ALL_DIRS: tuple[Direction, ...] = (DIR_UP, DIR_DOWN, DIR_LEFT, DIR_RIGHT)


def is_opposite(d1: Direction, d2: Direction) -> bool:
    return d1[0] == -d2[0] and d1[1] == -d2[1]
