"""Curated art-directed color palettes and theme definitions."""

from __future__ import annotations

from dataclasses import dataclass

Color = tuple[int, int, int]
ColorA = tuple[int, int, int, int]


@dataclass(frozen=True)
class Theme:
    id: str
    name: str
    # Window / framing
    bg_outer: Color
    bg_outer_accent: Color
    vignette_alpha: int
    # Arena floor
    tile_a: Color
    tile_b: Color
    tile_grid_line: Color
    arena_border_outer: Color
    arena_border_inner: Color
    arena_shadow: ColorA
    # Snake
    snake_head: Color
    snake_body_start: Color
    snake_body_end: Color
    snake_belly: Color
    snake_stripe: Color
    snake_highlight: Color
    snake_outline: Color
    snake_shadow: ColorA
    snake_glow: ColorA
    eye_white: Color
    eye_pupil: Color
    tongue: Color
    # Shield / Ghost / Chrono tints
    shield_color: Color
    ghost_tint: Color
    chrono_color: Color
    # Environment / obstacles
    wall_top: Color
    wall_side: Color
    wall_accent: Color
    wall_shadow: ColorA
    portal_a: Color
    portal_b: Color
    # Food
    apple_main: Color
    apple_dark: Color
    apple_highlight: Color
    apple_stem: Color
    apple_leaf: Color
    apple_glow: ColorA
    golden_main: Color
    golden_dark: Color
    golden_highlight: Color
    golden_glow: ColorA
    # Particles & ambiance
    ambient_colors: tuple[Color, ...]
    spark_color: Color
    # UI
    ui_panel: ColorA
    ui_panel_border: ColorA
    ui_text: Color
    ui_text_dim: Color
    ui_accent: Color
    ui_accent_soft: ColorA
    ui_accent_text: Color
    ui_danger: Color
    ui_gold: Color
    ui_pill_bg: ColorA
    ui_pill_hover: ColorA
    # Stylistic toggles
    draw_scanlines: bool = False
    add_glow_pass: bool = False
    organic_details: bool = False
    food_shape: str = "apple"  # "apple", "orb", "gem"
    snake_pattern: str = "scales"  # "scales", "circuit", "bands"


BOTANICAL = Theme(
    id="botanical",
    name="Botanical",
    bg_outer=(18, 30, 24),
    bg_outer_accent=(27, 46, 36),
    vignette_alpha=120,
    tile_a=(35, 62, 46),
    tile_b=(41, 71, 53),
    tile_grid_line=(55, 92, 68),
    arena_border_outer=(19, 36, 27),
    arena_border_inner=(92, 148, 108),
    arena_shadow=(8, 14, 10, 150),
    snake_head=(72, 224, 134),
    snake_body_start=(58, 206, 120),
    snake_body_end=(28, 126, 78),
    snake_belly=(145, 242, 178),
    snake_stripe=(22, 108, 66),
    snake_highlight=(186, 255, 208),
    snake_outline=(16, 62, 38),
    snake_shadow=(9, 20, 13, 125),
    snake_glow=(60, 220, 130, 48),
    eye_white=(248, 252, 244),
    eye_pupil=(16, 26, 20),
    tongue=(255, 92, 114),
    shield_color=(98, 214, 255),
    ghost_tint=(170, 248, 232),
    chrono_color=(110, 195, 255),
    wall_top=(132, 128, 112),
    wall_side=(76, 74, 64),
    wall_accent=(84, 156, 94),
    wall_shadow=(10, 18, 12, 135),
    portal_a=(68, 222, 255),
    portal_b=(255, 168, 68),
    apple_main=(236, 62, 74),
    apple_dark=(162, 26, 40),
    apple_highlight=(255, 176, 170),
    apple_stem=(116, 76, 44),
    apple_leaf=(88, 198, 96),
    apple_glow=(255, 86, 94, 85),
    golden_main=(255, 206, 64),
    golden_dark=(196, 126, 16),
    golden_highlight=(255, 248, 200),
    golden_glow=(255, 216, 84, 110),
    ambient_colors=((238, 246, 164), (132, 232, 172), (255, 218, 122)),
    spark_color=(255, 242, 166),
    ui_panel=(17, 30, 24, 222),
    ui_panel_border=(106, 168, 122, 110),
    ui_text=(238, 248, 240),
    ui_text_dim=(154, 186, 164),
    ui_accent=(92, 228, 144),
    ui_accent_soft=(92, 228, 144, 42),
    ui_accent_text=(14, 34, 22),
    ui_danger=(255, 104, 112),
    ui_gold=(255, 214, 84),
    ui_pill_bg=(34, 58, 44, 200),
    ui_pill_hover=(50, 86, 64, 225),
    draw_scanlines=False,
    add_glow_pass=False,
    organic_details=True,
    food_shape="apple",
    snake_pattern="scales",
)

MIDNIGHT_SYNTH = Theme(
    id="synth",
    name="Cyber",
    bg_outer=(8, 7, 20),
    bg_outer_accent=(19, 13, 44),
    vignette_alpha=155,
    tile_a=(13, 14, 34),
    tile_b=(18, 19, 46),
    tile_grid_line=(42, 58, 118),
    arena_border_outer=(14, 10, 36),
    arena_border_inner=(0, 232, 255),
    arena_shadow=(0, 0, 0, 180),
    snake_head=(70, 255, 244),
    snake_body_start=(0, 232, 255),
    snake_body_end=(168, 62, 255),
    snake_belly=(200, 255, 255),
    snake_stripe=(20, 44, 96),
    snake_highlight=(228, 255, 255),
    snake_outline=(6, 18, 46),
    snake_shadow=(0, 0, 0, 145),
    snake_glow=(0, 238, 255, 78),
    eye_white=(255, 255, 255),
    eye_pupil=(28, 8, 52),
    tongue=(255, 64, 168),
    shield_color=(128, 228, 255),
    ghost_tint=(220, 180, 255),
    chrono_color=(120, 185, 255),
    wall_top=(68, 52, 128),
    wall_side=(32, 22, 68),
    wall_accent=(255, 62, 168),
    wall_shadow=(0, 0, 0, 165),
    portal_a=(0, 245, 255),
    portal_b=(255, 58, 184),
    apple_main=(255, 48, 128),
    apple_dark=(162, 14, 82),
    apple_highlight=(255, 196, 224),
    apple_stem=(0, 240, 255),
    apple_leaf=(110, 255, 220),
    apple_glow=(255, 56, 142, 120),
    golden_main=(255, 222, 68),
    golden_dark=(208, 120, 18),
    golden_highlight=(255, 252, 214),
    golden_glow=(255, 218, 72, 130),
    ambient_colors=((0, 242, 255), (255, 78, 182), (176, 118, 255)),
    spark_color=(110, 250, 255),
    ui_panel=(12, 11, 32, 228),
    ui_panel_border=(0, 224, 255, 130),
    ui_text=(238, 246, 255),
    ui_text_dim=(146, 158, 206),
    ui_accent=(0, 238, 255),
    ui_accent_soft=(0, 238, 255, 42),
    ui_accent_text=(8, 18, 36),
    ui_danger=(255, 74, 136),
    ui_gold=(255, 224, 82),
    ui_pill_bg=(26, 24, 62, 210),
    ui_pill_hover=(42, 42, 98, 235),
    draw_scanlines=True,
    add_glow_pass=True,
    organic_details=False,
    food_shape="orb",
    snake_pattern="circuit",
)

OBSIDIAN_GOLD = Theme(
    id="obsidian",
    name="Obsidian",
    bg_outer=(14, 15, 18),
    bg_outer_accent=(24, 25, 31),
    vignette_alpha=145,
    tile_a=(25, 27, 32),
    tile_b=(30, 32, 38),
    tile_grid_line=(48, 50, 58),
    arena_border_outer=(14, 15, 18),
    arena_border_inner=(212, 168, 86),
    arena_shadow=(0, 0, 0, 175),
    snake_head=(248, 206, 114),
    snake_body_start=(234, 182, 82),
    snake_body_end=(148, 102, 42),
    snake_belly=(255, 238, 192),
    snake_stripe=(116, 78, 28),
    snake_highlight=(255, 246, 216),
    snake_outline=(56, 38, 16),
    snake_shadow=(0, 0, 0, 145),
    snake_glow=(238, 186, 78, 56),
    eye_white=(252, 248, 236),
    eye_pupil=(20, 18, 16),
    tongue=(232, 84, 72),
    shield_color=(142, 212, 238),
    ghost_tint=(242, 236, 224),
    chrono_color=(138, 196, 234),
    wall_top=(86, 86, 92),
    wall_side=(46, 46, 52),
    wall_accent=(212, 168, 86),
    wall_shadow=(0, 0, 0, 165),
    portal_a=(238, 186, 82),
    portal_b=(126, 214, 228),
    apple_main=(226, 68, 68),
    apple_dark=(144, 28, 34),
    apple_highlight=(255, 186, 174),
    apple_stem=(164, 128, 72),
    apple_leaf=(118, 182, 112),
    apple_glow=(232, 82, 72, 92),
    golden_main=(255, 226, 122),
    golden_dark=(196, 136, 28),
    golden_highlight=(255, 254, 234),
    golden_glow=(255, 214, 102, 115),
    ambient_colors=((246, 208, 118), (222, 214, 198), (192, 144, 68)),
    spark_color=(255, 226, 140),
    ui_panel=(20, 21, 26, 232),
    ui_panel_border=(212, 168, 86, 115),
    ui_text=(246, 242, 232),
    ui_text_dim=(168, 162, 150),
    ui_accent=(238, 190, 92),
    ui_accent_soft=(238, 190, 92, 40),
    ui_accent_text=(22, 18, 12),
    ui_danger=(238, 92, 88),
    ui_gold=(255, 216, 108),
    ui_pill_bg=(38, 39, 46, 215),
    ui_pill_hover=(58, 56, 52, 235),
    draw_scanlines=False,
    add_glow_pass=True,
    organic_details=False,
    food_shape="gem",
    snake_pattern="bands",
)

THEMES: tuple[Theme, ...] = (BOTANICAL, MIDNIGHT_SYNTH, OBSIDIAN_GOLD)
