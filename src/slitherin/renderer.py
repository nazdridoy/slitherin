"""Silky-smooth 60 FPS renderer: tapered interpolated snake, wrap/portal ribbons, portals, HUD, and glass overlays."""

from __future__ import annotations

import math
from dataclasses import dataclass

import pygame

from .config import (
    APP_VERSION,
    ARENA_MARGIN_BOTTOM,
    ARENA_MARGIN_X,
    AppState,
    CHRONO_DURATION_SEC,
    CURSED_FOOD_KINDS,
    FoodKind,
    GHOST_DURATION_SEC,
    GameMode,
    GridPos,
    HASTE_DURATION_SEC,
    HUD_HEIGHT,
    INVERT_DURATION_SEC,
    MODES,
    SPEED_PRESETS,
)
from .effects import EffectsManager
from .engine import SnakeSimulation
from .sprites import SpriteCache, make_rounded_mask, make_rounded_rect_surface, render_animated_title_logo
from .themes import Color, THEMES, Theme


def _lerp_color(c1: Color, c2: Color, t: float) -> Color:
    t = max(0.0, min(1.0, t))
    return (
        int(c1[0] + (c2[0] - c1[0]) * t),
        int(c1[1] + (c2[1] - c1[1]) * t),
        int(c1[2] + (c2[2] - c1[2]) * t),
    )


def _draw_star(
    surface: pygame.Surface, cx: float, cy: float, r_out: float, color: Color
) -> None:
    """Draw a crisp 5-point vector star without relying on font glyphs."""
    pts = []
    r_in = r_out * 0.44
    for i in range(10):
        ang = -math.pi / 2 + i * (math.pi / 5)
        r = r_out if i % 2 == 0 else r_in
        pts.append((cx + math.cos(ang) * r, cy + math.sin(ang) * r))
    pygame.draw.polygon(surface, color, pts)


def _dedupe_chain(
    chain: list[tuple[float, float, float]], eps: float = 0.25
) -> list[tuple[float, float, float]]:
    """Drop zero-length duplicate points (which happen at alpha=0 on tick rollovers)."""
    if len(chain) <= 1:
        return chain
    out = [chain[0]]
    for pt in chain[1:]:
        if math.hypot(pt[0] - out[-1][0], pt[1] - out[-1][1]) > eps:
            out.append(pt)
    return out


def _fillet_chain(
    chain: list[tuple[float, float, float]],
    fillet_r: float,
    bezier_steps: int = 8,
) -> list[tuple[float, float, float]]:
    """Replace interior bends with local quadratic Bezier fillets.

    Unlike global Chaikin subdivision, local fillets keep every interior bend
    locked in place and grow/shrink smoothly from 0 at head/tail across ticks,
    eliminating corner snapping and flicker.
    """
    pts = _dedupe_chain(chain)
    if len(pts) < 3:
        return pts

    out: list[tuple[float, float, float]] = [pts[0]]
    for i in range(1, len(pts) - 1):
        ax, ay, sa = pts[i - 1]
        bx, by, sb = pts[i]
        cx, cy, sc = pts[i + 1]
        vx1, vy1 = ax - bx, ay - by
        vx2, vy2 = cx - bx, cy - by
        d1 = math.hypot(vx1, vy1)
        d2 = math.hypot(vx2, vy2)
        if d1 < 0.5 or d2 < 0.5:
            out.append(pts[i])
            continue
        u1x, u1y = vx1 / d1, vy1 / d1
        u2x, u2y = vx2 / d2, vy2 / d2
        # Skip collinear segments
        if u1x * u2x + u1y * u2y < -0.995:
            out.append(pts[i])
            continue
        r = min(fillet_r, d1 * 0.48, d2 * 0.48)
        if r < 0.6:
            out.append(pts[i])
            continue
        ex, ey = bx + u1x * r, by + u1y * r
        xx, xy = bx + u2x * r, by + u2y * r
        se = sb + (sa - sb) * (r / d1)
        sx = sb + (sc - sb) * (r / d2)
        for k in range(bezier_steps + 1):
            t = k / bezier_steps
            mt = 1.0 - t
            qx = mt * mt * ex + 2.0 * mt * t * bx + t * t * xx
            qy = mt * mt * ey + 2.0 * mt * t * by + t * t * xy
            qs = mt * mt * se + 2.0 * mt * t * sb + t * t * sx
            out.append((qx, qy, qs))
    out.append(pts[-1])
    return out


def _sample_chain_at_dist(
    pts: list[tuple[float, float, float]],
    cum: list[float],
    target_d: float,
) -> tuple[float, float, float] | None:
    """Linearly interpolate (x, y, sidx) at exact arc distance along a chain."""
    if not pts or target_d < 0.0 or target_d > cum[-1]:
        return None
    lo, hi = 0, len(cum) - 1
    while lo + 1 < hi:
        mid = (lo + hi) // 2
        if cum[mid] <= target_d:
            lo = mid
        else:
            hi = mid
    span = cum[hi] - cum[lo]
    t = (target_d - cum[lo]) / span if span > 1e-6 else 0.0
    x0, y0, s0 = pts[lo]
    x1, y1, s1 = pts[hi]
    return (x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, s0 + (s1 - s0) * t)


def _draw_rounded_rect_alpha(
    surface: pygame.Surface,
    rect: pygame.Rect,
    fill: tuple[int, int, int, int],
    radius: int = 12,
    border_color: tuple[int, int, int, int] | None = None,
    border_width: int = 1,
) -> None:
    if rect.width <= 0 or rect.height <= 0:
        return
    aa_surf = make_rounded_rect_surface(
        rect.width, rect.height, fill, radius=radius, border_color=border_color, border_width=border_width
    )
    surface.blit(aa_surf, rect.topleft)


@dataclass
class ArenaLayout:
    tile_size: int
    x: int
    y: int
    w: int
    h: int
    cols: int
    rows: int

    def tile_center(self, pos: GridPos) -> tuple[float, float]:
        return (self.x + (pos[0] + 0.5) * self.tile_size, self.y + (pos[1] + 0.5) * self.tile_size)

    def local_center(self, pos: GridPos) -> tuple[float, float]:
        return ((pos[0] + 0.5) * self.tile_size, (pos[1] + 0.5) * self.tile_size)


@dataclass
class ButtonRect:
    action: str
    rect: pygame.Rect


class GameRenderer:
    """Renders the entire game with polished typography, smooth splines, and frosted overlays."""

    def __init__(self) -> None:
        self.sprites = SpriteCache()
        self.buttons: list[ButtonRect] = []
        self._snake_layers: dict[str, pygame.Surface] = {}
        self._icon_cache: dict[tuple, pygame.Surface] = {}
        self._load_fonts()

    def _swatch_circle(self, r: int, color: Color, ring_color: Color | None = None, outline_color: Color | None = None) -> pygame.Surface:
        """Cached 4x supersampled circular color swatch (zero jagged pixels)."""
        key = ("sw", r, color, ring_color, outline_color)
        cached = self._icon_cache.get(key)
        if cached is not None:
            return cached
        ss = 4
        pad = 4 if ring_color is not None else 2
        sz = (r + pad) * 2
        hi = pygame.Surface((sz * ss, sz * ss), pygame.SRCALPHA)
        c = sz * ss * 0.5
        if ring_color is not None:
            pygame.draw.circle(hi, ring_color, (c, c), (r + 3.2) * ss, width=int(2.0 * ss))
        if outline_color is not None:
            pygame.draw.circle(hi, outline_color, (c, c), (r + 1.2) * ss)
        pygame.draw.circle(hi, color, (c, c), r * ss)
        # Subtle glossy top glint
        glint = pygame.Surface((sz * ss, sz * ss), pygame.SRCALPHA)
        pygame.draw.ellipse(glint, (255, 255, 255, 92), (c - r * 0.45 * ss, c - r * 0.65 * ss, r * 0.9 * ss, r * 0.45 * ss))
        hi.blit(glint, (0, 0))
        out = pygame.transform.smoothscale(hi, (sz, sz))
        self._icon_cache[key] = out
        return out

    def _play_icon(self, size: int, color: Color) -> pygame.Surface:
        key = ("play", size, color)
        cached = self._icon_cache.get(key)
        if cached is not None:
            return cached
        ss = 4
        hi = pygame.Surface((size * ss, size * ss), pygame.SRCALPHA)
        s = size * ss
        pts = [(s * 0.22, s * 0.14), (s * 0.86, s * 0.50), (s * 0.22, s * 0.86)]
        pygame.draw.polygon(hi, color, pts)
        # Softly round corners via small circles
        for px, py in pts:
            pygame.draw.circle(hi, color, (px, py), s * 0.06)
        out = pygame.transform.smoothscale(hi, (size, size))
        self._icon_cache[key] = out
        return out

    def _chevron_icon(self, size: int, color: Color) -> pygame.Surface:
        key = ("chev", size, color)
        cached = self._icon_cache.get(key)
        if cached is not None:
            return cached
        ss = 4
        hi = pygame.Surface((size * ss, size * ss), pygame.SRCALPHA)
        s = size * ss
        pts = [(s * 0.20, s * 0.16), (s * 0.84, s * 0.50), (s * 0.20, s * 0.84)]
        pygame.draw.polygon(hi, color, pts)
        out = pygame.transform.smoothscale(hi, (size, size))
        self._icon_cache[key] = out
        return out

    def _get_snake_layer(self, name: str, w: int, h: int) -> pygame.Surface:
        """Reuse scratch surfaces without reallocating every frame as bbox fluctuates."""
        surf = self._snake_layers.get(name)
        if surf is None or surf.get_width() < w or surf.get_height() < h:
            # Grow with slack so small bbox oscillations never reallocate
            nw = max(w, surf.get_width() if surf else 0, 256)
            nh = max(h, surf.get_height() if surf else 0, 256)
            surf = pygame.Surface((nw, nh), pygame.SRCALPHA)
            self._snake_layers[name] = surf
        surf.fill((0, 0, 0, 0), (0, 0, w, h))
        return surf

    def _load_fonts(self) -> None:
        # Crisp editorial font pairing with graceful system fallbacks
        def pick(candidates: list[str], size: int, bold: bool = False) -> pygame.font.Font:
            path = pygame.font.match_font(",".join(candidates))
            if path:
                f = pygame.font.Font(path, size)
                # Only force synthetic bold if not already a display face
                if bold and "bebas" not in path.lower():
                    f.set_bold(bold)
                return f
            return pygame.font.SysFont("sans", size, bold=bold)

        display_faces = ["Bebas Neue", "Barlow Condensed", "Anton", "Bahnschrift", "DM Sans", "Cantarell", "Noto Sans"]
        arcade_faces = ["Fredoka One", "Cooper Black", "Barlow Black", "Arial Rounded MT Bold", "DM Sans", "sans"]
        ui_faces = ["DM Sans", "Barlow", "Cantarell", "Noto Sans", "Liberation Sans", "DejaVu Sans", "arial"]
        mono_faces = ["Fira Code", "JetBrains Mono", "Adwaita Mono", "DejaVu Sans Mono", "monospace"]

        self.display_font_path: str | None = pygame.font.match_font(",".join(display_faces))
        self.font_title = pick(display_faces, 112, bold=True)
        self.font_subtitle = pick(ui_faces, 14, bold=False)
        self.font_heading = pick(arcade_faces, 34, bold=False)
        self.font_hud_val = pick(arcade_faces, 26, bold=False)
        self.font_hud_label = pick(ui_faces, 12, bold=True)
        self.font_btn = pick(arcade_faces, 17, bold=False)
        self.font_btn_lg = pick(arcade_faces, 23, bold=False)
        self.font_pill = pick(ui_faces, 14, bold=True)
        self.font_menu_item = pick(arcade_faces, 23, bold=False)
        self.font_menu_item_active = pick(arcade_faces, 25, bold=False)
        self.font_menu_score = pick(arcade_faces, 16, bold=False)
        self.font_menu_meta = pick(ui_faces, 14, bold=False)
        self.font_menu_seg = pick(ui_faces, 13, bold=False)
        self.font_menu_seg_active = pick(arcade_faces, 13, bold=False)
        self.font_mono = pick(mono_faces, 12, bold=False)
        self.font_mono_sm = pick(mono_faces, 11, bold=False)
        self.font_small = pick(ui_faces, 13, bold=False)
        self.font_float = pick(arcade_faces, 18, bold=False)

    def compute_layout(self, win_w: int, win_h: int, cols: int, rows: int) -> ArenaLayout:
        avail_w = max(200, win_w - ARENA_MARGIN_X * 2)
        avail_h = max(200, win_h - HUD_HEIGHT - ARENA_MARGIN_BOTTOM)
        tile_size = max(16, min(avail_w // cols, avail_h // rows))
        w = cols * tile_size
        h = rows * tile_size
        x = (win_w - w) // 2
        y = HUD_HEIGHT + (avail_h - h) // 2
        return ArenaLayout(tile_size=tile_size, x=x, y=y, w=w, h=h, cols=cols, rows=rows)

    def render(
        self,
        screen: pygame.Surface,
        sim: SnakeSimulation,
        effects: EffectsManager,
        theme: Theme,
        state: AppState,
        show_grid: bool,
        sound_enabled: bool,
        mouse_pos: tuple[int, int],
        time_sec: float,
        selected_mode: GameMode | None = None,
        selected_speed: str | None = None,
        highscores: dict[str, int] | None = None,
        mode_scroll: int = 0,
    ) -> ArenaLayout:
        self.buttons = []
        ui_mode = selected_mode if selected_mode is not None else sim.mode
        ui_speed = selected_speed if selected_speed is not None else sim.speed_preset
        ui_scores = highscores if highscores is not None else sim.highscores
        win_w, win_h = screen.get_size()
        layout = self.compute_layout(win_w, win_h, sim.cols, sim.rows)
        self.sprites.ensure_sprites(layout.tile_size, theme)

        # 1. Rich textured window backdrop + floating ambient motes
        bg = self.sprites.get_bg(win_w, win_h, theme)
        screen.blit(bg, (0, 0))
        effects.draw_ambient(screen, theme.ambient_colors, time_sec)

        # Apply micro screen-shake to arena world
        ox = int(round(effects.shake_x))
        oy = int(round(effects.shake_y))
        ax = layout.x + ox
        ay = layout.y + oy

        # 2. Arena outer drop shadow + mode-appropriate frame:
        # Walled modes get a solid sculpted bezel (frame_pad=8); Wrap/Zen hug the tiles
        # flush (0px gap!) with a subtle glowing dashed threshold so the snake slips right through.
        frame_pad = 0 if sim.wraps else 8
        inner_r = 14
        outer_r = inner_r + frame_pad + (1 if sim.wraps else 0)
        shadow_rect = pygame.Rect(
            ax - frame_pad, ay - frame_pad + 8, layout.w + frame_pad * 2, layout.h + frame_pad * 2
        )
        _draw_rounded_rect_alpha(screen, shadow_rect, theme.arena_shadow, radius=outer_r + 1)
        frame_rect = pygame.Rect(
            ax - frame_pad - (1 if sim.wraps else 0),
            ay - frame_pad - (1 if sim.wraps else 0),
            layout.w + (frame_pad + (1 if sim.wraps else 0)) * 2,
            layout.h + (frame_pad + (1 if sim.wraps else 0)) * 2,
        )
        border_col = theme.arena_border_inner
        if sim.wraps:
            border_col = _lerp_color(theme.arena_border_inner, theme.portal_a, 0.45)
            # Subtle continuous soft halo line right on the tile boundary (zero dark bezel gap)
            _draw_rounded_rect_alpha(
                screen,
                frame_rect,
                (0, 0, 0, 0),
                radius=outer_r,
                border_color=(*border_col, 95),
                border_width=2,
            )
        else:
            _draw_rounded_rect_alpha(
                screen,
                frame_rect,
                (*theme.arena_border_outer, 255),
                radius=outer_r,
                border_color=(*border_col, 255),
                border_width=2,
            )

        # Subtle glowing edge pulse during Chrono, Ghost, or Shield
        if sim.chrono_timer > 0 or sim.ghost_timer > 0 or sim.has_shield:
            glow_col = (
                theme.chrono_color
                if sim.chrono_timer > 0
                else (theme.ghost_tint if sim.ghost_timer > 0 else theme.shield_color)
            )
            pulse_a = int(50 + 38 * (0.5 + 0.5 * math.sin(time_sec * 5.0)))
            _draw_rounded_rect_alpha(
                screen, frame_rect.inflate(6, 6), (0, 0, 0, 0), radius=outer_r + 3,
                border_color=(*glow_col, pulse_a), border_width=3
            )

        # 3. Render world inside arena surface (clips wrap/portal edges cleanly!)
        arena_canvas = self.sprites.get_arena(sim.cols, sim.rows, layout.tile_size, theme, show_grid).copy()

        # Portals
        if sim.portals:
            self._draw_portals(arena_canvas, sim, layout, theme, time_sec)

        # Walls (Gauntlet mode)
        if sim.walls:
            self._draw_walls(arena_canvas, sim, layout)

        # Foods with breathing halo & radial countdown rings
        self._draw_foods(arena_canvas, sim, layout, theme, time_sec)

        # Smooth tapered interpolated snake ribbon + expressive head
        self._draw_snake(arena_canvas, sim, layout, theme, effects.eat_punch, time_sec)

        # Round-clip final arena canvas with anti-aliased SDF mask to match frame
        arena_canvas.blit(
            make_rounded_mask(layout.w, layout.h, radius=inner_r),
            (0, 0),
            special_flags=pygame.BLEND_RGBA_MULT,
        )

        screen.blit(arena_canvas, (ax, ay))

        # Crisp flush dashed wrap threshold drawn directly on top of the exact arena boundary
        if sim.wraps:
            self._draw_wrap_hints(screen, ax, ay, layout, theme, time_sec)

        # World FX (particles, shockwaves, floating texts) drawn on top of arena so bursts escape cleanly!
        effects.draw_world_fx(screen, self.font_float)

        # Subtle scanlines overlay for Cyber theme
        if self.sprites.scanlines is not None:
            screen.blit(self.sprites.scanlines, (0, 0))

        # Flash impact overlay
        effects.draw_flash(screen)

        # 4. State Overlays (drawn before crisp top utility buttons on Menu!)
        if state == AppState.MENU:
            self._draw_menu_overlay(
                screen, ui_mode, ui_speed, ui_scores, theme, mouse_pos, time_sec, win_w, win_h, layout, mode_scroll
            )
        elif state == AppState.PAUSED:
            self._draw_pause_overlay(screen, sim, theme, mouse_pos, win_w, win_h)
        elif state == AppState.GAME_OVER:
            self._draw_gameover_overlay(screen, sim, theme, mouse_pos, time_sec, win_w, win_h)

        # 5. Sleek Top HUD Bar (minimal right-only strip on Menu; full HUD during play)
        self._draw_hud(
            screen, sim, ui_mode, ui_speed, ui_scores, theme, state, sound_enabled, show_grid, mouse_pos, time_sec, layout
        )

        return layout

    def _draw_wrap_hints(
        self, screen: pygame.Surface, ax: int, ay: int, layout: ArenaLayout, theme: Theme, time_sec: float
    ) -> None:
        """Draw a crisp flush breathing dashed border directly along the wrap threshold."""
        alpha = int(125 + 65 * (0.5 + 0.5 * math.sin(time_sec * 2.6)))
        col_hi = (*_lerp_color(theme.arena_border_inner, theme.portal_a, 0.55), alpha)
        dash_len = max(10, int(layout.tile_size * 0.42))
        gap_len = max(8, int(layout.tile_size * 0.30))
        period = dash_len + gap_len
        pad_corner = 18

        s = self._get_snake_layer("wrap_edge", layout.w + 4, layout.h + 4).subsurface((0, 0, layout.w + 4, layout.h + 4))
        w = layout.w
        h = layout.h

        # Top & bottom straight edges
        x = pad_corner
        while x < w - pad_corner:
            x1 = min(x + dash_len, w - pad_corner)
            if x1 - x >= 3:
                pygame.draw.line(s, col_hi, (x + 2, 2), (x1 + 2, 2), 2)
                pygame.draw.line(s, col_hi, (x + 2, h + 1), (x1 + 2, h + 1), 2)
            x += period

        # Left & right straight edges
        y = pad_corner
        while y < h - pad_corner:
            y1 = min(y + dash_len, h - pad_corner)
            if y1 - y >= 3:
                pygame.draw.line(s, col_hi, (2, y + 2), (2, y1 + 2), 2)
                pygame.draw.line(s, col_hi, (w + 1, y + 2), (w + 1, y1 + 2), 2)
            y += period

        screen.blit(s, (ax - 2, ay - 2))

    def _draw_portals(
        self, surf: pygame.Surface, sim: SnakeSimulation, layout: ArenaLayout, theme: Theme, time_sec: float
    ) -> None:
        ts = layout.tile_size
        for pair in sim.portals:
            col = theme.portal_a if pair.color_idx == 0 else theme.portal_b
            glow = self.sprites.portal_glow_a if pair.color_idx == 0 else self.sprites.portal_glow_b
            for pos in (pair.a, pair.b):
                cx, cy = layout.local_center(pos)
                if glow is not None:
                    surf.blit(glow, (int(cx - glow.get_width() // 2), int(cy - glow.get_height() // 2)))
                pulse = 1.0 + 0.08 * math.sin(time_sec * 4.5 + pair.color_idx * 1.7)
                r_out = ts * 0.44 * pulse
                # Deep vortex core
                pygame.draw.circle(surf, (10, 12, 20), (int(cx), int(cy)), int(r_out * 0.88))
                # Spinning arcs
                arc_rect = pygame.Rect(int(cx - r_out), int(cy - r_out), int(r_out * 2), int(r_out * 2))
                for k in range(3):
                    start = time_sec * 3.8 + k * (math.tau / 3.0)
                    pygame.draw.arc(surf, col, arc_rect, start, start + 1.35, max(2, ts // 11))
                inner_r = r_out * 0.56
                inner_rect = pygame.Rect(
                    int(cx - inner_r), int(cy - inner_r), int(inner_r * 2), int(inner_r * 2)
                )
                pygame.draw.arc(
                    surf,
                    _lerp_color(col, (255, 255, 255), 0.55),
                    inner_rect,
                    -time_sec * 5.2,
                    -time_sec * 5.2 + 2.2,
                    max(2, ts // 14),
                )

    def _draw_walls(self, surf: pygame.Surface, sim: SnakeSimulation, layout: ArenaLayout) -> None:
        wall_spr = self.sprites.wall
        if wall_spr is None:
            return
        ts = layout.tile_size
        for wb in sim.walls.values():
            # Pop-in elastic scale animation when a new obstacle spawns
            if wb.spawn_age < 0.25:
                t = wb.spawn_age / 0.25
                sc = min(1.12, 0.2 + 0.92 * (1.0 - (1.0 - t) ** 3))
                sz = max(4, int(ts * sc))
                spr = pygame.transform.smoothscale(wall_spr, (sz, sz))
                cx, cy = layout.local_center(wb.pos)
                surf.blit(spr, (int(cx - sz // 2), int(cy - sz // 2)))
            else:
                surf.blit(wall_spr, (wb.pos[0] * ts, wb.pos[1] * ts))

    def _draw_smooth_arc(
        self,
        surf: pygame.Surface,
        cx: float,
        cy: float,
        radius: float,
        ratio: float,
        color: Color,
        width: float,
    ) -> None:
        """Render a silky 4x-supersampled anti-aliased countdown arc with rounded caps."""
        ratio = max(0.0, min(1.0, ratio))
        if ratio <= 0.005:
            return
        scale = 4
        pad = int(math.ceil(width + 3))
        sz_1x = int(math.ceil((radius + pad) * 2))
        hi_sz = sz_1x * scale
        hi = pygame.Surface((hi_sz, hi_sz), pygame.SRCALPHA)
        hcx = hi_sz * 0.5
        hcy = hi_sz * 0.5
        hr = radius * scale
        hw = max(2, int(round(width * scale)))

        start_ang = -math.pi * 0.5
        span = -math.tau * ratio  # counter-clockwise countdown matching previous arc direction
        steps = max(12, int(64 * ratio))
        pts: list[tuple[float, float]] = [
            (
                hcx + math.cos(start_ang + span * (i / steps)) * hr,
                hcy + math.sin(start_ang + span * (i / steps)) * hr,
            )
            for i in range(steps + 1)
        ]
        col_a = (*color, 255)
        if len(pts) >= 2:
            pygame.draw.lines(hi, col_a, False, pts, width=hw)
        cap_r = max(1, hw // 2)
        pygame.draw.circle(hi, col_a, (int(round(pts[0][0])), int(round(pts[0][1]))), cap_r)
        pygame.draw.circle(hi, col_a, (int(round(pts[-1][0])), int(round(pts[-1][1]))), cap_r)

        arc_1x = pygame.transform.smoothscale(hi, (sz_1x, sz_1x))
        surf.blit(arc_1x, (int(round(cx - sz_1x * 0.5)), int(round(cy - sz_1x * 0.5))))

    def _draw_foods(
        self, surf: pygame.Surface, sim: SnakeSimulation, layout: ArenaLayout, theme: Theme, time_sec: float
    ) -> None:
        ts = layout.tile_size
        for idx, f in enumerate(sim.foods):
            cx, cy = layout.local_center(f.pos)
            # Gentle spawn pop + rhythmic breathing bob (cursed items tremble uneasily)
            is_cursed = f.kind in CURSED_FOOD_KINDS
            spawn_sc = min(1.0, (f.age / 0.22)) ** 0.55 if f.age < 0.22 else 1.0
            bob = math.sin(time_sec * 3.8 + idx * 1.4) * (ts * 0.045)
            wobble_x = math.sin(time_sec * 17.0 + idx * 2.1) * (ts * 0.032) if is_cursed else 0.0
            pulse = 1.0 + 0.055 * math.sin(time_sec * (7.2 if is_cursed else 5.2) + idx * 0.9)

            # Blink softly when expiring soon
            alpha = 255
            if f.lifetime is not None and f.lifetime - f.age < 2.2:
                alpha = int(145 + 110 * (0.5 + 0.5 * math.sin(time_sec * 18.0)))

            # Radial glow halo
            glow = (
                self.sprites.regular_glows.get(f.variant)
                if f.kind == FoodKind.APPLE
                else self.sprites.glows.get(f.kind)
            )
            if glow is not None:
                gsz = int(glow.get_width() * (0.94 + 0.14 * math.sin(time_sec * 4.5 + idx)))
                g_surf = pygame.transform.smoothscale(glow, (gsz, gsz)) if abs(gsz - glow.get_width()) > 4 else glow
                if alpha < 255:
                    g_surf = g_surf.copy()
                    g_surf.set_alpha(int(alpha * 0.7))
                surf.blit(
                    g_surf,
                    (int(cx + wobble_x * 0.4 - g_surf.get_width() // 2), int(cy + bob * 0.5 - g_surf.get_height() // 2)),
                )

            # Countdown ring for timed pickups (specials, rare shrink, cursed, tier3)
            if f.lifetime is not None:
                ratio = f.time_ratio
                rr = ts * 0.54
                if f.kind == FoodKind.GOLDEN or f.kind == FoodKind.APPLE:
                    ring_col = theme.golden_main
                elif f.kind == FoodKind.CHRONO:
                    ring_col = theme.chrono_color
                elif f.kind == FoodKind.SHIELD:
                    ring_col = theme.shield_color
                elif f.kind == FoodKind.SHRINK:
                    ring_col = (82, 242, 198)
                elif f.kind in CURSED_FOOD_KINDS:
                    if f.kind == FoodKind.CURSED:
                        ring_col = (224, 38, 114)
                    elif f.kind == FoodKind.HASTE:
                        ring_col = (248, 86, 98)
                    elif f.kind == FoodKind.INVERT:
                        ring_col = (196, 82, 236)
                    else:
                        ring_col = (168, 76, 224)
                else:
                    ring_col = theme.ghost_tint
                self._draw_smooth_arc(surf, cx, cy, rr, ratio, ring_col, max(2.0, ts / 15.0))

            if f.kind == FoodKind.APPLE:
                spr = self.sprites.regular_foods.get(f.variant)
            elif f.kind == FoodKind.CURSED:
                spr = self.sprites.cursed_foods.get(f.variant)
            else:
                spr = self.sprites.foods.get(f.kind)
            if spr is not None:
                if f.kind in (FoodKind.APPLE, FoodKind.CURSED):
                    tier_scale = 0.90 if f.variant == "tier1" else (1.00 if f.variant == "tier2" else 1.10)
                else:
                    tier_scale = 1.06
                sc = spawn_sc * pulse * tier_scale
                if abs(sc - 1.0) > 0.025:
                    sz = max(4, int(spr.get_width() * sc))
                    draw_spr = pygame.transform.smoothscale(spr, (sz, sz))
                else:
                    draw_spr = spr
                if alpha < 255:
                    draw_spr = draw_spr.copy()
                    draw_spr.set_alpha(alpha)

                # Soft rising shadow-smoke miasma wisps drifting behind & above cursed items
                if is_cursed:
                    if f.kind == FoodKind.HASTE:
                        ember_col = (255, 92, 92)
                    elif f.kind == FoodKind.INVERT:
                        ember_col = (204, 102, 255)
                    elif f.kind == FoodKind.BLOAT:
                        ember_col = (192, 96, 250)
                    else:
                        ember_col = (244, 64, 140)
                    wisp_sz = int(ts * 1.8)
                    wisp_surf = pygame.Surface((wisp_sz, wisp_sz), pygame.SRCALPHA)
                    wcx = wisp_sz * 0.5
                    wcy = wisp_sz * 0.60
                    for k in range(4):
                        phase = (time_sec * (0.38 + 0.06 * k) + idx * 0.37 + k * 0.25) % 1.0
                        rise = phase * ts * 0.72
                        sway_x = math.sin(phase * math.tau * 1.05 + k * 1.9 + idx) * ts * (0.14 + 0.16 * phase)
                        base_x = (k - 1.5) * ts * 0.16
                        px = wcx + base_x + sway_x
                        py = wcy - rise
                        rad = ts * (0.13 + 0.10 * math.sin(phase * math.pi))
                        fade = math.sin(phase * math.pi)
                        smoke_a = int(85 * fade * (alpha / 255.0))
                        if smoke_a > 4:
                            pygame.draw.circle(wisp_surf, (22, 6, 30, int(smoke_a * 0.42)), (int(px), int(py)), max(3, int(rad * 1.48)))
                            pygame.draw.circle(wisp_surf, (22, 6, 30, int(smoke_a * 0.75)), (int(px), int(py)), max(2, int(rad)))
                        if k % 2 == 0:
                            ea = int(175 * (fade ** 1.3) * (alpha / 255.0))
                            if ea > 6:
                                pygame.draw.circle(
                                    wisp_surf,
                                    (*ember_col, ea),
                                    (int(px + math.sin(time_sec * 4.0 + k) * 2.0), int(py - rad * 0.2)),
                                    max(1, int(ts * 0.036)),
                                )
                    surf.blit(wisp_surf, (int(cx + wobble_x - wcx), int(cy + bob - wcy)))

                surf.blit(
                    draw_spr,
                    (int(cx + wobble_x - draw_spr.get_width() // 2), int(cy + bob - draw_spr.get_height() // 2)),
                )

    def _build_interpolated_chains(
        self, sim: SnakeSimulation, layout: ArenaLayout
    ) -> tuple[list[list[tuple[float, float, float]]], tuple[float, float]]:
        """
        Build continuous pixel-space polyline chains with smooth sub-tile head/tail glide.
        Splits cleanly across wrap edges and portals so there are zero cross-screen streaks!
        Returns (chains, head_px_pos) where each node is (px, py, segment_index_float).
        """
        ts = layout.tile_size
        alpha = sim.interp_alpha
        body = list(sim.body)
        if not body:
            return [], (0.0, 0.0)

        # Build sequence of continuous grid-space points (gx, gy, seg_idx)
        # Head interpolates forward from prev_body[0] toward body[0]
        raw_pts: list[tuple[float, float, float, bool]] = []  # (x, y, seg_idx, break_before)

        head_x, head_y = layout.local_center(body[0])
        if sim.prev_body:
            phx, phy = sim.prev_body[0]
            nhx, nhy = body[0]
            dx_dir, dy_dir = sim.direction
            if sim.head_portal_pair is not None:
                entry, exit_p = sim.head_portal_pair
                # Glide into entry portal, simultaneously emerge from exit portal
                ex_in = (entry[0] + 0.5 + dx_dir * (alpha - 1.0) * 0.65) * ts
                ey_in = (entry[1] + 0.5 + dy_dir * (alpha - 1.0) * 0.65) * ts
                ex_out = (exit_p[0] + 0.5 + dx_dir * (alpha - 1.0) * 0.85) * ts
                ey_out = (exit_p[1] + 0.5 + dy_dir * (alpha - 1.0) * 0.85) * ts
                head_x, head_y = ex_out, ey_out
                raw_pts.append((ex_out, ey_out, 0.0, False))
                # We'll insert a break before entry segment below
                portal_entry_pt = (ex_in, ey_in)
            elif sim.head_wrapped:
                # Emerge smoothly on the wrapped side
                ex_out = (nhx + 0.5 - dx_dir * (1.0 - alpha)) * ts
                ey_out = (nhy + 0.5 - dy_dir * (1.0 - alpha)) * ts
                # Retracting ghost tip on old side
                ex_in = (phx + 0.5 + dx_dir * alpha) * ts
                ey_in = (phy + 0.5 + dy_dir * alpha) * ts
                head_x, head_y = ex_out, ey_out
                raw_pts.append((ex_out, ey_out, 0.0, False))
                portal_entry_pt = (ex_in, ey_in)
            else:
                portal_entry_pt = None
                hx = (phx + (nhx - phx) * alpha + 0.5) * ts
                hy = (phy + (nhy - phy) * alpha + 0.5) * ts
                head_x, head_y = hx, hy
                raw_pts.append((hx, hy, 0.0, False))
        else:
            portal_entry_pt = None
            raw_pts.append((head_x, head_y, 0.0, False))

        def _wrap_bridge(prev_t: GridPos, cur_t: GridPos) -> tuple[tuple[float, float], tuple[float, float]] | None:
            """If (prev_t -> cur_t) crosses a wrap edge, return (out_pt_for_prev, in_pt_for_cur)
            extending slightly past the arena bounds so the border slices the body flat with no cap."""
            if not sim.wraps:
                return None
            dx = cur_t[0] - prev_t[0]
            dy = cur_t[1] - prev_t[1]
            px, py = layout.local_center(prev_t)
            cx_, cy_ = layout.local_center(cur_t)
            if abs(dx) > 1 and dy == 0:
                # Exiting left (-1) if prev is at x=0 and cur is at cols-1, else exiting right (+1)
                sgn_x = -1.0 if dx > 1 else 1.0
                return ((px + sgn_x * ts * 1.15, py), (cx_ - sgn_x * ts * 1.15, cy_))
            if abs(dy) > 1 and dx == 0:
                sgn_y = -1.0 if dy > 1 else 1.0
                return ((px, py + sgn_y * ts * 1.15), (cx_, cy_ - sgn_y * ts * 1.15))
            return None

        # Interior body corners stay locked cleanly at tile centers
        if portal_entry_pt is not None and sim.prev_body:
            raw_pts.append((portal_entry_pt[0], portal_entry_pt[1], 0.45, True))
            start_i = 0
            source = sim.prev_body
            # If didn't grow, tail retracts smoothly
            limit = len(source) if sim.grew_last_tick else len(source) - 1
            for i in range(start_i, max(0, limit)):
                cx, cy = layout.local_center(source[i])
                prev_tile = source[i - 1] if i > 0 else None
                br = False
                if prev_tile is not None and (
                    abs(source[i][0] - prev_tile[0]) > 1 or abs(source[i][1] - prev_tile[1]) > 1
                ):
                    br = True
                    bridge = _wrap_bridge(prev_tile, source[i])
                    if bridge is not None:
                        (out_x, out_y), (in_x, in_y) = bridge
                        raw_pts.append((out_x, out_y, float(i) - (1.0 - alpha), False))
                        raw_pts.append((in_x, in_y, float(i + 1) - (1.0 - alpha), True))
                        br = False
                raw_pts.append((cx, cy, float(i + 1) - (1.0 - alpha), br))
            if not sim.grew_last_tick and len(source) >= 2:
                self._append_interpolated_tail(raw_pts, source, alpha, ts)
        else:
            # Standard frame (head already placed at interpolated pos)
            for i in range(1, len(body)):
                if i == len(body) - 1 and not sim.grew_last_tick and len(sim.prev_body) >= 2:
                    # Smoothly interpolate tail tip toward body[-2] (previous tail -> new tail)
                    pt = sim.prev_body[-1]
                    nt = body[-1]
                    cx, cy = layout.local_center(body[i])
                    prev_tile = body[i - 1]
                    br = abs(nt[0] - prev_tile[0]) > 1 or abs(nt[1] - prev_tile[1]) > 1
                    if br:
                        bridge = _wrap_bridge(prev_tile, nt)
                        if bridge is not None:
                            (out_x, out_y), (in_x, in_y) = bridge
                            raw_pts.append((out_x, out_y, float(i - 0.5), False))
                            raw_pts.append((in_x, in_y, float(i - 0.5), True))
                            br = False
                    if abs(pt[0] - nt[0]) <= 1 and abs(pt[1] - nt[1]) <= 1:
                        tx = (pt[0] + (nt[0] - pt[0]) * alpha + 0.5) * ts
                        ty = (pt[1] + (nt[1] - pt[1]) * alpha + 0.5) * ts
                        if not br:
                            raw_pts.append((cx, cy, float(i), False))
                        raw_pts.append((tx, ty, float(i + 1) - alpha, br))
                    else:
                        # Tail is crossing a wrap edge or portal, clip cleanly!
                        raw_pts.append((cx, cy, float(i), br))
                        dx = nt[0] - pt[0]
                        dy = nt[1] - pt[1]
                        if abs(dx) > 1 or abs(dy) > 1:
                            # Wrap step direction
                            wdx = -1 if dx > 1 else (1 if dx < -1 else 0)
                            wdy = -1 if dy > 1 else (1 if dy < -1 else 0)
                            if sim.tail_portal_pair is None:
                                tx_old = (pt[0] + 0.5 + wdx * alpha) * ts
                                ty_old = (pt[1] + 0.5 + wdy * alpha) * ts
                                raw_pts.append((tx_old, ty_old, float(i + 1), True))
                else:
                    cx, cy = layout.local_center(body[i])
                    prev_tile = body[i - 1]
                    br = abs(body[i][0] - prev_tile[0]) > 1 or abs(body[i][1] - prev_tile[1]) > 1
                    if br:
                        bridge = _wrap_bridge(prev_tile, body[i])
                        if bridge is not None:
                            (out_x, out_y), (in_x, in_y) = bridge
                            raw_pts.append((out_x, out_y, float(i - 0.5), False))
                            raw_pts.append((in_x, in_y, float(i - 0.5), True))
                            br = False
                    raw_pts.append((cx, cy, float(i), br))

        # Split into continuous chains
        chains: list[list[tuple[float, float, float]]] = []
        current: list[tuple[float, float, float]] = []
        for x, y, sidx, br in raw_pts:
            if br and current:
                chains.append(current)
                current = []
            current.append((x, y, sidx))
        if current:
            chains.append(current)
        return chains, (head_x, head_y)

    def _append_interpolated_tail(
        self,
        raw_pts: list[tuple[float, float, float, bool]],
        source: list[GridPos],
        alpha: float,
        ts: int,
    ) -> None:
        pt = source[-1]
        nt = source[-2]
        if abs(pt[0] - nt[0]) <= 1 and abs(pt[1] - nt[1]) <= 1:
            tx = (pt[0] + (nt[0] - pt[0]) * alpha + 0.5) * ts
            ty = (pt[1] + (nt[1] - pt[1]) * alpha + 0.5) * ts
            raw_pts.append((tx, ty, float(len(source) - 1 + alpha), False))

    def _segment_radius(
        self, seg_idx: float, total_len: int, ts: int, sim: SnakeSimulation
    ) -> float:
        t = seg_idx / max(1.0, float(total_len - 1))
        # Taper gently from full rounded torso near head down to sleek rounded tail
        base_r = ts * (0.415 - 0.165 * (t ** 1.35))
        # Subtle breathing sway & traveling swallow bulge!
        bulge = 0.0
        for w in sim.swallow_waves:
            d = abs(seg_idx - w.dist)
            if d < 1.6:
                bulge += math.cos((d / 1.6) * (math.pi / 2.0)) * w.strength
        return base_r + bulge * (ts * 0.115)

    def _draw_snake(
        self,
        surf: pygame.Surface,
        sim: SnakeSimulation,
        layout: ArenaLayout,
        theme: Theme,
        eat_punch: float,
        time_sec: float,
    ) -> None:
        ts = layout.tile_size
        chains, (hx, hy) = self._build_interpolated_chains(sim, layout)
        if not chains:
            return

        # Smooth each chain independently with local quadratic Bezier fillets
        # so bends never snap across ticks and wrap/portal splits stay crisp.
        fillet_r = ts * 0.36
        step_px = max(1.4, ts * 0.065)
        smooth_chains: list[list[tuple[float, float]]] = []
        chain_cum: list[list[float]] = []
        chain_offsets: list[float] = []
        running_dist = 0.0

        for raw_ch in chains:
            filleted = _fillet_chain(raw_ch, fillet_r=fillet_r, bezier_steps=8)
            xy_ch = [(p[0], p[1]) for p in filleted]
            cum = [0.0]
            for i in range(1, len(xy_ch)):
                cum.append(cum[-1] + math.hypot(xy_ch[i][0] - xy_ch[i - 1][0], xy_ch[i][1] - xy_ch[i - 1][1]))
            smooth_chains.append(xy_ch)
            chain_cum.append(cum)
            chain_offsets.append(running_dist)
            running_dist += cum[-1]

        # Compute sidx STRICTLY from cumulative pixel arc length / tile_size.
        # This guarantees 100% continuity across tick rollovers (alpha 0.99 -> 0.00):
        # zero full-body width, color, fade, or bulge jumping!
        total_arc_tiles = max(1.0, running_dist / ts)
        samples: list[tuple[float, float, float]] = []
        for ch_idx, xy_ch in enumerate(smooth_chains):
            cum = chain_cum[ch_idx]
            offset = chain_offsets[ch_idx]
            if len(xy_ch) == 1:
                samples.append((xy_ch[0][0], xy_ch[0][1], offset / ts))
                continue
            for i in range(len(xy_ch) - 1):
                x0, y0 = xy_ch[i]
                x1, y1 = xy_ch[i + 1]
                d0 = offset + cum[i]
                d1 = offset + cum[i + 1]
                seg_d = d1 - d0
                if seg_d < 0.35:
                    continue
                n = max(1, int(math.ceil(seg_d / step_px)))
                for k in range(n):
                    f = k / n
                    samples.append((x0 + (x1 - x0) * f, y0 + (y1 - y0) * f, (d0 + seg_d * f) / ts))
            samples.append((xy_ch[-1][0], xy_ch[-1][1], (offset + cum[-1]) / ts))

        if not samples:
            return

        total_len = max(2.0, total_arc_tiles + 1.0)

        # Compute tight bounding box around the snake (+ head, tongue, shadow, shield)
        ss = 2  # 2x supersampling for silky anti-aliased body, outline, markings, head & eyes
        aw, ah = surf.get_size()
        pad = int(ts * 1.15)
        min_x = min(s[0] for s in samples)
        max_x = max(s[0] for s in samples)
        min_y = min(s[1] for s in samples)
        max_y = max(s[1] for s in samples)
        bx0 = max(0, int(math.floor(min_x - pad)))
        by0 = max(0, int(math.floor(min_y - pad)))
        bx1 = min(aw, int(math.ceil(max_x + pad)))
        by1 = min(ah, int(math.ceil(max_y + pad)))
        bw = max(2, bx1 - bx0)
        bh = max(2, by1 - by0)
        hi_w, hi_h = bw * ss, bh * ss

        def to_hi(x: float, y: float) -> tuple[float, float]:
            return ((x - bx0) * ss, (y - by0) * ss)

        def sub_view(layer: pygame.Surface) -> pygame.Surface:
            return layer.subsurface((0, 0, hi_w, hi_h))

        # Soft ground glow for Cyber / Obsidian
        if theme.add_glow_pass and self.sprites.head_glow is not None:
            hg = self.sprites.head_glow
            surf.blit(hg, (int(hx - hg.get_width() // 2), int(hy - hg.get_height() // 2)))

        # Pass 1: Smooth 2x supersampled drop shadow (no sample skipping = zero shimmer)
        shadow_off = ts * 0.125
        shadow_hi = sub_view(self._get_snake_layer("shadow_hi", hi_w, hi_h))
        shadow_rgb = theme.snake_shadow[:3]
        shadow_alpha = theme.snake_shadow[3]
        for sx, sy, sidx in samples:
            r = self._segment_radius(sidx, total_len, ts, sim)
            cx, cy = to_hi(sx + 1.0, sy + shadow_off)
            pygame.draw.circle(shadow_hi, shadow_rgb, (cx, cy), (r + 1.6) * ss)
        shadow_1x = pygame.transform.smoothscale(shadow_hi, (bw, bh))
        shadow_1x.set_alpha(shadow_alpha)
        surf.blit(shadow_1x, (bx0, by0))

        # Main 2x supersampled snake layer
        body_hi = sub_view(self._get_snake_layer("body_hi", hi_w, hi_h))
        ghost_active = sim.ghost_timer > 0

        # Pass 2: Crisp smooth outer contour outline
        outline_w = max(1.8, ts * 0.082)
        for sx, sy, sidx in samples:
            r = self._segment_radius(sidx, total_len, ts, sim)
            cx, cy = to_hi(sx, sy)
            pygame.draw.circle(body_hi, theme.snake_outline, (cx, cy), (r + outline_w) * ss)

        # Pass 3: Smooth gradient body fill (back to front so head side overlaps cleanly)
        for sx, sy, sidx in reversed(samples):
            t = min(1.0, max(0.0, sidx / max(1.0, total_arc_tiles)))
            col = _lerp_color(theme.snake_body_start, theme.snake_body_end, t)
            if ghost_active:
                col = _lerp_color(col, theme.ghost_tint, 0.55)
            elif sim.chrono_timer > 0:
                col = _lerp_color(col, theme.chrono_color, 0.25)
            r = self._segment_radius(sidx, total_len, ts, sim)
            cx, cy = to_hi(sx, sy)
            pygame.draw.circle(body_hi, col, (cx, cy), r * ss)

        # Pass 4: Flicker-free dorsal markings locked smoothly to arc distance from head
        # Drawn solid onto a scratch layer and composited with a single soft alpha pass.
        mark_hi = sub_view(self._get_snake_layer("mark_hi", hi_w, hi_h))
        spacing = ts * 1.45
        mark_alpha = 88 if theme.snake_pattern == "scales" else (120 if theme.snake_pattern == "circuit" else 100)
        mark_col = theme.snake_highlight if theme.snake_pattern == "circuit" else theme.snake_stripe
        for ch_idx, xy_ch in enumerate(smooth_chains):
            if len(xy_ch) < 2:
                continue
            cum = chain_cum[ch_idx]
            offset = chain_offsets[ch_idx]
            ch_total = cum[-1]
            # Place spots strictly at multiples of spacing along global arc distance from head
            first_k = max(1, int(math.ceil((offset + 0.01) / spacing)))
            d_global = first_k * spacing
            while d_global - offset < ch_total - ts * 0.45:
                local_d = d_global - offset
                ms = d_global / ts
                if 0.72 < ms < total_arc_tiles - 0.35:
                    # Interpolate position along xy_ch at local_d
                    lo, hi = 0, len(cum) - 1
                    while lo + 1 < hi:
                        mid = (lo + hi) // 2
                        if cum[mid] <= local_d:
                            lo = mid
                        else:
                            hi = mid
                    span = cum[hi] - cum[lo]
                    f = (local_d - cum[lo]) / span if span > 1e-6 else 0.0
                    mx = xy_ch[lo][0] + (xy_ch[hi][0] - xy_ch[lo][0]) * f
                    my = xy_ch[lo][1] + (xy_ch[hi][1] - xy_ch[lo][1]) * f
                    fade_in = min(1.0, (ms - 0.72) / 0.65)
                    fade_out = min(1.0, (total_arc_tiles - 0.35 - ms) / 0.85)
                    fade = max(0.0, min(fade_in, fade_out))
                    r = self._segment_radius(ms, total_len, ts, sim) * fade
                    cx, cy = to_hi(mx, my)
                    if r > 1.5:
                        mul = 0.42 if theme.snake_pattern == "scales" else (0.22 if theme.snake_pattern == "circuit" else 0.48)
                        pygame.draw.circle(mark_hi, mark_col, (cx, cy), r * mul * ss)
                d_global += spacing
        mark_hi.set_alpha(mark_alpha)
        body_hi.blit(mark_hi, (0, 0))

        # Pass 5: Single-alpha continuous glossy dorsal sheen ribbon (no blotches or stipple!)
        sheen_hi = sub_view(self._get_snake_layer("sheen_hi", hi_w, hi_h))
        hi_off = -ts * 0.105
        prev_pt: tuple[float, float, float] | None = None
        for sx, sy, sidx in samples:
            if sidx > total_arc_tiles - 0.35:
                prev_pt = None
                continue
            fade_tail = min(1.0, max(0.0, (total_arc_tiles - 0.35 - sidx) / 1.1))
            r = self._segment_radius(sidx, total_len, ts, sim) * 0.24 * fade_tail
            if r < 0.75:
                prev_pt = None
                continue
            cx, cy = to_hi(sx, sy + hi_off)
            rad_hi = r * ss
            pygame.draw.circle(sheen_hi, theme.snake_highlight, (cx, cy), rad_hi)
            if prev_pt is not None and math.hypot(cx - prev_pt[0], cy - prev_pt[1]) < ts * ss * 0.8:
                pygame.draw.line(
                    sheen_hi,
                    theme.snake_highlight,
                    (prev_pt[0], prev_pt[1]),
                    (cx, cy),
                    max(1, int(round(rad_hi * 2.0))),
                )
            prev_pt = (cx, cy, rad_hi)
        sheen_hi.set_alpha(58)
        body_hi.blit(sheen_hi, (0, 0))

        # Pass 6: Expressive sculpted head drawn at 2x supersampling
        self._draw_head(body_hi, sim, (hx - bx0) * ss, (hy - by0) * ss, layout, theme, eat_punch, time_sec, scale=ss)

        # Downsample 2x -> 1x with smooth filtering for silky anti-aliased edges!
        body_1x = pygame.transform.smoothscale(body_hi, (bw, bh))
        if ghost_active:
            blink = 165 + int(45 * math.sin(time_sec * 12.0)) if sim.ghost_timer < 1.6 else 190
            body_1x.set_alpha(blink)
        surf.blit(body_1x, (bx0, by0))

        # Active shield shimmer ring around head (also 2x supersampled)
        if sim.has_shield:
            sr = ts * (0.62 + 0.06 * math.sin(time_sec * 7.0))
            sz_1x = int(math.ceil(sr * 2 + 12))
            sh_hi = self._get_snake_layer("shield_hi", sz_1x * ss, sz_1x * ss).subsurface(
                (0, 0, sz_1x * ss, sz_1x * ss)
            )
            sc = sz_1x * ss * 0.5
            pygame.draw.circle(sh_hi, (*theme.shield_color, 52), (sc, sc), sr * ss)
            pygame.draw.circle(sh_hi, (*theme.shield_color, 215), (sc, sc), sr * ss, width=2 * ss)
            sh_1x = pygame.transform.smoothscale(sh_hi, (sz_1x, sz_1x))
            surf.blit(sh_1x, (int(hx - sz_1x * 0.5), int(hy - sz_1x * 0.5)))

    def _draw_head(
        self,
        surf: pygame.Surface,
        sim: SnakeSimulation,
        hx: float,
        hy: float,
        layout: ArenaLayout,
        theme: Theme,
        eat_punch: float,
        time_sec: float,
        scale: int = 1,
    ) -> None:
        ts = layout.tile_size * scale
        dx, dy = sim.direction
        angle = math.atan2(dy, dx)
        px, py = -dy, dx  # Perpendicular unit vector

        punch_sc = 1.0 + 0.20 * eat_punch
        head_r = ts * 0.445 * punch_sc
        snout_x = hx + dx * head_r * 0.34
        snout_y = hy + dy * head_r * 0.34

        # Flicking forked crimson tongue (only while alive!)
        if sim.alive:
            cycle = (time_sec * 1.15) % 2.8
            near_food = False
            nf = sim.nearest_food_pos()
            if nf is not None:
                f_dist = abs(nf[0] - sim.head[0]) + abs(nf[1] - sim.head[1])
                near_food = f_dist <= 4
            flick_active = (cycle < 0.34) or (near_food and (time_sec * 2.2) % 1.4 < 0.42)
            if flick_active:
                ext_phase = math.sin(time_sec * 26.0) * 0.5 + 0.5
                t_len = head_r * (0.58 + 0.48 * ext_phase)
                tx0 = snout_x + dx * head_r * 0.55
                ty0 = snout_y + dy * head_r * 0.55
                tx1 = tx0 + dx * t_len
                ty1 = ty0 + dy * t_len
                w = max(2, int(ts / 14))
                pygame.draw.line(surf, theme.tongue, (tx0, ty0), (tx1, ty1), w)
                fork = head_r * 0.28
                for sgn in (-1, 1):
                    fa = angle + sgn * 0.55
                    pygame.draw.line(
                        surf,
                        theme.tongue,
                        (tx1, ty1),
                        (tx1 + math.cos(fa) * fork, ty1 + math.sin(fa) * fork),
                        max(1, w - scale),
                    )

        # Head outline & fill
        outline_w = max(1.8 * scale, ts * 0.082)
        head_col = theme.snake_head
        if sim.ghost_timer > 0:
            head_col = _lerp_color(head_col, theme.ghost_tint, 0.55)
        elif sim.coyote_active:
            head_col = _lerp_color(head_col, theme.ui_danger, 0.35)

        pygame.draw.circle(surf, theme.snake_outline, (hx, hy), head_r + outline_w)
        pygame.draw.circle(surf, theme.snake_outline, (snout_x, snout_y), head_r * 0.84 + outline_w)
        pygame.draw.circle(surf, head_col, (hx, hy), head_r)
        pygame.draw.circle(surf, head_col, (snout_x, snout_y), head_r * 0.84)

        # Soft translucent crown highlight (never competes with the eyes!)
        cw = max(2, int(head_r * 2))
        crown = pygame.Surface((cw, cw), pygame.SRCALPHA)
        pygame.draw.ellipse(
            crown,
            (*theme.snake_highlight, 82),
            (head_r * 0.45, head_r * 0.35, head_r * 1.1, head_r * 0.52),
        )
        surf.blit(crown, (hx - head_r, hy - head_r))

        # Tiny cute nostrils near snout
        n_dist = head_r * 0.60
        n_sep = head_r * 0.25
        for sgn in (-1, 1):
            nx = snout_x + dx * n_dist * 0.72 + px * n_sep * sgn
            ny = snout_y + dy * n_dist * 0.72 + py * n_sep * sgn
            pygame.draw.circle(surf, theme.snake_outline, (nx, ny), max(1.2 * scale, ts * 0.044))

        # Expressive tracking eyes! Positioned wide on the brow for maximum charm
        eye_fwd = -head_r * 0.04
        eye_sep = head_r * 0.58
        eye_r = max(4.0 * scale, ts * 0.145 * (1.0 + 0.10 * eat_punch))

        # Compute pupil gaze direction toward nearest food
        gaze_x, gaze_y = float(dx), float(dy)
        nf = sim.nearest_food_pos()
        if nf is not None and sim.alive:
            fx_l, fy_l = layout.local_center(nf)
            # Note: hx, hy are in local scaled coords inside body_hi; compute vector using world tile pos
            fx_w, fy_w = fx_l, fy_l
            cur_hx = (sim.head[0] + 0.5) * layout.tile_size
            cur_hy = (sim.head[1] + 0.5) * layout.tile_size
            gx, gy = fx_w - cur_hx, fy_w - cur_hy
            gd = math.hypot(gx, gy)
            if gd > 1.0:
                gaze_x, gaze_y = gx / gd, gy / gd

        blinking = sim.alive and ((time_sec % 4.6) > 4.46)
        for sgn in (-1, 1):
            ex = hx + dx * eye_fwd + px * eye_sep * sgn
            ey = hy + dy * eye_fwd + py * eye_sep * sgn
            if not sim.alive:
                # Classic funny dizzy X eyes on crash!
                xr = max(3.0 * scale, eye_r * 0.8)
                pygame.draw.circle(surf, theme.eye_white, (ex, ey), eye_r)
                pygame.draw.circle(surf, theme.snake_outline, (ex, ey), eye_r, width=max(1, scale))
                lw = max(2, 2 * scale)
                pygame.draw.line(surf, theme.eye_pupil, (ex - xr * 0.6, ey - xr * 0.6), (ex + xr * 0.6, ey + xr * 0.6), lw)
                pygame.draw.line(surf, theme.eye_pupil, (ex + xr * 0.6, ey - xr * 0.6), (ex - xr * 0.6, ey + xr * 0.6), lw)
            elif blinking:
                pygame.draw.line(
                    surf,
                    theme.snake_outline,
                    (ex - px * eye_r * 0.85, ey - py * eye_r * 0.85),
                    (ex + px * eye_r * 0.85, ey + py * eye_r * 0.85),
                    max(2, 2 * scale),
                )
            else:
                pygame.draw.circle(surf, theme.snake_outline, (ex, ey), eye_r + 1.15 * scale)
                pygame.draw.circle(surf, theme.eye_white, (ex, ey), eye_r)
                p_r = max(2.0 * scale, eye_r * 0.56)
                p_shift = eye_r * 0.34
                pup_x = ex + gaze_x * p_shift
                pup_y = ey + gaze_y * p_shift
                pygame.draw.circle(surf, theme.eye_pupil, (pup_x, pup_y), p_r)
                # Catchlight glint
                pygame.draw.circle(
                    surf, (255, 255, 255), (pup_x - p_r * 0.35, pup_y - p_r * 0.35), max(1.0 * scale, p_r * 0.34)
                )

    def _draw_hud(
        self,
        screen: pygame.Surface,
        sim: SnakeSimulation,
        ui_mode: GameMode,
        ui_speed: str,
        ui_scores: dict[str, int],
        theme: Theme,
        state: AppState,
        sound_enabled: bool,
        show_grid: bool,
        mouse_pos: tuple[int, int],
        time_sec: float,
        layout: ArenaLayout,
    ) -> None:
        left_x = layout.x
        right_x = layout.x + layout.w
        cy = HUD_HEIGHT // 2 + 2

        if state != AppState.MENU:
            hud_score = sim.score
            hud_best = sim.current_best
            hud_new_best = sim.new_best

            # Score pill
            score_box = pygame.Rect(left_x, cy - 26, 148, 52)
            _draw_rounded_rect_alpha(screen, score_box, theme.ui_panel, radius=14, border_color=theme.ui_panel_border)
            lbl = self.font_hud_label.render("SCORE", True, theme.ui_text_dim)
            val = self.font_hud_val.render(f"{hud_score}", True, theme.ui_text)
            screen.blit(lbl, (score_box.x + 14, score_box.y + 6))
            screen.blit(val, (score_box.x + 14, score_box.y + 19))

            # Best pill
            best_box = pygame.Rect(score_box.right + 10, cy - 26, 142, 52)
            best_border = (*theme.ui_gold, 175) if hud_new_best else theme.ui_panel_border
            _draw_rounded_rect_alpha(screen, best_box, theme.ui_panel, radius=14, border_color=best_border)
            blbl = self.font_hud_label.render("BEST" if not hud_new_best else "NEW BEST!", True, theme.ui_gold if hud_new_best else theme.ui_text_dim)
            bval = self.font_hud_val.render(f"{hud_best}", True, theme.ui_gold)
            screen.blit(blbl, (best_box.x + 14, best_box.y + 6))
            screen.blit(bval, (best_box.x + 14, best_box.y + 19))

            cursor_x = best_box.right + 12
        else:
            cursor_x = left_x
        if sim.combo > 1 and state == AppState.PLAYING:
            c_box = pygame.Rect(cursor_x, cy - 22, 92, 44)
            _draw_rounded_rect_alpha(screen, c_box, theme.ui_accent_soft, radius=12, border_color=(*theme.ui_accent, 180))
            ctxt = self.font_pill.render(f"x{sim.combo} COMBO", True, theme.ui_accent)
            screen.blit(ctxt, ctxt.get_rect(center=(c_box.centerx, c_box.centery - 4)))
            # Shrinking timer bar
            bar_w = int((c_box.width - 20) * sim.combo_ratio)
            pygame.draw.rect(screen, theme.ui_accent, (c_box.x + 10, c_box.bottom - 9, bar_w, 3), border_radius=2)
            cursor_x = c_box.right + 10

        # Active power-up badges
        if state in (AppState.PLAYING, AppState.PAUSED):
            if sim.has_shield:
                cursor_x = self._draw_status_badge(screen, cursor_x, cy, "SHIELD", 1.0, theme.shield_color, theme)
            if sim.chrono_timer > 0:
                cursor_x = self._draw_status_badge(
                    screen, cursor_x, cy, "SLOW", sim.chrono_timer / CHRONO_DURATION_SEC, theme.chrono_color, theme
                )
            if sim.haste_timer > 0:
                cursor_x = self._draw_status_badge(
                    screen, cursor_x, cy, "HASTE", sim.haste_timer / HASTE_DURATION_SEC, (255, 92, 116), theme
                )
            if sim.ghost_timer > 0:
                cursor_x = self._draw_status_badge(
                    screen, cursor_x, cy, "PHASE", sim.ghost_timer / GHOST_DURATION_SEC, theme.ghost_tint, theme
                )
            if sim.invert_timer > 0:
                cursor_x = self._draw_status_badge(
                    screen, cursor_x, cy, "INVERT", sim.invert_timer / INVERT_DURATION_SEC, (212, 102, 255), theme
                )

        # Right-side compact interactive icon/label buttons
        btn_items: list[tuple[str, str]] = [
            ("grid", "GRID"),
            ("sound", "SFX ON" if sound_enabled else "MUTED"),
        ]
        if state != AppState.MENU:
            btn_items.insert(0, ("theme", f"{theme.name}"))
        if state in (AppState.PLAYING, AppState.PAUSED):
            btn_items.append(("pause", "PLAY" if state == AppState.PAUSED else "PAUSE"))

        rx = right_x
        if state == AppState.MENU:
            # Quiet arcade text controls in top-right (matching DM Sans meta weight)
            for idx, (action, label) in enumerate(reversed(btn_items)):
                is_active = (action == "grid" and show_grid) or (action == "sound" and sound_enabled)
                col = theme.ui_text if is_active else theme.ui_text_dim
                pretty_lbl = "Grid" if action == "grid" else ("Sound On" if sound_enabled else "Muted")
                txt = self.font_menu_meta.render(pretty_lbl, True, col)
                bw = txt.get_width() + 4
                rect = pygame.Rect(rx - bw - 8, cy - 16, bw + 16, 32)
                hov = rect.collidepoint(mouse_pos)
                if hov:
                    txt = self.font_menu_meta.render(pretty_lbl, True, theme.ui_accent)
                screen.blit(txt, (rect.x + 8, rect.centery - txt.get_height() // 2))
                self.buttons.append(ButtonRect(action=action, rect=rect))
                rx = rect.left - 14
                if idx < len(btn_items) - 1:
                    sep_x = rx + 7
                    pygame.draw.line(
                        screen,
                        _lerp_color(theme.bg_outer, theme.ui_text_dim, 0.35),
                        (sep_x, cy - 6),
                        (sep_x, cy + 6),
                        1,
                    )
        else:
            for action, label in reversed(btn_items):
                txt = self.font_small.render(label, True, theme.ui_text if action != "grid" or show_grid else theme.ui_text_dim)
                bw = max(68, txt.get_width() + 26)
                rect = pygame.Rect(rx - bw, cy - 18, bw, 36)
                hovered = rect.collidepoint(mouse_pos)
                active = (action == "grid" and show_grid) or (action == "sound" and sound_enabled)
                fill = theme.ui_pill_hover if hovered else theme.ui_pill_bg
                bcol = (*theme.ui_accent, 170) if active and action == "grid" else theme.ui_panel_border
                _draw_rounded_rect_alpha(screen, rect, fill, radius=10, border_color=bcol)
                if action == "theme":
                    pygame.draw.circle(screen, theme.ui_accent, (rect.x + 12, rect.centery), 5)
                    screen.blit(txt, (rect.x + 22, rect.centery - txt.get_height() // 2))
                else:
                    screen.blit(txt, txt.get_rect(center=rect.center))
                self.buttons.append(ButtonRect(action=action, rect=rect))
                rx = rect.left - 8

        # Subtle mode tag next to buttons
        if state in (AppState.PLAYING, AppState.PAUSED):
            mode_label = next((m.short for m in MODES if m.id == sim.mode), sim.mode.value.upper())
            mtxt = self.font_hud_label.render(f"{mode_label} • {sim.speed_preset.upper()}", True, theme.ui_text_dim)
            if rx - mtxt.get_width() - 12 > cursor_x:
                screen.blit(mtxt, (rx - mtxt.get_width() - 10, cy - mtxt.get_height() // 2))

    def _draw_status_badge(
        self,
        screen: pygame.Surface,
        x: int,
        cy: int,
        label: str,
        ratio: float,
        color: Color,
        theme: Theme,
    ) -> int:
        rect = pygame.Rect(x, cy - 18, 78, 36)
        _draw_rounded_rect_alpha(screen, rect, theme.ui_panel, radius=10, border_color=(*color, 185))
        txt = self.font_hud_label.render(label, True, color)
        screen.blit(txt, txt.get_rect(center=(rect.centerx, rect.centery - 3)))
        bar_w = int((rect.width - 18) * max(0.0, min(1.0, ratio)))
        pygame.draw.rect(screen, color, (rect.x + 9, rect.bottom - 8, bar_w, 3), border_radius=2)
        return rect.right + 8

    def _draw_menu_overlay(
        self,
        screen: pygame.Surface,
        ui_mode: GameMode,
        ui_speed: str,
        ui_scores: dict[str, int],
        theme: Theme,
        mouse_pos: tuple[int, int],
        time_sec: float,
        win_w: int,
        win_h: int,
        layout: ArenaLayout,
        mode_scroll: int = 0,
    ) -> None:
        # Directional left-to-right gradient scrim: crisp typography on the left,
        # completely open live arena and snake running unobstructed on the right!
        scrim = self.sprites.menu_scrim
        if scrim is not None and scrim.get_size() == (win_w, win_h):
            screen.blit(scrim, (0, 0))

        # Anchor column cleanly inside the left side of the arena
        col_x = max(56, layout.x + 42)
        col_w = min(332, max(260, int(layout.w * 0.36)))
        total_h = 510
        top_y = max(HUD_HEIGHT + 24, layout.y + (layout.h - total_h) // 2 - 12)

        # 1. Fully alive 2x supersampled snake-themed wordmark logo:
        # breathing body wave, arc-length FK curling tail, bobbing/blinking head & flicking tongue
        logo = self.sprites.get_title_logo(theme, self.display_font_path)
        logo_x = col_x - 12
        logo_y = top_y - 12
        tongue_x, tongue_y = render_animated_title_logo(
            screen, logo_x, logo_y, logo, theme, time_sec, self._get_snake_layer
        )

        # Live subtle flicking crimson forked tongue anchored to bobbing snout
        cycle = (time_sec * 1.1) % 3.2
        if cycle < 0.42:
            ext = 9.0 + 6.5 * (math.sin(time_sec * 28.0) * 0.5 + 0.5)
            tw_1, th_1 = 28, 18
            t_hi = self._get_snake_layer("logo_tongue", tw_1 * 2, th_1 * 2).subsurface((0, 0, tw_1 * 2, th_1 * 2))
            p0 = (2.0, th_1)
            tip = (2.0 + ext * 2.0, th_1 - 2.4)
            pygame.draw.line(t_hi, theme.tongue, p0, tip, 4)
            pygame.draw.line(t_hi, theme.tongue, tip, (tip[0] + 10.0, tip[1] - 7.5), 3)
            pygame.draw.line(t_hi, theme.tongue, tip, (tip[0] + 10.0, tip[1] + 6.0), 3)
            t_1x = pygame.transform.smoothscale(t_hi, (tw_1, th_1))
            screen.blit(t_1x, (int(tongue_x - 1), int(tongue_y - th_1 * 0.5)))

        # Shared subtle hairline helper for lower divider
        hairline_col = (*theme.ui_text_dim, 68)
        hl_s = pygame.Surface((col_w, 1), pygame.SRCALPHA)
        hl_s.fill(hairline_col)

        # 2. Scrollable tactile arcade mode list (alphabetical, Fredoka One)
        visible_count = min(5, len(MODES))
        max_scroll = max(0, len(MODES) - visible_count)
        mode_scroll = max(0, min(max_scroll, mode_scroll))
        header_y = logo_y + logo.height + 6
        row_w = min(318, max(258, int(layout.w * 0.34)))
        if max_scroll > 0:
            first_n = mode_scroll + 1
            last_n = mode_scroll + visible_count
            hdr_l = self.font_hud_label.render("MODES", True, _lerp_color(theme.bg_outer, theme.ui_text_dim, 0.72))
            screen.blit(hdr_l, (col_x, header_y))
            hdr_r = self.font_hud_label.render(
                f"{first_n}–{last_n} OF {len(MODES)}",
                True,
                _lerp_color(theme.bg_outer, theme.ui_accent, 0.85),
            )
            screen.blit(hdr_r, (col_x - 8 + row_w - hdr_r.get_width(), header_y))

        list_top_y = header_y + (20 if max_scroll > 0 else 8)
        list_h = 52 + max(0, visible_count - 1) * 36
        row_y = list_top_y
        visible_modes = MODES[mode_scroll : mode_scroll + visible_count]

        for info in visible_modes:
            selected = ui_mode == info.id
            row_h = 52 if selected else 34
            rect = pygame.Rect(col_x - 8, row_y, row_w, row_h)
            hovered = rect.collidepoint(mouse_pos)
            best_val = ui_scores.get(info.id.value, 0)

            indent = 16 if selected else (6 if hovered else 0)
            label_y = rect.y + 4 if selected else rect.centery - 15

            if selected:
                # Crisp rounded chevron indicator right before active mode
                chev = self._chevron_icon(14, theme.ui_accent)
                screen.blit(chev, (col_x - 6, label_y + 8))
                # Soft dark drop shadow matching logo style
                name_sh = self.font_menu_item_active.render(info.label, True, (6, 10, 8))
                name_sh.set_alpha(190)
                name_s = self.font_menu_item_active.render(info.label, True, theme.ui_text)
                screen.blit(name_sh, (col_x + indent + 2, label_y + 2))
                screen.blit(name_s, (col_x + indent, label_y))
                # Compact plain description tucked right under selected mode
                sub_s = self.font_subtitle.render(info.description, True, theme.ui_text_dim)
                screen.blit(sub_s, (col_x + indent + 1, label_y + name_s.get_height() + 1))
            else:
                col_n = theme.ui_text if hovered else _lerp_color(theme.bg_outer, theme.ui_text_dim, 0.80)
                name_sh = self.font_menu_item.render(info.label, True, (6, 10, 8))
                name_sh.set_alpha(110)
                name_s = self.font_menu_item.render(info.label, True, col_n)
                screen.blit(name_sh, (col_x + indent + 1, label_y + 2))
                screen.blit(name_s, (col_x + indent, label_y))

            # Best score only shown when > 0 (no noisy dashes!)
            if best_val > 0:
                sc_col = theme.ui_gold if selected else _lerp_color(theme.bg_outer, theme.ui_gold, 0.62)
                sc_s = self.font_menu_score.render(f"{best_val}", True, sc_col)
                sc_y = (label_y + 7) if selected else (label_y + 6)
                sc_x = rect.right - sc_s.get_width() - 6
                if selected:
                    _draw_star(screen, sc_x - 10, sc_y + sc_s.get_height() // 2, 5.5, theme.ui_gold)
                screen.blit(sc_s, (sc_x, sc_y))

            self.buttons.append(ButtonRect(action=f"mode:{info.id.value}", rect=rect))
            row_y += row_h + 2

        # Subtle faded peek of next mode below the window so scrollability reads immediately
        if max_scroll > 0 and mode_scroll < max_scroll:
            next_info = MODES[mode_scroll + visible_count]
            peek_s = self.font_menu_item.render(next_info.label, True, theme.ui_text_dim)
            peek_s.set_alpha(78)
            peek_clip = pygame.Rect(0, 0, peek_s.get_width(), max(12, peek_s.get_height() // 2 + 2))
            screen.blit(peek_s, (col_x, row_y + 1), peek_clip)

        # Crisp scrollbar track + thumb + always-visible arrows when modes overflow
        if max_scroll > 0:
            sb_x = col_x - 8 + row_w + 10
            sb_top = list_top_y + 12
            sb_h = max(48, list_h - 24)
            track_rect = pygame.Rect(sb_x, sb_top, 6, sb_h)
            _draw_rounded_rect_alpha(screen, track_rect, (*theme.ui_text_dim, 58), radius=3)
            thumb_h = max(26, int(sb_h * (visible_count / len(MODES))))
            thumb_y = sb_top + int((sb_h - thumb_h) * (mode_scroll / max_scroll))
            thumb_rect = pygame.Rect(sb_x, thumb_y, 6, thumb_h)
            _draw_rounded_rect_alpha(screen, thumb_rect, (*theme.ui_accent, 225), radius=3)

            arr_cx = sb_x + 3
            up_r = pygame.Rect(sb_x - 8, sb_top - 14, 22, 14)
            up_col = (
                (theme.ui_accent if up_r.collidepoint(mouse_pos) else theme.ui_text_dim)
                if mode_scroll > 0
                else _lerp_color(theme.bg_outer, theme.ui_text_dim, 0.35)
            )
            pygame.draw.polygon(screen, up_col, [(arr_cx, sb_top - 10), (arr_cx - 4, sb_top - 4), (arr_cx + 4, sb_top - 4)])
            if mode_scroll > 0:
                self.buttons.append(ButtonRect(action="scroll_modes:-1", rect=up_r))

            dn_r = pygame.Rect(sb_x - 8, sb_top + sb_h, 22, 14)
            dn_col = (
                (theme.ui_accent if dn_r.collidepoint(mouse_pos) else theme.ui_text_dim)
                if mode_scroll < max_scroll
                else _lerp_color(theme.bg_outer, theme.ui_text_dim, 0.35)
            )
            pygame.draw.polygon(
                screen,
                dn_col,
                [(arr_cx, sb_top + sb_h + 10), (arr_cx - 4, sb_top + sb_h + 4), (arr_cx + 4, sb_top + sb_h + 4)],
            )
            if mode_scroll < max_scroll:
                self.buttons.append(ButtonRect(action="scroll_modes:1", rect=dn_r))

        # 3. Clean tactile Speed segmented control + supersampled Theme swatches
        meta_y = list_top_y + list_h + (24 if max_scroll > 0 else 18)
        lbl_sp = self.font_menu_meta.render("Speed", True, theme.ui_text_dim)
        screen.blit(lbl_sp, (col_x, meta_y + 8))

        seg_x = col_x + 68
        seg_w = 216
        seg_h = 34
        seg_rect = pygame.Rect(seg_x, meta_y, seg_w, seg_h)
        _draw_rounded_rect_alpha(
            screen, seg_rect, (8, 12, 10, 145), radius=10,
            border_color=(*theme.ui_text_dim, 52), border_width=1,
        )
        part_w = (seg_w - 6) // len(SPEED_PRESETS)
        for i, (sp_id, sp_label) in enumerate(SPEED_PRESETS):
            sel = ui_speed == sp_id
            srect = pygame.Rect(seg_x + 3 + i * part_w, seg_rect.y + 3, part_w, seg_h - 6)
            hov = srect.collidepoint(mouse_pos)
            pretty = sp_label.capitalize()
            if sel:
                _draw_rounded_rect_alpha(screen, srect, (*theme.ui_accent, 235), radius=8)
                stxt = self.font_menu_seg_active.render(pretty, True, theme.ui_accent_text)
            else:
                if hov:
                    _draw_rounded_rect_alpha(screen, srect, (*theme.ui_text, 22), radius=8)
                stxt = self.font_menu_seg.render(pretty, True, theme.ui_text if hov else theme.ui_text_dim)
            screen.blit(stxt, stxt.get_rect(center=srect.center))
            self.buttons.append(ButtonRect(action=f"speed:{sp_id}", rect=srect))

        # Theme row: crisp 4x supersampled color orbs on a fixed slot grid + active theme name
        th_y = meta_y + 44
        lbl_th = self.font_menu_meta.render("Theme", True, theme.ui_text_dim)
        screen.blit(lbl_th, (col_x, th_y + 4))
        ox = col_x + 68
        slot_step = 28
        row_cy = th_y + 12
        for th in THEMES:
            sel = th.id == theme.id
            ring = (255, 255, 255) if sel else None
            sw = self._swatch_circle(8, th.ui_accent, ring_color=ring, outline_color=theme.snake_outline)
            cx = ox + 10
            trect = sw.get_rect(center=(cx, row_cy))
            hov = trect.collidepoint(mouse_pos)
            if hov and not sel:
                sw = self._swatch_circle(8, th.ui_accent, ring_color=(*theme.ui_text_dim,), outline_color=theme.snake_outline)
                trect = sw.get_rect(center=(cx, row_cy))
            screen.blit(sw, trect.topleft)
            self.buttons.append(ButtonRect(action=f"set_theme:{th.id}", rect=trect))
            ox += slot_step
        th_name = self.font_menu_meta.render(theme.name, True, theme.ui_text)
        screen.blit(th_name, (ox + 6, th_y + 4))

        # 4. Chunky tactile 3D-lipped PLAY button matching the logo's bold contour style!
        play_y = th_y + 46
        play_w, play_h = 204, 54
        play_rect = pygame.Rect(col_x, play_y, play_w, play_h)
        hov = play_rect.collidepoint(mouse_pos)
        face_col = _lerp_color(theme.ui_accent, (255, 255, 255), 0.14 if hov else 0.0)
        lip_col = _lerp_color(theme.ui_accent, (0, 0, 0), 0.34)
        # Soft drop shadow + 3D bottom lip + dark outer contour + bright button face
        _draw_rounded_rect_alpha(screen, play_rect.move(0, 8), (0, 0, 0, 95), radius=15)
        _draw_rounded_rect_alpha(
            screen, play_rect.move(0, 4), (*lip_col, 255), radius=14,
            border_color=(*theme.snake_outline, 255), border_width=2,
        )
        face_rect = play_rect.move(0, -1 if hov else 0)
        _draw_rounded_rect_alpha(
            screen, face_rect, (*face_col, 255), radius=14,
            border_color=(*theme.snake_outline, 255), border_width=2,
        )
        # Subtle inner top gloss sheen across button face
        gloss_rect = pygame.Rect(face_rect.x + 12, face_rect.y + 5, face_rect.width - 24, 11)
        _draw_rounded_rect_alpha(screen, gloss_rect, (255, 255, 255, 58), radius=6)

        p_icon = self._play_icon(20, theme.ui_accent_text)
        ptxt = self.font_btn_lg.render("PLAY", True, theme.ui_accent_text)
        combo_w = p_icon.get_width() + 10 + ptxt.get_width()
        start_x = face_rect.centerx - combo_w // 2
        screen.blit(p_icon, (start_x, face_rect.centery - p_icon.get_height() // 2))
        screen.blit(ptxt, (start_x + p_icon.get_width() + 10, face_rect.centery - ptxt.get_height() // 2 + 1))
        self.buttons.append(ButtonRect(action="play", rect=play_rect))

        # 5. Quiet bottom-left control hints (no noisy monospace wall)
        ky = min(win_h - 22, layout.y + layout.h + 18)
        pairs = [("WASD", "Move"), ("Space", "Play"), ("T", "Theme"), ("M", "Mute"), ("Scroll/1–8", "Mode")]
        kx = layout.x + 4
        for k, action_txt in pairs:
            ks = self.font_small.render(k, True, theme.ui_text_dim)
            ac = self.font_small.render(action_txt, True, _lerp_color(theme.bg_outer, theme.ui_text_dim, 0.56))
            screen.blit(ks, (kx, ky - ks.get_height() // 2))
            kx += ks.get_width() + 6
            screen.blit(ac, (kx, ky - ac.get_height() // 2))
            kx += ac.get_width() + 22

        ver_s = self.font_small.render(f"v{APP_VERSION}", True, _lerp_color(theme.bg_outer, theme.ui_text_dim, 0.56))
        screen.blit(ver_s, (layout.x + layout.w - ver_s.get_width() - 4, ky - ver_s.get_height() // 2))

    def _draw_pause_overlay(
        self,
        screen: pygame.Surface,
        sim: SnakeSimulation,
        theme: Theme,
        mouse_pos: tuple[int, int],
        win_w: int,
        win_h: int,
    ) -> None:
        scrim = pygame.Surface((win_w, win_h), pygame.SRCALPHA)
        scrim.fill((theme.bg_outer[0], theme.bg_outer[1], theme.bg_outer[2], 145))
        screen.blit(scrim, (0, 0))

        card = pygame.Rect((win_w - 360) // 2, (win_h - 270) // 2, 360, 270)
        _draw_rounded_rect_alpha(screen, card, theme.ui_panel, radius=22, border_color=theme.ui_panel_border, border_width=2)

        h = self.font_heading.render("PAUSED", True, theme.ui_text)
        screen.blit(h, h.get_rect(centerx=card.centerx, top=card.y + 30))

        btns = [("resume", "RESUME", True), ("restart", "RESTART", False), ("menu", "MAIN MENU", False)]
        by = card.y + 94
        for act, lbl, primary in btns:
            rect = pygame.Rect(card.centerx - 120, by, 240, 44)
            hov = rect.collidepoint(mouse_pos)
            if primary:
                col = _lerp_color(theme.ui_accent, (255, 255, 255), 0.14 if hov else 0.0)
                _draw_rounded_rect_alpha(screen, rect, (*col, 255), radius=12)
                t = self.font_btn.render(lbl, True, theme.ui_accent_text)
            else:
                _draw_rounded_rect_alpha(
                    screen, rect, theme.ui_pill_hover if hov else theme.ui_pill_bg, radius=12, border_color=theme.ui_panel_border
                )
                t = self.font_btn.render(lbl, True, theme.ui_text)
            screen.blit(t, t.get_rect(center=rect.center))
            self.buttons.append(ButtonRect(action=act, rect=rect))
            by += 54

    def _draw_gameover_overlay(
        self,
        screen: pygame.Surface,
        sim: SnakeSimulation,
        theme: Theme,
        mouse_pos: tuple[int, int],
        time_sec: float,
        win_w: int,
        win_h: int,
    ) -> None:
        scrim = pygame.Surface((win_w, win_h), pygame.SRCALPHA)
        scrim.fill((theme.bg_outer[0], theme.bg_outer[1], theme.bg_outer[2], 155))
        screen.blit(scrim, (0, 0))

        card_w, card_h = 440, 356
        card = pygame.Rect((win_w - card_w) // 2, (win_h - card_h) // 2, card_w, card_h)
        _draw_rounded_rect_alpha(screen, card.move(0, 8), (0, 0, 0, 100), radius=24)
        border_c = (*theme.ui_gold, 200) if sim.new_best or sim.won else theme.ui_panel_border
        _draw_rounded_rect_alpha(screen, card, theme.ui_panel, radius=22, border_color=border_c, border_width=2)

        headline = "VICTORY!" if sim.won else "GAME OVER"
        hcol = theme.ui_gold if sim.won else theme.ui_text
        h = self.font_heading.render(headline, True, hcol)
        screen.blit(h, h.get_rect(centerx=card.centerx, top=card.y + 26))

        if sim.new_best:
            badge_w = 148
            brect = pygame.Rect(card.centerx - badge_w // 2, card.y + 70, badge_w, 26)
            _draw_rounded_rect_alpha(screen, brect, (*theme.ui_gold, 42), radius=13, border_color=(*theme.ui_gold, 210))
            bt = self.font_hud_label.render("NEW BEST", True, theme.ui_gold)
            screen.blit(bt, bt.get_rect(center=brect.center))
            _draw_star(screen, brect.x + 18, brect.centery, 6.2, theme.ui_gold)
            _draw_star(screen, brect.right - 18, brect.centery, 6.2, theme.ui_gold)
        else:
            cause_map = {
                "wall": "Hit the boundary",
                "obstacle": "Hit an obstacle",
                "self": "Ran into yourself",
            }
            sub = self.font_small.render(cause_map.get(sim.death_cause, "Great run!"), True, theme.ui_text_dim)
            screen.blit(sub, sub.get_rect(centerx=card.centerx, top=card.y + 72))

        # 2x2 Stats Grid
        stats = [
            ("SCORE", f"{sim.score}", theme.ui_accent),
            ("BEST", f"{sim.current_best}", theme.ui_gold),
            ("MAX LENGTH", f"{sim.max_length}", theme.ui_text),
            ("MAX COMBO", f"x{sim.max_combo}", theme.ui_text),
        ]
        sw = (card_w - 64 - 14) // 2
        sh = 62
        for idx, (sl, sv, col) in enumerate(stats):
            col_i = idx % 2
            row_i = idx // 2
            r = pygame.Rect(card.x + 32 + col_i * (sw + 14), card.y + 112 + row_i * (sh + 12), sw, sh)
            _draw_rounded_rect_alpha(screen, r, theme.ui_pill_bg, radius=12, border_color=theme.ui_panel_border)
            lt = self.font_hud_label.render(sl, True, theme.ui_text_dim)
            vt = self.font_hud_val.render(sv, True, col)
            screen.blit(lt, lt.get_rect(centerx=r.centerx, top=r.y + 8))
            screen.blit(vt, vt.get_rect(centerx=r.centerx, top=r.y + 24))

        # Action buttons
        btn_y = card.y + 272
        replay_r = pygame.Rect(card.x + 32, btn_y, card_w - 196, 50)
        menu_r = pygame.Rect(replay_r.right + 12, btn_y, 120, 50)

        rhov = replay_r.collidepoint(mouse_pos)
        rcol = _lerp_color(theme.ui_accent, (255, 255, 255), 0.14 if rhov else 0.0)
        _draw_rounded_rect_alpha(screen, replay_r, (*rcol, 255), radius=14)
        rt = self.font_btn.render("PLAY AGAIN  (R)", True, theme.ui_accent_text)
        screen.blit(rt, rt.get_rect(center=replay_r.center))
        self.buttons.append(ButtonRect(action="restart", rect=replay_r))

        mhov = menu_r.collidepoint(mouse_pos)
        _draw_rounded_rect_alpha(
            screen, menu_r, theme.ui_pill_hover if mhov else theme.ui_pill_bg, radius=14, border_color=theme.ui_panel_border
        )
        mt = self.font_btn.render("MENU", True, theme.ui_text)
        screen.blit(mt, mt.get_rect(center=menu_r.center))
        self.buttons.append(ButtonRect(action="menu", rect=menu_r))
