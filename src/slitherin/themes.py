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

SAKURA = Theme(
    id="sakura",
    name="Sakura",
    bg_outer=(28, 17, 26),
    bg_outer_accent=(46, 25, 39),
    vignette_alpha=128,
    tile_a=(44, 30, 41),
    tile_b=(52, 36, 48),
    tile_grid_line=(96, 64, 86),
    arena_border_outer=(30, 18, 28),
    arena_border_inner=(242, 162, 192),
    arena_shadow=(12, 6, 12, 155),
    snake_head=(255, 178, 206),
    snake_body_start=(246, 142, 182),
    snake_body_end=(166, 72, 128),
    snake_belly=(255, 232, 240),
    snake_stripe=(132, 50, 96),
    snake_highlight=(255, 240, 246),
    snake_outline=(74, 24, 52),
    snake_shadow=(16, 8, 14, 130),
    snake_glow=(255, 148, 192, 62),
    eye_white=(255, 248, 250),
    eye_pupil=(44, 16, 32),
    tongue=(255, 92, 118),
    shield_color=(162, 224, 255),
    ghost_tint=(255, 224, 240),
    chrono_color=(148, 208, 255),
    wall_top=(148, 118, 126),
    wall_side=(86, 64, 72),
    wall_accent=(246, 156, 188),
    wall_shadow=(14, 8, 12, 140),
    portal_a=(255, 152, 204),
    portal_b=(255, 212, 118),
    apple_main=(248, 108, 118),
    apple_dark=(168, 42, 64),
    apple_highlight=(255, 212, 212),
    apple_stem=(122, 82, 58),
    apple_leaf=(148, 216, 156),
    apple_glow=(255, 122, 148, 92),
    golden_main=(255, 218, 106),
    golden_dark=(196, 134, 34),
    golden_highlight=(255, 250, 218),
    golden_glow=(255, 220, 118, 110),
    ambient_colors=((255, 196, 218), (255, 232, 204), (242, 156, 198)),
    spark_color=(255, 222, 236),
    ui_panel=(30, 18, 28, 226),
    ui_panel_border=(242, 162, 192, 118),
    ui_text=(252, 242, 246),
    ui_text_dim=(194, 156, 174),
    ui_accent=(252, 158, 194),
    ui_accent_soft=(252, 158, 194, 44),
    ui_accent_text=(46, 14, 32),
    ui_danger=(255, 98, 118),
    ui_gold=(255, 220, 112),
    ui_pill_bg=(54, 32, 48, 210),
    ui_pill_hover=(78, 46, 68, 232),
    draw_scanlines=False,
    add_glow_pass=True,
    organic_details=True,
    food_shape="apple",
    snake_pattern="scales",
)

ARCTIC = Theme(
    id="arctic",
    name="Arctic",
    bg_outer=(10, 20, 28),
    bg_outer_accent=(16, 36, 48),
    vignette_alpha=136,
    tile_a=(20, 36, 48),
    tile_b=(25, 44, 58),
    tile_grid_line=(62, 108, 134),
    arena_border_outer=(10, 22, 32),
    arena_border_inner=(126, 226, 242),
    arena_shadow=(4, 10, 16, 170),
    snake_head=(164, 252, 244),
    snake_body_start=(104, 228, 236),
    snake_body_end=(52, 128, 186),
    snake_belly=(222, 252, 255),
    snake_stripe=(34, 86, 132),
    snake_highlight=(240, 255, 255),
    snake_outline=(14, 42, 66),
    snake_shadow=(4, 12, 20, 140),
    snake_glow=(122, 236, 246, 68),
    eye_white=(246, 254, 255),
    eye_pupil=(12, 28, 42),
    tongue=(255, 118, 132),
    shield_color=(188, 238, 255),
    ghost_tint=(228, 248, 255),
    chrono_color=(138, 206, 255),
    wall_top=(126, 154, 172),
    wall_side=(64, 86, 102),
    wall_accent=(138, 232, 248),
    wall_shadow=(4, 12, 20, 150),
    portal_a=(122, 246, 238),
    portal_b=(162, 178, 255),
    apple_main=(255, 122, 92),
    apple_dark=(176, 54, 46),
    apple_highlight=(255, 212, 192),
    apple_stem=(168, 226, 242),
    apple_leaf=(138, 242, 224),
    apple_glow=(255, 132, 98, 96),
    golden_main=(255, 232, 134),
    golden_dark=(196, 146, 44),
    golden_highlight=(255, 254, 232),
    golden_glow=(255, 232, 136, 112),
    ambient_colors=((168, 246, 255), (218, 246, 255), (144, 255, 214)),
    spark_color=(206, 252, 255),
    ui_panel=(12, 26, 36, 228),
    ui_panel_border=(126, 226, 242, 120),
    ui_text=(238, 250, 254),
    ui_text_dim=(144, 184, 204),
    ui_accent=(178, 218, 255),
    ui_accent_soft=(178, 218, 255, 42),
    ui_accent_text=(8, 28, 38),
    ui_danger=(255, 114, 114),
    ui_gold=(255, 226, 126),
    ui_pill_bg=(24, 46, 62, 212),
    ui_pill_hover=(36, 68, 90, 234),
    draw_scanlines=False,
    add_glow_pass=True,
    organic_details=False,
    food_shape="gem",
    snake_pattern="circuit",
)

SUNSET = Theme(
    id="sunset",
    name="Sunset",
    bg_outer=(28, 15, 18),
    bg_outer_accent=(48, 22, 24),
    vignette_alpha=136,
    tile_a=(44, 26, 28),
    tile_b=(52, 31, 33),
    tile_grid_line=(104, 58, 56),
    arena_border_outer=(28, 14, 16),
    arena_border_inner=(255, 146, 86),
    arena_shadow=(12, 4, 6, 165),
    snake_head=(255, 188, 98),
    snake_body_start=(255, 134, 78),
    snake_body_end=(176, 56, 98),
    snake_belly=(255, 232, 196),
    snake_stripe=(128, 42, 62),
    snake_highlight=(255, 244, 218),
    snake_outline=(68, 20, 30),
    snake_shadow=(16, 6, 8, 138),
    snake_glow=(255, 142, 82, 66),
    eye_white=(255, 248, 236),
    eye_pupil=(38, 12, 18),
    tongue=(255, 86, 126),
    shield_color=(142, 224, 255),
    ghost_tint=(255, 224, 206),
    chrono_color=(152, 206, 255),
    wall_top=(142, 92, 78),
    wall_side=(78, 46, 42),
    wall_accent=(255, 156, 92),
    wall_shadow=(14, 6, 8, 150),
    portal_a=(255, 184, 76),
    portal_b=(255, 92, 156),
    apple_main=(255, 198, 66),
    apple_dark=(196, 98, 24),
    apple_highlight=(255, 248, 196),
    apple_stem=(255, 118, 96),
    apple_leaf=(255, 226, 152),
    apple_glow=(255, 192, 78, 108),
    golden_main=(255, 236, 122),
    golden_dark=(214, 138, 26),
    golden_highlight=(255, 255, 232),
    golden_glow=(255, 224, 112, 122),
    ambient_colors=((255, 186, 108), (255, 124, 118), (255, 228, 148)),
    spark_color=(255, 226, 156),
    ui_panel=(30, 16, 18, 228),
    ui_panel_border=(255, 152, 92, 118),
    ui_text=(254, 242, 232),
    ui_text_dim=(198, 152, 138),
    ui_accent=(255, 148, 86),
    ui_accent_soft=(255, 148, 86, 44),
    ui_accent_text=(42, 16, 10),
    ui_danger=(255, 92, 104),
    ui_gold=(255, 222, 102),
    ui_pill_bg=(56, 30, 30, 212),
    ui_pill_hover=(82, 44, 40, 234),
    draw_scanlines=False,
    add_glow_pass=True,
    organic_details=False,
    food_shape="orb",
    snake_pattern="bands",
)

THEMES: tuple[Theme, ...] = (BOTANICAL, MIDNIGHT_SYNTH, OBSIDIAN_GOLD, SAKURA, ARCTIC, SUNSET)
