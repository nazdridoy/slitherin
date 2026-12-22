"""Pre-baked supersampled textures, NumPy radial glow halos, food sprites, and arena caches."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

import numpy as np
import pygame

from .config import FoodKind
from .themes import Color, Theme


_ROUNDED_CACHE: dict[tuple, pygame.Surface] = {}
_MAX_ROUNDED_CACHE = 320


def _fill_sdf_quadrant(
    w: int,
    h: int,
    radius: float,
    fill: tuple[int, int, int, int],
    border_color: tuple[int, int, int, int] | None = None,
    border_width: int = 0,
) -> pygame.Surface:
    """Create a mathematically anti-aliased rounded rectangle using a cached NumPy SDF."""
    w = max(1, int(w))
    h = max(1, int(h))
    r = max(0.0, min(float(radius), w * 0.5, h * 0.5))
    bw = int(border_width) if border_color is not None and border_width > 0 else 0
    bc = border_color if bw > 0 else None

    key = (w, h, round(r, 2), fill, bc, bw)
    cached = _ROUNDED_CACHE.get(key)
    if cached is not None:
        return cached
    if len(_ROUNDED_CACHE) >= _MAX_ROUNDED_CACHE:
        _ROUNDED_CACHE.clear()

    surf = pygame.Surface((w, h), pygame.SRCALPHA)

    # Interior & straight-edge span sizes
    cs = min(max(1, int(math.ceil(r)) + bw + 1), w // 2, h // 2)
    yy, xx = np.ogrid[:cs, :cs]
    px = r - (xx + 0.5)
    py = r - (yy + 0.5)
    d_out = np.sqrt(np.maximum(px, 0.0) ** 2 + np.maximum(py, 0.0) ** 2) + np.minimum(np.maximum(px, py), 0.0) - r
    outer_a = np.clip(0.5 - d_out, 0.0, 1.0)

    if bc is not None:
        inner_a = np.clip(0.5 - (d_out + bw), 0.0, 1.0)
        fa = inner_a * (fill[3] / 255.0)
        ba = np.clip(outer_a - inner_a, 0.0, 1.0) * (bc[3] / 255.0)
        out_a = fa + ba
        denom = np.where(out_a > 1e-6, out_a, 1.0)
        rgba = np.zeros((cs, cs, 4), dtype=np.uint8)
        for i in range(3):
            rgba[:, :, i] = np.clip((fill[i] * fa + bc[i] * ba) / denom, 0.0, 255.0).astype(np.uint8)
        rgba[:, :, 3] = np.clip(out_a * 255.0, 0.0, 255.0).astype(np.uint8)
    else:
        rgba = np.zeros((cs, cs, 4), dtype=np.uint8)
        for i in range(3):
            rgba[:, :, i] = fill[i]
        rgba[:, :, 3] = np.clip(outer_a * fill[3], 0.0, 255.0).astype(np.uint8)

    tl = pygame.image.frombuffer(rgba.tobytes(), (cs, cs), "RGBA").convert_alpha()
    tr = pygame.transform.flip(tl, True, False)
    bl = pygame.transform.flip(tl, False, True)
    br = pygame.transform.flip(tl, True, True)

    # Blit 4 razor-smooth SDF corners
    surf.blit(tl, (0, 0))
    surf.blit(tr, (w - cs, 0))
    surf.blit(bl, (0, h - cs))
    surf.blit(br, (w - cs, h - cs))

    # Fill straight spans cleanly between corners (zero overlap with corners)
    mid_w = w - 2 * cs
    mid_h = h - 2 * cs

    if mid_w > 0:
        if bc is not None:
            bh = min(bw, cs)
            if bh > 0:
                surf.fill(bc, (cs, 0, mid_w, bh))
                surf.fill(bc, (cs, h - bh, mid_w, bh))
            if cs > bh and fill[3] > 0:
                surf.fill(fill, (cs, bh, mid_w, cs - bh))
                surf.fill(fill, (cs, h - cs, mid_w, cs - bh))
        elif fill[3] > 0:
            surf.fill(fill, (cs, 0, mid_w, cs))
            surf.fill(fill, (cs, h - cs, mid_w, cs))

    if mid_h > 0:
        if bc is not None:
            bwx = min(bw, cs)
            if bwx > 0:
                surf.fill(bc, (0, cs, bwx, mid_h))
                surf.fill(bc, (w - bwx, cs, bwx, mid_h))
            if cs > bwx and fill[3] > 0:
                surf.fill(fill, (bwx, cs, cs - bwx, mid_h))
                surf.fill(fill, (w - cs, cs, cs - bwx, mid_h))
        elif fill[3] > 0:
            surf.fill(fill, (0, cs, cs, mid_h))
            surf.fill(fill, (w - cs, cs, cs, mid_h))

    if mid_w > 0 and mid_h > 0 and fill[3] > 0:
        surf.fill(fill, (cs, cs, mid_w, mid_h))

    _ROUNDED_CACHE[key] = surf
    return surf


def make_rounded_rect_surface(
    w: int,
    h: int,
    fill: tuple[int, int, int, int],
    radius: int = 12,
    border_color: tuple[int, int, int, int] | None = None,
    border_width: int = 1,
) -> pygame.Surface:
    """Return a cached anti-aliased rounded rectangle surface."""
    return _fill_sdf_quadrant(w, h, radius, fill, border_color, border_width)


def make_rounded_mask(w: int, h: int, radius: int = 14) -> pygame.Surface:
    """Return a cached anti-aliased white alpha mask for rounded clipping."""
    return _fill_sdf_quadrant(w, h, radius, (255, 255, 255, 255), None, 0)


def _lerp_color(c1: Color, c2: Color, t: float) -> Color:
    t = max(0.0, min(1.0, t))
    return (
        int(c1[0] + (c2[0] - c1[0]) * t),
        int(c1[1] + (c2[1] - c1[1]) * t),
        int(c1[2] + (c2[2] - c1[2]) * t),
    )


def make_radial_glow(size: int, color: Color, max_alpha: int = 120, falloff: float = 2.6) -> pygame.Surface:
    """Create a silky-smooth band-free radial glow sprite using NumPy."""
    y, x = np.ogrid[:size, :size]
    c = (size - 1) / 2.0
    dist = np.sqrt((x - c) ** 2 + (y - c) ** 2) / max(1.0, c)
    alpha = np.clip(1.0 - dist, 0.0, 1.0) ** falloff
    rgba = np.zeros((size, size, 4), dtype=np.uint8)
    rgba[:, :, 0] = color[0]
    rgba[:, :, 1] = color[1]
    rgba[:, :, 2] = color[2]
    rgba[:, :, 3] = (alpha * max_alpha).astype(np.uint8)
    return pygame.image.frombuffer(rgba.tobytes(), (size, size), "RGBA").convert_alpha()


def _draw_logo_serpent_stroke(
    surface: pygame.Surface,
    pts: list[tuple[float, float, float]],
    theme: Theme,
    ss: int,
    t_vals: list[float] | None = None,
    draw_shadow: bool = True,
    shadow_offset: tuple[float, float] = (2.0, 4.0),
    shadow_alpha: int = 95,
    outline_extra: float = 2.6,
    draw_belly: bool = True,
    tail_bands: bool = False,
    get_layer=None,
    layer_prefix: str = "logo",
) -> None:
    """Render a richly shaded, unbroken serpent stroke with belly scutes, saddle markings,
    optional banded tail tip, and continuous glossy sheen."""
    if not pts:
        return
    n = len(pts)
    if t_vals is None:
        t_vals = [i / max(1, n - 1) for i in range(n)]
    sw, sh_h = surface.get_size()

    def _scratch(tag: str) -> pygame.Surface:
        if get_layer is not None:
            return get_layer(f"{layer_prefix}_{tag}", sw, sh_h).subsurface((0, 0, sw, sh_h))
        return pygame.Surface((sw, sh_h), pygame.SRCALPHA)

    # Smooth per-point outward normals (for belly strip & dorsal saddles)
    normals: list[tuple[float, float]] = []
    for i in range(n):
        p_prev = pts[max(0, i - 1)]
        p_next = pts[min(n - 1, i + 1)]
        dx = p_next[0] - p_prev[0]
        dy = p_next[1] - p_prev[1]
        d = max(1e-6, math.hypot(dx, dy))
        nx, ny = -dy / d, dx / d
        if ny < 0:
            nx, ny = -nx, -ny
        normals.append((nx, ny))

    if draw_shadow:
        sh = _scratch("sh")
        ox, oy = shadow_offset[0] * ss, shadow_offset[1] * ss
        for px, py, rad in pts:
            pygame.draw.circle(sh, (0, 0, 0), (px + ox, py + oy), rad + outline_extra * ss)
        sh.set_alpha(shadow_alpha)
        surface.blit(sh, (0, 0))

    # Crisp outer contour
    for px, py, rad in pts:
        pygame.draw.circle(surface, theme.snake_outline, (px, py), rad + outline_extra * ss)

    # Rich gradient body
    for i, (px, py, rad) in enumerate(pts):
        col = _lerp_color(theme.snake_body_start, theme.snake_body_end, t_vals[i])
        pygame.draw.circle(surface, col, (px, py), rad)

    # Warm pale belly strip for classic hand-illustrated 3D roundness
    if draw_belly:
        belly_s = _scratch("belly")
        belly_col = _lerp_color(theme.snake_belly, theme.snake_highlight, 0.25)
        for i, (px, py, rad) in enumerate(pts):
            if rad < 3.6 * ss:
                continue
            nx, ny = normals[i]
            pygame.draw.circle(belly_s, belly_col, (px + nx * rad * 0.42, py + ny * rad * 0.42), rad * 0.40)
        belly_s.set_alpha(95)
        surface.blit(belly_s, (0, 0))

    # Rhythmic alternating diamond/saddle markings + bold contrast tail bands
    marks = _scratch("marks")
    dist_acc = 0.0
    next_mark = 10.0 * ss
    band_idx = 0
    for i in range(1, n):
        p0, p1 = pts[i - 1], pts[i]
        dist_acc += math.hypot(p1[0] - p0[0], p1[1] - p0[1])
        u = i / max(1, n - 1)
        is_tail_band = tail_bands and (0.83 < u < 0.97)
        if dist_acc >= next_mark:
            px, py, rad = p1
            ang = math.atan2(p1[1] - p0[1], p1[0] - p0[0])
            tx, ty = math.cos(ang), math.sin(ang)
            nx, ny = -ty, tx
            if is_tail_band and rad > 2.2 * ss:
                if theme.id == "synth":
                    b_col = theme.portal_b if band_idx % 2 == 0 else theme.snake_highlight
                elif theme.id == "obsidian":
                    b_col = theme.snake_outline if band_idx % 2 == 0 else theme.snake_highlight
                elif theme.id == "sakura":
                    b_col = theme.snake_highlight if band_idx % 2 == 0 else theme.snake_stripe
                elif theme.id == "arctic":
                    b_col = theme.portal_b if band_idx % 2 == 0 else theme.snake_highlight
                elif theme.id == "sunset":
                    b_col = theme.ui_gold if band_idx % 2 == 0 else theme.snake_stripe
                else:
                    b_col = theme.ui_gold if band_idx % 2 == 0 else theme.snake_stripe
                p_a = (px + nx * rad * 0.94, py + ny * rad * 0.94)
                p_b = (px - nx * rad * 0.94, py - ny * rad * 0.94)
                pygame.draw.line(marks, b_col, p_a, p_b, max(2, int(rad * 0.72)))
                next_mark += rad * 1.95
            elif rad > 3.6 * ss:
                mcol = theme.snake_highlight if theme.snake_pattern == "circuit" else theme.snake_stripe
                dw = rad * (0.50 if theme.snake_pattern != "circuit" else 0.34)
                dh = rad * (0.72 if theme.snake_pattern != "circuit" else 0.34)
                diamond = [
                    (px + tx * dw, py + ty * dw),
                    (px + nx * dh, py + ny * dh),
                    (px - tx * dw, py - ty * dw),
                    (px - nx * dh, py - ny * dh),
                ]
                pygame.draw.polygon(marks, mcol, diamond)
                next_mark += 17.5 * ss if theme.snake_pattern != "circuit" else 15.5 * ss
            band_idx += 1
    marks.set_alpha(152 if theme.snake_pattern != "circuit" else 188)
    surface.blit(marks, (0, 0))

    # Subtle ventral scute divider ticks along the belly
    if draw_belly:
        scutes = _scratch("scutes")
        dist_acc = 0.0
        next_s = 7.5 * ss
        for i in range(1, n):
            p0, p1 = pts[i - 1], pts[i]
            dist_acc += math.hypot(p1[0] - p0[0], p1[1] - p0[1])
            if dist_acc >= next_s:
                px, py, rad = p1
                if rad > 4.0 * ss:
                    nx, ny = normals[i]
                    cx_b = px + nx * rad * 0.56
                    cy_b = py + ny * rad * 0.56
                    pygame.draw.line(
                        scutes,
                        theme.snake_outline,
                        (cx_b - nx * rad * 0.22, cy_b - ny * rad * 0.22),
                        (cx_b + nx * rad * 0.26, cy_b + ny * rad * 0.26),
                        max(1, int(1.3 * ss)),
                    )
                next_s += 10.5 * ss
        scutes.set_alpha(70)
        surface.blit(scutes, (0, 0))

    # Continuous smooth glossy dorsal highlight ribbon
    sheen = _scratch("sheen")
    for i, (px, py, rad) in enumerate(pts):
        r_sh = max(1.0, rad * 0.24)
        sy = py - rad * 0.40
        pygame.draw.circle(sheen, theme.snake_highlight, (px, sy), r_sh)
        if i > 0:
            ppx, ppy, prad = pts[i - 1]
            if math.hypot(px - ppx, py - ppy) < rad * 1.4:
                pygame.draw.line(
                    sheen,
                    theme.snake_highlight,
                    (ppx, ppy - prad * 0.40),
                    (px, sy),
                    max(1, int(round(r_sh * 2.0))),
                )
    sheen.set_alpha(96)
    surface.blit(sheen, (0, 0))


def _draw_logo_serpent_head(
    hi_canvas: pygame.Surface,
    hx: float,
    hy: float,
    hr: float,
    theme: Theme,
    ss: int,
    blink_t: float = 0.0,
    pupil_shift_x: float = 0.0,
) -> tuple[float, float]:
    """Draw a mischievous, sculpted viper head facing right with brow ridge, amber eye, blink, and fang."""
    head_r = hr * 1.24
    jaw_pts = [
        (hx - head_r * 0.65, hy - head_r * 0.85),
        (hx + head_r * 0.25, hy - head_r * 0.92),
        (hx + head_r * 1.18, hy - head_r * 0.42),
        (hx + head_r * 1.48, hy - head_r * 0.04),
        (hx + head_r * 1.18, hy + head_r * 0.48),
        (hx + head_r * 0.12, hy + head_r * 0.88),
        (hx - head_r * 0.72, hy + head_r * 0.68),
        (hx - head_r * 0.98, hy - head_r * 0.05),
    ]

    # Soft cast shadow beneath head
    sh_s = pygame.Surface(hi_canvas.get_size(), pygame.SRCALPHA)
    pygame.draw.polygon(sh_s, (0, 0, 0, 125), [(x + 2.5 * ss, y + 4.5 * ss) for x, y in jaw_pts])
    for x, y in jaw_pts:
        pygame.draw.circle(sh_s, (0, 0, 0, 125), (x + 2.5 * ss, y + 4.5 * ss), 3.0 * ss)
    hi_canvas.blit(sh_s, (0, 0))

    # Crisp outer contour around jaw & snout
    ow = 3.0 * ss
    pygame.draw.polygon(hi_canvas, theme.snake_outline, jaw_pts)
    for i in range(len(jaw_pts)):
        p0 = jaw_pts[i]
        p1 = jaw_pts[(i + 1) % len(jaw_pts)]
        pygame.draw.line(hi_canvas, theme.snake_outline, p0, p1, int(ow * 2.0))
        pygame.draw.circle(hi_canvas, theme.snake_outline, p0, ow)

    # Rich 2-tone sculpted fill
    pygame.draw.polygon(hi_canvas, theme.snake_body_start, jaw_pts)
    lower_jaw = [
        (hx - head_r * 0.88, hy + head_r * 0.15),
        (hx + head_r * 1.44, hy + head_r * 0.02),
        (hx + head_r * 1.18, hy + head_r * 0.48),
        (hx + head_r * 0.12, hy + head_r * 0.88),
        (hx - head_r * 0.72, hy + head_r * 0.68),
    ]
    pygame.draw.polygon(hi_canvas, _lerp_color(theme.snake_belly, theme.snake_body_start, 0.35), lower_jaw)

    # Crown sheen highlight
    crown = pygame.Surface((int(head_r * 3.0), int(head_r * 2.4)), pygame.SRCALPHA)
    pygame.draw.ellipse(
        crown,
        (*theme.snake_highlight, 120),
        (head_r * 0.4, head_r * 0.18, head_r * 1.55, head_r * 0.56),
    )
    hi_canvas.blit(crown, (hx - head_r * 0.9, hy - head_r * 0.95))

    # Cheeky smirk mouth line + single peeking ivory fang
    mouth_pts = [
        (hx + head_r * 0.05, hy + head_r * 0.36),
        (hx + head_r * 0.75, hy + head_r * 0.30),
        (hx + head_r * 1.42, hy + head_r * 0.04),
    ]
    pygame.draw.lines(hi_canvas, theme.snake_outline, False, mouth_pts, max(2, int(1.9 * ss)))
    fang = [
        (hx + head_r * 0.88, hy + head_r * 0.25),
        (hx + head_r * 1.06, hy + head_r * 0.19),
        (hx + head_r * 0.98, hy + head_r * 0.56),
    ]
    pygame.draw.polygon(hi_canvas, (255, 255, 248), fang)
    pygame.draw.polygon(hi_canvas, theme.snake_outline, fang, width=max(1, int(1.0 * ss)))

    # Expressive gold/cyan iris eye + slit pupil + subtle glance + natural eyelid blink
    ex, ey = hx + head_r * 0.24, hy - head_r * 0.20
    er = max(5.0, head_r * 0.42)
    _iris_map = {
        "botanical": (255, 212, 68),
        "synth": (120, 255, 255),
        "obsidian": (255, 224, 112),
        "sakura": (255, 232, 168),
        "arctic": (176, 248, 255),
        "sunset": (255, 228, 128),
    }
    iris_col = _iris_map.get(theme.id, (255, 212, 68))
    pygame.draw.circle(hi_canvas, theme.snake_outline, (ex, ey), er + 1.5 * ss)
    if blink_t > 0.75:
        pygame.draw.circle(hi_canvas, theme.snake_head, (ex, ey), er)
        pygame.draw.line(
            hi_canvas,
            theme.snake_outline,
            (ex - er * 0.85, ey + er * 0.06),
            (ex + er * 0.88, ey + er * 0.02),
            max(2, int(2.2 * ss)),
        )
    else:
        pygame.draw.circle(hi_canvas, iris_col, (ex, ey), er)
        px_off = pupil_shift_x * er
        pygame.draw.ellipse(hi_canvas, theme.eye_pupil, (ex + er * 0.06 + px_off, ey - er * 0.62, er * 0.46, er * 1.24))
        pygame.draw.circle(hi_canvas, (255, 255, 255), (ex - er * 0.20 + px_off * 0.4, ey - er * 0.28), max(1.4, er * 0.26))
        if blink_t > 0.05:
            # Smooth partial eyelid closing during blink transition
            lid_h = er * 2.0 * blink_t
            pygame.draw.rect(hi_canvas, theme.snake_head, (ex - er, ey - er, er * 2.0, lid_h))
        brow_pts = [
            (ex - er * 1.05, ey - er * 0.92),
            (ex + er * 0.98, ey - er * 0.52),
            (ex + er * 0.88, ey - er * 0.18),
            (ex - er * 1.05, ey - er * 0.38),
        ]
        pygame.draw.polygon(hi_canvas, theme.snake_head, brow_pts)
        pygame.draw.line(hi_canvas, theme.snake_outline, brow_pts[3], brow_pts[2], max(2, int(2.2 * ss)))

    # Nostril
    pygame.draw.circle(hi_canvas, theme.snake_outline, (hx + head_r * 1.08, hy - head_r * 0.16), max(1.6, 1.8 * ss))

    return ((hx + head_r * 1.44) / ss, (hy + head_r * 0.05) / ss)


def _eval_cubic_bezier(
    p0: tuple[float, float],
    p1: tuple[float, float],
    p2: tuple[float, float],
    p3: tuple[float, float],
    t: float,
) -> tuple[float, float]:
    mt = 1.0 - t
    x = mt**3 * p0[0] + 3 * mt**2 * t * p1[0] + 3 * mt * t**2 * p2[0] + t**3 * p3[0]
    y = mt**3 * p0[1] + 3 * mt**2 * t * p1[1] + 3 * mt * t**2 * p2[1] + t**3 * p3[1]
    return (x, y)


@dataclass(frozen=True)
class TitleLogo:
    """Cached letter layers & serpent geometry for a fully alive, animated title logo."""

    width: int
    height: int
    hi_w: int
    hi_h: int
    ss: int
    back_layer: pygame.Surface
    front_layer: pygame.Surface
    s_pts: list[tuple[float, float, float]]
    s_tvals: list[float]
    weave_pts: list[tuple[float, float, float]]
    weave_tvals: list[float]
    tail_bones: list[tuple[float, float, float]]  # (rest_angle_delta, bone_len, radius)
    tail_tvals: list[float]
    s_box_w: int  # 1x width for left 'S' + head supersample region


def make_title_logo(
    theme: Theme,
    font_path: str | None,
    text: str = "LITHERIN",
    height_px: int = 84,
    width_hint: int = 332,
) -> TitleLogo:
    """Create a 2x supersampled logo where a sculpted serpent forms the 'S'
    and weaves OVER and UNDER chunky hand-tilted 'LITHERIN' letters.

    The curled banded tail tip is omitted from the static cache and animated live
    so it wiggles smoothly with its root tucked invisibly behind the foreground 'N'.
    """
    ss = 2
    # Expressive rounded display font for playful handcrafted indie logo energy
    logo_font_candidates = [
        "Fredoka One",
        "Cooper Black",
        "Barlow Black",
        "Arial Rounded MT Bold",
        "Anton",
        "DM Sans",
        "sans",
    ]
    chosen = pygame.font.match_font(",".join(logo_font_candidates)) or font_path
    if chosen:
        font = pygame.font.Font(chosen, int(height_px * ss * 0.96))
    else:
        font = pygame.font.SysFont("sans", int(height_px * ss * 0.96), bold=True)

    # Render each letter individually with subtle lively arcade tilt & bounce
    tilts = (-3.5, 2.5, -2.0, 3.0, -2.5, 2.0, -1.5, 3.0)
    bounces = (2, -2, 3, -1, 2, -2, 1, -2)
    glyph_surfs: list[tuple[pygame.Surface, int, int]] = []  # (rotated_alpha_surf, w, h)
    # High-contrast pale ivory/tinted face so the vivid serpent POPs across it!
    c_let_top = _lerp_color((252, 252, 248), theme.snake_highlight, 0.22)
    c_let_bot = _lerp_color(theme.ui_text, theme.snake_body_start, 0.28)
    for idx, ch in enumerate(text):
        g_raw = font.render(ch, True, (255, 255, 255))
        gw, gh = g_raw.get_size()
        # Apply vertical gradient inside each letter before rotating
        ga = pygame.surfarray.array_alpha(g_raw).T.astype(np.float32) / 255.0
        yy = np.linspace(0.0, 1.0, gh, dtype=np.float32)[:, None]
        grgba = np.zeros((gh, gw, 4), dtype=np.uint8)
        for c_i in range(3):
            grgba[:, :, c_i] = np.clip(
                c_let_top[c_i] + (c_let_bot[c_i] - c_let_top[c_i]) * (yy ** 1.15), 0, 255
            ).astype(np.uint8)
        grgba[:, :, 3] = np.clip(ga * 255.0, 0, 255).astype(np.uint8)
        g_grad = pygame.image.frombuffer(grgba.tobytes(), (gw, gh), "RGBA").convert_alpha()
        ang = tilts[idx % len(tilts)]
        g_rot = pygame.transform.rotozoom(g_grad, ang, 1.0)
        glyph_surfs.append((g_rot, g_rot.get_width(), g_rot.get_height()))

    # Layout canvas coordinates (in 2x space)
    s_reserve_w = 68 * ss  # Room for the sculpted serpent 'S' on the left
    pad_l = 18 * ss
    pad_r = 68 * ss  # Generous room for organic FK tail curl swing (zero clipping!)
    pad_t = 34 * ss  # Room for serpent 'S' arch & weave crests
    pad_b = 34 * ss  # Room for under-weave troughs & shadow

    tracking = 2 * ss
    letters_total_w = sum(gw for _, gw, _ in glyph_surfs) + tracking * (len(glyph_surfs) - 1)
    max_gh = max(gh for _, _, gh in glyph_surfs)

    lw = max(pad_l + s_reserve_w + letters_total_w + pad_r, (width_hint + 78) * ss)
    lh = pad_t + max_gh + pad_b

    mid_y = pad_t + max_gh * 0.52
    top_y = pad_t + max_gh * 0.14
    bot_y = pad_t + max_gh * 0.88

    # Place letters onto combined letter layer (+ separate shadow/outline mask)
    letters_fill = pygame.Surface((lw, lh), pygame.SRCALPHA)
    letters_outline = pygame.Surface((lw, lh), pygame.SRCALPHA)
    letters_shadow = pygame.Surface((lw, lh), pygame.SRCALPHA)
    letter_centers_x: list[float] = []

    lx = pad_l + s_reserve_w - 6 * ss
    for idx, (g_surf, gw, gh) in enumerate(glyph_surfs):
        gy = int(mid_y - gh * 0.5 + bounces[idx % len(bounces)] * ss)
        letters_fill.blit(g_surf, (int(lx), gy))
        letter_centers_x.append(lx + gw * 0.5)
        # Solid silhouette for outline + extrusion shadow
        g_alpha = pygame.surfarray.array_alpha(g_surf).T
        o_rgba = np.zeros((gh, gw, 4), dtype=np.uint8)
        o_rgba[:, :, :3] = theme.snake_outline
        o_rgba[:, :, 3] = g_alpha
        o_surf = pygame.image.frombuffer(o_rgba.tobytes(), (gw, gh), "RGBA").convert_alpha()
        for ox, oy in ((-3, 0), (3, 0), (0, -3), (0, 3), (-2, -2), (2, -2), (-2, 2), (2, 2), (3, 4), (4, 5)):
            letters_outline.blit(o_surf, (int(lx + ox * ss * 0.72), int(gy + oy * ss * 0.72)))
        s_rgba = np.zeros((gh, gw, 4), dtype=np.uint8)
        s_rgba[:, :, 3] = (g_alpha.astype(np.float32) * 0.65).astype(np.uint8)
        s_surf = pygame.image.frombuffer(s_rgba.tobytes(), (gw, gh), "RGBA").convert_alpha()
        letters_shadow.blit(s_surf, (int(lx + 4 * ss), int(gy + 6 * ss)))
        lx += gw + tracking

    letters_right_x = lx - tracking

    # Build the iconic sculpted serpent 'S' on the left using 3 smooth cubic Beziers
    # traced from TAIL-EXIT (bottom-right flowing into weave) -> lower belly ->
    # center diagonal -> upper arch -> HEAD facing right at top-right!
    sx0 = pad_l + 6 * ss
    sx1 = pad_l + s_reserve_w * 0.86
    s_top = pad_t + max_gh * 0.14
    s_mid = pad_t + max_gh * 0.50
    s_bot = pad_t + max_gh * 0.86

    # We trace from head -> top arch -> mid diagonal -> bottom belly -> lower-right exit
    # (so reversing gives exit -> head for continuous gradient & clean head-on-top draw order)
    bz_top = (
        (sx1 - 2 * ss, s_top + 4 * ss),     # Head anchor (top-right)
        (sx1 - 18 * ss, s_top - 22 * ss),   # High smooth arch
        (sx0 - 10 * ss, s_top - 10 * ss),   # Upper-left curve
        (sx0 + 2 * ss, s_top + 22 * ss),    # Upper-left flank
    )
    bz_mid = (
        (sx0 + 2 * ss, s_top + 22 * ss),
        (sx0 + 10 * ss, s_mid - 2 * ss),
        (sx1 + 4 * ss, s_mid - 2 * ss),
        (sx1 - 2 * ss, s_bot - 16 * ss),    # Lower-right flank
    )
    bz_bot = (
        (sx1 - 2 * ss, s_bot - 16 * ss),
        (sx1 - 10 * ss, s_bot + 16 * ss),   # Bottom-right belly
        (sx0 - 4 * ss, s_bot + 14 * ss),    # Bottom-left belly
        (sx0 - 6 * ss, s_bot - 6 * ss),     # Clean curled bottom-left tip!
    )

    # Trace head-to-tip so `s_pts[0]` is head and `s_pts[-1]` is the classic curled S bottom tip
    s_head_to_tip: list[tuple[float, float, float]] = []
    s_ht_tvals: list[float] = []
    for seg_i, bz in enumerate((bz_top, bz_mid, bz_bot)):
        steps_seg = 65
        start_k = 0 if seg_i == 0 else 1
        for k in range(start_k, steps_seg + 1):
            u = k / steps_seg
            x, y = _eval_cubic_bezier(*bz, u)
            prog = (seg_i + u) / 3.0  # 0 at head -> 1 at bottom tip
            rad = (11.8 - 3.6 * (prog ** 1.1)) * ss
            s_head_to_tip.append((x, y, rad))
            s_ht_tvals.append(0.32 * prog)

    # Reverse so drawing proceeds bottom-tip -> head (head overlaps cleanly on top!)
    s_pts = list(reversed(s_head_to_tip))
    s_tvals = list(reversed(s_ht_tvals))

    # Build ONE 100% UNBROKEN continuous weaving body emerging behind the lower-right of 'S'
    # ending neatly INSIDE the right stem of foreground 'N' so the live wiggling tail
    # emerges seamlessly with zero visible seam at any wiggle angle!
    wx_start = sx1 - 4 * ss
    wx_end_wave = letters_right_x - 18 * ss
    weave_raw: list[tuple[float, float, float]] = []
    freq_cycles = 2.0
    amp = max_gh * 0.25
    wave_y_base = mid_y + max_gh * 0.14
    wave_steps = 220
    for k in range(wave_steps + 1):
        u = k / wave_steps
        wx = wx_start + (wx_end_wave - wx_start) * u
        phase = u * math.tau * freq_cycles + math.pi * 0.32
        env = 1.0 - 0.32 * (u ** 2.2)
        wy = wave_y_base + math.sin(phase) * amp * env
        wr = (7.8 - 4.4 * (u ** 0.92)) * ss
        weave_raw.append((wx, wy, wr))

    # Tail root ends neatly inside the foreground 'N' stem (drawn behind logo.surface!)
    ex0, ey0, er0 = weave_raw[-1]
    prev_x, prev_y, _ = weave_raw[-2]
    tx, ty = ex0 - prev_x, ey0 - prev_y
    td = max(1e-6, math.hypot(tx, ty))
    tx, ty = tx / td, ty / td
    tail_root_x = ex0
    tail_root_y = ey0

    # Assign FRONT / BACK strictly by WHOLE LETTER so the snake is never sliced!
    # The unbroken snake passes: OVER L -> BEHIND I -> OVER T -> BEHIND H -> OVER E -> BEHIND R -> OVER I -> BEHIND N!
    # (Re-build front/back letter layers from scratch cleanly below.)
    front_letter_indices = {1, 3, 5, 7}
    back_letters_fill = pygame.Surface((lw, lh), pygame.SRCALPHA)
    back_letters_outline = pygame.Surface((lw, lh), pygame.SRCALPHA)
    back_letters_shadow = pygame.Surface((lw, lh), pygame.SRCALPHA)
    front_letters_fill = pygame.Surface((lw, lh), pygame.SRCALPHA)
    front_letters_outline = pygame.Surface((lw, lh), pygame.SRCALPHA)
    front_letters_shadow = pygame.Surface((lw, lh), pygame.SRCALPHA)

    lx_r = pad_l + s_reserve_w - 6 * ss
    for idx, (g_surf, gw, gh) in enumerate(glyph_surfs):
        gy = int(mid_y - gh * 0.5 + bounces[idx % len(bounces)] * ss)
        is_fg = idx in front_letter_indices
        tf = front_letters_fill if is_fg else back_letters_fill
        to = front_letters_outline if is_fg else back_letters_outline
        ts_ = front_letters_shadow if is_fg else back_letters_shadow
        tf.blit(g_surf, (int(lx_r), gy))
        g_alpha = pygame.surfarray.array_alpha(g_surf).T
        o_rgba = np.zeros((gh, gw, 4), dtype=np.uint8)
        o_rgba[:, :, :3] = theme.snake_outline
        o_rgba[:, :, 3] = g_alpha
        o_surf = pygame.image.frombuffer(o_rgba.tobytes(), (gw, gh), "RGBA").convert_alpha()
        for ox, oy in ((-3, 0), (3, 0), (0, -3), (0, 3), (-2, -2), (2, -2), (-2, 2), (2, 2), (3, 4), (4, 5)):
            to.blit(o_surf, (int(lx_r + ox * ss * 0.72), int(gy + oy * ss * 0.72)))
        s_rgba = np.zeros((gh, gw, 4), dtype=np.uint8)
        s_rgba[:, :, 3] = (g_alpha.astype(np.float32) * 0.65).astype(np.uint8)
        s_surf = pygame.image.frombuffer(s_rgba.tobytes(), (gw, gh), "RGBA").convert_alpha()
        ts_.blit(s_surf, (int(lx_r + 4 * ss), int(gy + 6 * ss)))
        lx_r += gw + tracking

    # Rebuild unbroken weave points ending tucked neatly inside foreground 'N'
    weave_pts_full: list[tuple[float, float, float]] = []
    weave_tvals: list[float] = []
    for k, (wx, wy, _) in enumerate(weave_raw):
        u = k / max(1, len(weave_raw) - 1)
        wr = (9.2 - 3.6 * (u ** 0.90)) * ss
        weave_pts_full.append((wx, wy, wr))
        weave_tvals.append(0.30 + 0.54 * u)
    tail_end_r = weave_pts_full[-1][2]
    tail_t_start = weave_tvals[-1]

    # Precompute constant-length Forward-Kinematics tail bone chain starting at exact
    # end tangent of weave_pts_full, preserving exact arc length during curling/wiggling!
    # Rest curve curls gracefully rightward and upward past the foreground 'N'.
    ex0, ey0, er0 = weave_pts_full[-1]
    prev_x, prev_y, _ = weave_pts_full[-2]
    tx, ty = ex0 - prev_x, ey0 - prev_y
    base_ang = math.atan2(ty, tx)
    tail_rest_bz = (
        (ex0, ey0),
        (ex0 + math.cos(base_ang) * 38 * ss, ey0 + math.sin(base_ang) * 38 * ss),
        (ex0 + 62 * ss, ey0 - 14 * ss),
        (ex0 + 46 * ss, ey0 - 52 * ss),
    )
    tail_samples_n = 36
    tail_rest_pts = [_eval_cubic_bezier(*tail_rest_bz, k / tail_samples_n) for k in range(tail_samples_n + 1)]
    tail_bones: list[tuple[float, float, float]] = []
    tail_tvals: list[float] = []
    prev_a = base_ang
    for k in range(1, len(tail_rest_pts)):
        u = k / (len(tail_rest_pts) - 1)
        dx = tail_rest_pts[k][0] - tail_rest_pts[k - 1][0]
        dy = tail_rest_pts[k][1] - tail_rest_pts[k - 1][1]
        bone_len = math.hypot(dx, dy)
        cur_a = math.atan2(dy, dx)
        # Shortest signed delta angle from previous bone
        da = (cur_a - prev_a + math.pi) % math.tau - math.pi
        prev_a = cur_a
        rad = er0 * (1.0 - 0.66 * (u ** 1.08))
        tail_bones.append((da, bone_len, rad))
        tail_tvals.append(min(1.0, tail_t_start + (1.0 - tail_t_start) * u))

    # Cache static BACK letters layer (glow + L, T, E, I) at 1x
    back_hi = pygame.Surface((lw, lh), pygame.SRCALPHA)
    if theme.add_glow_pass:
        g_small = pygame.transform.smoothscale(letters_fill, (lw // 4, lh // 4))
        tint = pygame.Surface(g_small.get_size(), pygame.SRCALPHA)
        tint.fill((*theme.snake_body_start, 255))
        g_small.blit(tint, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
        glow_up = pygame.transform.smoothscale(g_small, (lw, lh))
        glow_up.set_alpha(58)
        back_hi.blit(glow_up, (0, 0))
    back_hi.blit(back_letters_shadow, (0, 0))
    back_hi.blit(back_letters_outline, (0, 0))
    back_hi.blit(back_letters_fill, (0, 0))

    # Cache static FRONT letters layer (I, H, R, N) at 1x
    front_hi = pygame.Surface((lw, lh), pygame.SRCALPHA)
    front_hi.blit(front_letters_shadow, (0, 0))
    front_hi.blit(front_letters_outline, (0, 0))
    front_hi.blit(front_letters_fill, (0, 0))

    final_w = max(1, lw // ss)
    final_h = max(1, lh // ss)
    s_box_w = min(final_w, int(math.ceil((sx1 + 48 * ss) / ss)))
    return TitleLogo(
        width=final_w,
        height=final_h,
        hi_w=lw,
        hi_h=lh,
        ss=ss,
        back_layer=pygame.transform.smoothscale(back_hi, (final_w, final_h)),
        front_layer=pygame.transform.smoothscale(front_hi, (final_w, final_h)),
        s_pts=s_pts,
        s_tvals=s_tvals,
        weave_pts=weave_pts_full,
        weave_tvals=weave_tvals,
        tail_bones=tail_bones,
        tail_tvals=tail_tvals,
        s_box_w=s_box_w,
    )


def render_animated_title_logo(
    screen: pygame.Surface,
    logo_x: int,
    logo_y: int,
    logo: TitleLogo,
    theme: Theme,
    time_sec: float,
    get_layer,
) -> tuple[float, float]:
    """Render the fully alive title logo every frame:
    - gentle traveling breath/slither wave along the unbroken weaving body
    - organic arc-length-preserving Forward-Kinematics curling tail
    - breathing 'S' curve, bobbing viper head, natural blinking, & subtle pupil glance

    Returns tongue_origin_xy in 1x screen coordinates for the live flicking tongue.
    """
    ss = logo.ss
    lw, lh = logo.hi_w, logo.hi_h

    # 1. Cached BACK letters (L, T, E, I + optional glow)
    screen.blit(logo.back_layer, (logo_x, logo_y))

    # 2. Animate unbroken weaving body with subtle traveling breath/slither wave
    anim_weave: list[tuple[float, float, float]] = []
    n_w = len(logo.weave_pts)
    for k, (wx, wy, wr) in enumerate(logo.weave_pts):
        u = k / max(1, n_w - 1)
        # Anchor cleanly behind 'S' at u=0; gently undulating through the letters!
        env = math.sin(min(1.0, u * 1.15) * math.pi * 0.5)
        wave = math.sin(time_sec * 2.2 - u * 4.4) * 2.8 * ss * env
        breath = math.sin(time_sec * 2.0 - u * 2.0) * 0.35 * ss
        anim_weave.append((wx, wy + wave, wr + breath))

    # Extend seamlessly into the FK constant-length organic curling tail!
    ex, ey, _ = anim_weave[-1]
    px_prev, py_prev, _ = anim_weave[-2]
    cur_ang = math.atan2(ey - py_prev, ex - px_prev)
    cur_x, cur_y = ex, ey
    combined_pts = list(anim_weave)
    combined_tvals = list(logo.weave_tvals)
    nb = len(logo.tail_bones)
    for i, (rest_da, bone_len, rad) in enumerate(logo.tail_bones):
        u = (i + 1) / nb
        # Smooth traveling bend wave propagates from root to tip at exact constant length!
        # Gentle slow curl-sway + subtle delayed tip flick (zero stretching or stiffness!)
        bend = (
            math.sin(time_sec * 2.7 - u * 2.6) * (0.012 + 0.048 * u)
            + math.sin(time_sec * 5.4 - u * 4.2) * (0.022 * (u ** 1.4))
        )
        cur_ang += rest_da + bend
        cur_x += math.cos(cur_ang) * bone_len
        cur_y += math.sin(cur_ang) * bone_len
        combined_pts.append((cur_x, cur_y, rad))
        combined_tvals.append(logo.tail_tvals[i])

    # Render unbroken animated body + tail at 2x into reusable scratch & blit 1x
    w_hi = get_layer("logo_weave_hi", lw, lh).subsurface((0, 0, lw, lh))
    _draw_logo_serpent_stroke(
        w_hi,
        combined_pts,
        theme,
        ss,
        t_vals=combined_tvals,
        draw_shadow=True,
        shadow_offset=(1.5, 3.5),
        shadow_alpha=92,
        outline_extra=2.5,
        draw_belly=True,
        tail_bands=True,
        get_layer=get_layer,
        layer_prefix="logo_w",
    )
    screen.blit(pygame.transform.smoothscale(w_hi, (logo.width, logo.height)), (logo_x, logo_y))

    # 3. Cached FRONT letters (I, H, R, N) mask the tail root seamlessly!
    screen.blit(logo.front_layer, (logo_x, logo_y))

    # 4. Animate sculpted serpent 'S' (gentle breathing + subtle head bob!)
    sw_hi = logo.s_box_w * ss
    s_hi = get_layer("logo_s_hi", sw_hi, lh).subsurface((0, 0, sw_hi, lh))
    n_s = len(logo.s_pts)
    head_bob_y = math.sin(time_sec * 2.1 - 0.4) * 2.0 * ss
    anim_s_pts: list[tuple[float, float, float]] = []
    for k, (sx, sy, sr) in enumerate(logo.s_pts):
        u = k / max(1, n_s - 1)  # 0 at bottom-left tip -> 1 at head
        # Bottom stays grounded; upper arch & neck breathe gently with the head bob
        lift = (u ** 1.6) * head_bob_y
        breath_r = math.sin(time_sec * 2.1 - (1.0 - u) * 2.2) * (0.55 * u) * ss
        anim_s_pts.append((sx, sy + lift, sr + breath_r))

    _draw_logo_serpent_stroke(
        s_hi,
        anim_s_pts,
        theme,
        ss,
        t_vals=logo.s_tvals,
        draw_shadow=True,
        shadow_offset=(2.5, 4.5),
        shadow_alpha=125,
        outline_extra=2.8,
        draw_belly=True,
        tail_bands=False,
        get_layer=get_layer,
        layer_prefix="logo_s",
    )

    # 5. Living blinking, glancing viper head!
    hx, hy, hr = anim_s_pts[-1]
    # Natural blink every ~4.4s (smooth 0 -> 1 -> 0 over 170ms)
    bp = time_sec % 4.4
    blink_t = 0.0
    if 4.18 <= bp <= 4.35:
        blink_t = math.sin(((bp - 4.18) / 0.17) * math.pi)
    # Slow mischievous slit-pupil glance
    pupil_shift = math.sin(time_sec * 0.85) * 0.11

    local_tongue = _draw_logo_serpent_head(
        s_hi, hx, hy, hr, theme, ss, blink_t=blink_t, pupil_shift_x=pupil_shift
    )
    screen.blit(pygame.transform.smoothscale(s_hi, (logo.s_box_w, logo.height)), (logo_x, logo_y))
    return (logo_x + local_tongue[0], logo_y + local_tongue[1])


def make_left_scrim(width: int, height: int, color: Color) -> pygame.Surface:
    """Create a smooth directional left-to-right gradient scrim for the title screen."""
    sw = max(64, width // 4)
    sh = max(32, height // 8)
    x = np.linspace(0.0, 1.0, sw, dtype=np.float32)[None, :]
    # Solid velvety left column (~0..20%), smoothly easing to 0% by 66% width
    t = np.clip((x - 0.16) / 0.50, 0.0, 1.0)
    # Smoothstep curve for buttery transition
    alpha_x = 1.0 - (t * t * (3.0 - 2.0 * t))
    alpha = (alpha_x * 232.0).astype(np.uint8)
    rgba = np.zeros((sh, sw, 4), dtype=np.uint8)
    rgba[:, :, 0] = color[0]
    rgba[:, :, 1] = color[1]
    rgba[:, :, 2] = color[2]
    rgba[:, :, 3] = np.broadcast_to(alpha, (sh, sw))
    small = pygame.image.frombuffer(rgba.tobytes(), (sw, sh), "RGBA").convert_alpha()
    return pygame.transform.smoothscale(small, (width, height))


def make_vignette(width: int, height: int, strength: int = 130) -> pygame.Surface:
    """Pre-render a smooth radial edge vignette."""
    # Compute at quarter resolution then smoothscale for instant startup & zero banding
    sw = max(64, width // 4)
    sh = max(64, height // 4)
    y, x = np.ogrid[:sh, :sw]
    nx = (x - (sw - 1) / 2.0) / (sw / 2.0)
    ny = (y - (sh - 1) / 2.0) / (sh / 2.0)
    r = np.sqrt(nx * nx + ny * ny)
    alpha = np.clip((r - 0.52) / 0.88, 0.0, 1.0) ** 1.9
    rgba = np.zeros((sh, sw, 4), dtype=np.uint8)
    rgba[:, :, 3] = (alpha * strength).astype(np.uint8)
    small = pygame.image.frombuffer(rgba.tobytes(), (sw, sh), "RGBA").convert_alpha()
    return pygame.transform.smoothscale(small, (width, height))


def make_scanlines(width: int, height: int, alpha: int = 24) -> pygame.Surface:
    surf = pygame.Surface((width, height), pygame.SRCALPHA)
    for y in range(0, height, 3):
        pygame.draw.line(surf, (0, 0, 0, alpha), (0, y), (width, y), 1)
    return surf


def make_background(width: int, height: int, theme: Theme) -> pygame.Surface:
    """Create a rich textured radial-gradient window backdrop."""
    sw = max(64, width // 4)
    sh = max(64, height // 4)
    y, x = np.ogrid[:sh, :sw]
    nx = (x - sw * 0.5) / (sw * 0.65)
    ny = (y - sh * 0.44) / (sh * 0.65)
    dist = np.clip(np.sqrt(nx * nx + ny * ny), 0.0, 1.0)
    t = 1.0 - dist
    rgb = np.zeros((sh, sw, 3), dtype=np.uint8)
    for i in range(3):
        c_out = float(theme.bg_outer[i])
        c_in = float(theme.bg_outer_accent[i])
        rgb[:, :, i] = np.clip(c_out + (c_in - c_out) * (t ** 1.4), 0, 255).astype(np.uint8)
    small = pygame.image.frombuffer(rgb.tobytes(), (sw, sh), "RGB").convert()
    bg = pygame.transform.smoothscale(small, (width, height))

    # Subtle decorative geometric texture in the outer margin
    if theme.id == "synth":
        grid_s = pygame.Surface((width, height), pygame.SRCALPHA)
        step = 48
        col = (*theme.tile_grid_line, 42)
        for gx in range(0, width, step):
            pygame.draw.line(grid_s, col, (gx, 0), (gx, height), 1)
        for gy in range(0, height, step):
            pygame.draw.line(grid_s, col, (0, gy), (width, gy), 1)
        bg.blit(grid_s, (0, 0))
    elif theme.id == "obsidian":
        # Ultra-fine subtle diagonal grain
        grain = pygame.Surface((width, height), pygame.SRCALPHA)
        step = 64
        for offset in range(-height, width + height, step):
            pygame.draw.line(grain, (255, 255, 255, 6), (offset, 0), (offset - height, height), 1)
        bg.blit(grain, (0, 0))
    elif theme.id == "botanical":
        # Soft atmospheric bokeh leaves/dapples in outer frame
        rng = random.Random(101)
        bokeh = pygame.Surface((width, height), pygame.SRCALPHA)
        for _ in range(18):
            bx = rng.randint(0, width)
            by = rng.randint(0, height)
            br = rng.randint(45, 130)
            pygame.draw.circle(bokeh, (78, 138, 92, 16), (bx, by), br)
        bg.blit(bokeh, (0, 0))
    elif theme.id == "sakura":
        # Soft warm blossom bokeh in outer frame
        rng = random.Random(202)
        bokeh = pygame.Surface((width, height), pygame.SRCALPHA)
        for _ in range(20):
            bx = rng.randint(0, width)
            by = rng.randint(0, height)
            br = rng.randint(36, 115)
            pygame.draw.circle(bokeh, (242, 148, 186, 15), (bx, by), br)
        bg.blit(bokeh, (0, 0))
    elif theme.id == "arctic":
        # Smooth curved aurora ribbons + crisp frost dust
        aurora = pygame.Surface((width, height), pygame.SRCALPHA)
        for i, col in enumerate(((88, 228, 212, 16), (96, 188, 248, 15), (146, 168, 255, 11))):
            pts = [
                (
                    int(-40 + (width + 80) * (k / 16.0)),
                    int(height * (0.18 + i * 0.14) + math.sin(k * 0.45 + i * 1.4) * height * 0.065),
                )
                for k in range(17)
            ]
            pygame.draw.lines(aurora, col, False, pts, width=52)
        rng = random.Random(303)
        for _ in range(28):
            pygame.draw.circle(aurora, (220, 248, 255, rng.randint(18, 42)), (rng.randint(0, width), rng.randint(0, height)), rng.randint(1, 3))
        bg.blit(aurora, (0, 0))
    elif theme.id == "sunset":
        # Warm golden-hour diagonal haze bands
        haze = pygame.Surface((width, height), pygame.SRCALPHA)
        for i in range(5):
            y = int(height * (0.12 + i * 0.18))
            pygame.draw.line(haze, (255, 142, 82, 10 + (4 - i) * 2), (0, y), (width, y - 48), width=42)
        bg.blit(haze, (0, 0))

    vig = make_vignette(width, height, theme.vignette_alpha)
    bg.blit(vig, (0, 0))
    return bg


def make_arena_surface(
    cols: int,
    rows: int,
    tile_size: int,
    theme: Theme,
    show_grid: bool = False,
) -> pygame.Surface:
    """Pre-render the textured checkerboard arena floor with rounded corners and inner polish."""
    w = cols * tile_size
    h = rows * tile_size
    surf = pygame.Surface((w, h), pygame.SRCALPHA)
    rng = random.Random(42)

    for r in range(rows):
        for c in range(cols):
            base = theme.tile_a if (r + c) % 2 == 0 else theme.tile_b
            rect = pygame.Rect(c * tile_size, r * tile_size, tile_size, tile_size)
            pygame.draw.rect(surf, base, rect)

            if theme.organic_details:
                # Subtle organic tufts & speckles on meadow tiles
                if rng.random() < 0.28:
                    gx = rect.x + rng.randint(6, max(7, tile_size - 7))
                    gy = rect.y + rng.randint(8, max(9, tile_size - 6))
                    tuft_col = _lerp_color(base, theme.snake_body_start, 0.16)
                    pygame.draw.line(surf, tuft_col, (gx, gy), (gx - 2, gy - 4), 1)
                    pygame.draw.line(surf, tuft_col, (gx, gy), (gx + 2, gy - 5), 1)
                if rng.random() < 0.22:
                    px = rect.x + rng.randint(4, max(5, tile_size - 5))
                    py = rect.y + rng.randint(4, max(5, tile_size - 5))
                    speck = _lerp_color(base, (255, 250, 220), 0.08)
                    pygame.draw.circle(surf, speck, (px, py), 1)
            elif theme.id in ("synth", "arctic"):
                # Subtle inner tile corner ticks for cyber/crystal feel
                if show_grid:
                    pygame.draw.rect(surf, theme.tile_grid_line, rect, width=1)
                else:
                    corner = (*theme.tile_grid_line, 70)
                    cs = pygame.Surface((tile_size, tile_size), pygame.SRCALPHA)
                    pygame.draw.line(cs, corner, (0, 0), (4, 0), 1)
                    pygame.draw.line(cs, corner, (0, 0), (0, 4), 1)
                    surf.blit(cs, rect.topleft)
            elif theme.id in ("obsidian", "sunset"):
                # Fine hairline stone tile bevel
                if show_grid:
                    pygame.draw.rect(surf, theme.tile_grid_line, rect, width=1)
                else:
                    tint = (255, 240, 200) if theme.id == "obsidian" else (255, 204, 168)
                    hi = _lerp_color(base, tint, 0.04)
                    pygame.draw.line(surf, hi, (rect.x + 2, rect.y + 1), (rect.right - 3, rect.y + 1), 1)

            if show_grid and theme.organic_details:
                grid_s = pygame.Surface((tile_size, tile_size), pygame.SRCALPHA)
                pygame.draw.rect(grid_s, (*theme.tile_grid_line, 90), (0, 0, tile_size, tile_size), width=1)
                surf.blit(grid_s, rect.topleft)

    # Subtle velvety top-down inner lighting gradient (zero hard edges!)
    ly_s = max(32, h // 6)
    lx_s = max(32, w // 6)
    yy, xx = np.ogrid[:ly_s, :lx_s]
    nx = (xx - lx_s * 0.5) / (lx_s * 0.72)
    ny = (yy - ly_s * 0.08) / (ly_s * 0.85)
    l_dist = np.clip(np.sqrt(nx * nx + ny * ny), 0.0, 1.0)
    l_alpha = ((1.0 - l_dist) ** 2.2) * 26.0
    l_rgba = np.zeros((ly_s, lx_s, 4), dtype=np.uint8)
    l_rgba[:, :, 0] = 255
    l_rgba[:, :, 1] = 255
    l_rgba[:, :, 2] = 242
    l_rgba[:, :, 3] = l_alpha.astype(np.uint8)
    light_small = pygame.image.frombuffer(l_rgba.tobytes(), (lx_s, ly_s), "RGBA").convert_alpha()
    surf.blit(pygame.transform.smoothscale(light_small, (w, h)), (0, 0))

    # Smooth soft inner vignette around arena perimeter (no harsh step rectangles)
    e_alpha = np.zeros((ly_s, lx_s), dtype=np.float32)
    dx_edge = np.minimum(xx, (lx_s - 1) - xx) / max(1.0, lx_s * 0.14)
    dy_edge = np.minimum(yy, (ly_s - 1) - yy) / max(1.0, ly_s * 0.14)
    edge_t = np.clip(np.minimum(dx_edge, dy_edge), 0.0, 1.0)
    e_alpha = ((1.0 - edge_t) ** 1.8) * 62.0
    e_rgba = np.zeros((ly_s, lx_s, 4), dtype=np.uint8)
    e_rgba[:, :, 3] = e_alpha.astype(np.uint8)
    edge_small = pygame.image.frombuffer(e_rgba.tobytes(), (lx_s, ly_s), "RGBA").convert_alpha()
    surf.blit(pygame.transform.smoothscale(edge_small, (w, h)), (0, 0))

    # Mask to soft anti-aliased rounded corners
    surf.blit(make_rounded_mask(w, h, radius=14), (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    return surf


def _supersample_done(hi: pygame.Surface, target_size: int) -> pygame.Surface:
    return pygame.transform.smoothscale(hi, (target_size, target_size))


def make_regular_food_sprite(variant: str, tile_size: int, theme: Theme) -> pygame.Surface:
    """Create a 4x supersampled crisp sprite for regular edible tiers (tier1/tier2/tier3)."""
    if variant == "tier1":
        return make_food_sprite(FoodKind.APPLE, tile_size, theme)

    size = max(24, int(tile_size * 1.15))
    scale = 4
    s = size * scale
    hi = pygame.Surface((s, s), pygame.SRCALPHA)
    cx = s / 2.0
    cy = s / 2.0
    r = s * 0.31

    if theme.food_shape == "apple":
        if variant == "tier2":
            # Glossy twin cherries (+20) with curving stems & fresh leaf
            c1 = (int(cx - r * 0.50), int(cy + r * 0.36))
            c2 = (int(cx + r * 0.50), int(cy + r * 0.40))
            cr = int(r * 0.66)
            pygame.draw.ellipse(hi, (0, 0, 0, 68), (cx - r * 1.06, cy + r * 0.80, r * 2.12, r * 0.44))
            # Curved stems joining at top
            stem_w = max(3, int(scale * 1.9))
            top = (cx + r * 0.04, cy - r * 1.04)
            pygame.draw.lines(hi, theme.apple_stem, False, [c1, (cx - r * 0.36, cy - r * 0.40), top], width=stem_w)
            pygame.draw.lines(hi, theme.apple_stem, False, [c2, (cx + r * 0.38, cy - r * 0.36), top], width=stem_w)
            # Crisp small leaf
            leaf_pts = [
                top,
                (top[0] + r * 0.64, top[1] - r * 0.24),
                (top[0] + r * 0.94, top[1] + r * 0.22),
                (top[0] + r * 0.30, top[1] + r * 0.26),
            ]
            pygame.draw.polygon(hi, theme.apple_leaf, leaf_pts)
            # Glossy twin cherry berries
            berry_dark = _lerp_color(theme.apple_dark, (118, 12, 46), 0.45)
            berry_main = _lerp_color(theme.apple_main, (220, 38, 108), 0.38)
            for bx, by in (c1, c2):
                pygame.draw.circle(hi, berry_dark, (bx, by + int(r * 0.06)), cr)
                pygame.draw.circle(hi, berry_main, (bx, by), int(cr * 0.88))
                pygame.draw.ellipse(hi, (255, 214, 224), (bx - cr * 0.52, by - cr * 0.52, cr * 0.44, cr * 0.56))
                pygame.draw.circle(hi, (255, 248, 250), (int(bx - cr * 0.30), int(by - cr * 0.34)), max(2, int(cr * 0.16)))
        else:
            # Big juicy watermelon slice (+35), visibly fullest tier
            pygame.draw.ellipse(hi, (0, 0, 0, 70), (cx - r * 1.12, cy + r * 0.72, r * 2.24, r * 0.48))
            rind_col = (46, 158, 86) if theme.id == "botanical" else (112, 192, 134)
            rind_dark = (26, 102, 54)
            pith_col = (244, 246, 228)
            flesh_col = (255, 88, 108)
            flesh_dark = (206, 48, 72)

            def _arc_pts(radius_x: float, radius_y: float, y_off: float, steps: int = 20) -> list[tuple[float, float]]:
                pts_a: list[tuple[float, float]] = []
                for i in range(steps + 1):
                    ang = 0.06 * math.pi + (0.88 * math.pi) * (i / steps)
                    pts_a.append((cx + math.cos(ang) * radius_x, cy + y_off + math.sin(ang) * radius_y))
                return pts_a

            rind_pts = _arc_pts(r * 1.32, r * 1.56, -r * 0.68)
            pith_pts = _arc_pts(r * 1.14, r * 1.32, -r * 0.68)
            flesh_pts = _arc_pts(r * 1.00, r * 1.14, -r * 0.68)

            pygame.draw.polygon(hi, rind_dark, rind_pts)
            pygame.draw.polygon(hi, rind_col, _arc_pts(r * 1.25, r * 1.46, -r * 0.69))
            pygame.draw.polygon(hi, pith_col, pith_pts)
            pygame.draw.polygon(hi, flesh_dark, flesh_pts)
            pygame.draw.polygon(hi, flesh_col, _arc_pts(r * 0.93, r * 1.04, -r * 0.70))
            # Glossy flat cut top edge
            pygame.draw.line(hi, (255, 204, 212), (cx - r * 0.86, cy - r * 0.44), (cx + r * 0.86, cy - r * 0.44), max(4, int(scale * 2.0)))
            # Tiny dark melon seeds across juicy slice
            for sx, sy in ((-0.46, -0.10), (0.0, 0.04), (0.46, -0.10), (-0.24, -0.22), (0.24, -0.22)):
                pygame.draw.ellipse(hi, (42, 22, 28), (cx + sx * r - r * 0.07, cy + sy * r - r * 0.11, r * 0.14, r * 0.22))

    elif theme.food_shape == "orb":
        if variant == "tier2":
            # Glowing hex energy cell (+20)
            col_main = theme.portal_a if theme.id == "synth" else (255, 148, 72)
            col_dark = _lerp_color(col_main, (16, 18, 42), 0.56)
            col_hi = _lerp_color(col_main, (255, 255, 255), 0.55)
            outer = [
                (cx + math.cos(math.pi / 6 + i * math.pi / 3) * r * 1.14,
                 cy + math.sin(math.pi / 6 + i * math.pi / 3) * r * 1.14)
                for i in range(6)
            ]
            inner = [
                (cx + math.cos(math.pi / 6 + i * math.pi / 3) * r * 0.64,
                 cy + math.sin(math.pi / 6 + i * math.pi / 3) * r * 0.64)
                for i in range(6)
            ]
            pygame.draw.polygon(hi, col_dark, outer)
            pygame.draw.polygon(hi, col_main, outer, width=max(4, scale * 2))
            pygame.draw.polygon(hi, col_main, inner)
            pygame.draw.polygon(hi, col_hi, outer, width=max(2, scale))
            pygame.draw.circle(hi, (255, 255, 255), (int(cx - r * 0.14), int(cy - r * 0.14)), max(3, int(r * 0.20)))
        else:
            # Radiant nova diamond (+35), biggest energetic beacon
            col_main = theme.portal_b if theme.id == "synth" else (255, 224, 92)
            col_hi = _lerp_color(col_main, (255, 255, 255), 0.62)
            col_dark = _lerp_color(col_main, (32, 10, 48), 0.52)
            outer = [(cx, cy - r * 1.28), (cx + r * 1.22, cy), (cx, cy + r * 1.28), (cx - r * 1.22, cy)]
            mid = [(cx, cy - r * 0.92), (cx + r * 0.86, cy), (cx, cy + r * 0.92), (cx - r * 0.86, cy)]
            inner = [(cx, cy - r * 0.44), (cx + r * 0.40, cy), (cx, cy + r * 0.44), (cx - r * 0.40, cy)]
            pygame.draw.polygon(hi, col_dark, outer)
            pygame.draw.polygon(hi, col_main, mid)
            pygame.draw.polygon(hi, (255, 255, 255), inner)
            pygame.draw.polygon(hi, col_hi, outer, width=max(3, scale * 2))
            # Corner sparkle ticks
            tick = r * 0.28
            for tx, ty in ((cx - r * 0.98, cy - r * 0.96), (cx + r * 0.98, cy - r * 0.96)):
                pygame.draw.line(hi, col_hi, (tx - tick * 0.5, ty), (tx + tick * 0.5, ty), max(2, scale))
                pygame.draw.line(hi, col_hi, (tx, ty - tick * 0.5), (tx, ty + tick * 0.5), max(2, scale))
    else:
        # Faceted jewel family ("gem": Obsidian, Arctic)
        pygame.draw.ellipse(hi, (0, 0, 0, 74), (cx - r * 0.82, cy + r * 0.74, r * 1.64, r * 0.46))
        if variant == "tier2":
            # Full faceted emerald / jade marquise shard (+20)
            col_main = (62, 214, 156) if theme.id == "obsidian" else (96, 238, 224)
            col_dark = _lerp_color(col_main, (8, 42, 34), 0.55)
            col_hi = _lerp_color(col_main, (240, 255, 248), 0.65)
            outer = [
                (cx, cy - r * 1.22),
                (cx + r * 0.94, cy - r * 0.12),
                (cx, cy + r * 1.16),
                (cx - r * 0.94, cy - r * 0.12),
            ]
            inner = [
                (cx, cy - r * 0.68),
                (cx + r * 0.48, cy - r * 0.08),
                (cx, cy + r * 0.62),
                (cx - r * 0.48, cy - r * 0.08),
            ]
            pygame.draw.polygon(hi, col_dark, outer)
            pygame.draw.polygon(hi, col_main, outer)
            pygame.draw.polygon(hi, col_dark, [outer[1], outer[2], inner[2], inner[1]])
            pygame.draw.polygon(hi, col_hi, [outer[0], outer[3], inner[3], inner[0]])
            pygame.draw.polygon(hi, _lerp_color(col_main, col_hi, 0.55), inner)
            pygame.draw.polygon(hi, theme.golden_main if theme.id == "obsidian" else (210, 252, 255), outer, width=max(3, scale * 2))
        else:
            # Grand royal octagonal amethyst / sapphire jewel (+35)
            col_main = (186, 108, 252) if theme.id == "obsidian" else (142, 162, 255)
            col_dark = _lerp_color(col_main, (26, 12, 54), 0.58)
            col_hi = _lerp_color(col_main, (250, 242, 255), 0.66)
            outer = [
                (cx + math.cos(math.pi / 8 + i * math.pi / 4) * r * 1.24,
                 cy + math.sin(math.pi / 8 + i * math.pi / 4) * r * 1.24)
                for i in range(8)
            ]
            inner = [
                (cx + math.cos(math.pi / 8 + i * math.pi / 4) * r * 0.66,
                 cy + math.sin(math.pi / 8 + i * math.pi / 4) * r * 0.66)
                for i in range(8)
            ]
            pygame.draw.polygon(hi, col_dark, outer)
            pygame.draw.polygon(hi, col_main, outer)
            for i in range(8):
                j = (i + 1) % 8
                if i in (0, 1, 2, 3):
                    pygame.draw.polygon(hi, col_dark, [outer[i], outer[j], inner[j], inner[i]])
                elif i in (5, 6):
                    pygame.draw.polygon(hi, _lerp_color(col_main, col_hi, 0.42), [outer[i], outer[j], inner[j], inner[i]])
            pygame.draw.polygon(hi, col_hi, inner)
            pygame.draw.polygon(hi, theme.golden_main if theme.id == "obsidian" else (232, 244, 255), outer, width=max(3, scale * 2))

    return _supersample_done(hi, size)


def make_food_sprite(kind: FoodKind, tile_size: int, theme: Theme) -> pygame.Surface:
    """Create a 4x supersampled crisp collectible sprite."""
    size = max(24, int(tile_size * 1.15))
    scale = 4
    s = size * scale
    hi = pygame.Surface((s, s), pygame.SRCALPHA)
    cx = s / 2.0
    cy = s / 2.0
    r = s * 0.31

    if kind == FoodKind.APPLE:
        if theme.food_shape == "apple":
            # Soft contact shadow baked slightly beneath
            pygame.draw.ellipse(hi, (0, 0, 0, 68), (cx - r * 0.78, cy + r * 0.62, r * 1.56, r * 0.56))
            # Plump dual-lobe apple body
            pygame.draw.circle(hi, theme.apple_dark, (int(cx - r * 0.25), int(cy + r * 0.08)), int(r * 0.86))
            pygame.draw.circle(hi, theme.apple_dark, (int(cx + r * 0.25), int(cy + r * 0.08)), int(r * 0.86))
            pygame.draw.circle(hi, theme.apple_main, (int(cx - r * 0.22), int(cy - r * 0.02)), int(r * 0.78))
            pygame.draw.circle(hi, theme.apple_main, (int(cx + r * 0.22), int(cy - r * 0.02)), int(r * 0.78))
            # Bottom dimple blend
            pygame.draw.ellipse(hi, theme.apple_dark, (cx - r * 0.36, cy + r * 0.56, r * 0.72, r * 0.28))
            # Glossy crescent highlight
            pygame.draw.ellipse(hi, theme.apple_highlight, (cx - r * 0.56, cy - r * 0.42, r * 0.42, r * 0.62))
            pygame.draw.circle(hi, (255, 236, 232), (int(cx - r * 0.38), int(cy - r * 0.35)), int(r * 0.14))
            # Stem
            stem_pts = [
                (cx - r * 0.04, cy - r * 0.55),
                (cx + r * 0.08, cy - r * 1.05),
                (cx + r * 0.22, cy - r * 1.02),
                (cx + r * 0.08, cy - r * 0.55),
            ]
            pygame.draw.polygon(hi, theme.apple_stem, stem_pts)
            # Crisp leaf
            leaf_pts = [
                (cx + r * 0.08, cy - r * 0.82),
                (cx + r * 0.58, cy - r * 1.18),
                (cx + r * 0.92, cy - r * 0.78),
                (cx + r * 0.44, cy - r * 0.56),
            ]
            pygame.draw.polygon(hi, theme.apple_leaf, leaf_pts)
            pygame.draw.line(
                hi,
                _lerp_color(theme.apple_leaf, (22, 68, 32), 0.55),
                (cx + r * 0.14, cy - r * 0.80),
                (cx + r * 0.70, cy - r * 0.82),
                max(2, scale),
            )
        elif theme.food_shape == "orb":
            # Cyber energy orb with twin rings
            pygame.draw.circle(hi, theme.apple_dark, (int(cx), int(cy)), int(r * 0.96))
            pygame.draw.circle(hi, theme.apple_main, (int(cx), int(cy)), int(r * 0.78))
            pygame.draw.circle(hi, theme.apple_highlight, (int(cx - r * 0.18), int(cy - r * 0.2)), int(r * 0.34))
            pygame.draw.circle(hi, (255, 255, 255), (int(cx - r * 0.22), int(cy - r * 0.24)), int(r * 0.16))
            pygame.draw.circle(hi, theme.apple_stem, (int(cx), int(cy)), int(r * 1.12), width=max(3, int(scale * 1.8)))
        else:
            # Faceted ruby gem for Obsidian Gold
            pygame.draw.ellipse(hi, (0, 0, 0, 75), (cx - r * 0.7, cy + r * 0.68, r * 1.4, r * 0.48))
            outer = [
                (cx, cy - r * 1.05),
                (cx + r * 0.92, cy - r * 0.18),
                (cx + r * 0.62, cy + r * 0.82),
                (cx - r * 0.62, cy + r * 0.82),
                (cx - r * 0.92, cy - r * 0.18),
            ]
            inner = [
                (cx, cy - r * 0.56),
                (cx + r * 0.50, cy - r * 0.10),
                (cx + r * 0.32, cy + r * 0.46),
                (cx - r * 0.32, cy + r * 0.46),
                (cx - r * 0.50, cy - r * 0.10),
            ]
            pygame.draw.polygon(hi, theme.apple_dark, outer)
            pygame.draw.polygon(hi, theme.apple_main, outer, width=0)
            pygame.draw.polygon(hi, theme.apple_dark, [outer[2], outer[3], inner[3], inner[2]])
            pygame.draw.polygon(hi, theme.apple_dark, [outer[1], outer[2], inner[2], inner[1]])
            pygame.draw.polygon(hi, _lerp_color(theme.apple_main, theme.apple_highlight, 0.42), [outer[0], outer[4], inner[4], inner[0]])
            pygame.draw.polygon(hi, _lerp_color(theme.apple_main, theme.apple_highlight, 0.65), inner)
            pygame.draw.polygon(hi, theme.golden_main, outer, width=max(3, scale * 2))

    elif kind == FoodKind.GOLDEN:
        # Radiant 8-point starfruit / golden crown berry
        pygame.draw.ellipse(hi, (0, 0, 0, 68), (cx - r * 0.72, cy + r * 0.68, r * 1.44, r * 0.46))
        pts: list[tuple[float, float]] = []
        for i in range(10):
            ang = -math.pi / 2 + i * (math.pi / 5)
            rad = r * (1.08 if i % 2 == 0 else 0.56)
            pts.append((cx + math.cos(ang) * rad, cy + math.sin(ang) * rad))
        pygame.draw.polygon(hi, theme.golden_dark, pts)
        inner_pts = [
            (cx + (px - cx) * 0.80, cy + (py - cy) * 0.80) for px, py in pts
        ]
        pygame.draw.polygon(hi, theme.golden_main, inner_pts)
        pygame.draw.circle(hi, theme.golden_highlight, (int(cx - r * 0.16), int(cy - r * 0.16)), int(r * 0.28))
        pygame.draw.polygon(hi, (255, 250, 220), pts, width=max(2, scale))

    elif kind in (FoodKind.CHRONO, FoodKind.HASTE):
        is_haste = kind == FoodKind.HASTE
        col = _lerp_color(theme.chrono_color, (232, 62, 108), 0.58) if is_haste else theme.chrono_color
        dark = _lerp_color(col, (48, 14, 58) if is_haste else (16, 48, 92), 0.55)
        face = (248, 224, 240) if is_haste else (232, 248, 255)
        pygame.draw.ellipse(hi, (0, 0, 0, 65), (cx - r * 0.72, cy + r * 0.65, r * 1.44, r * 0.46))
        pygame.draw.circle(hi, dark, (int(cx), int(cy)), int(r * 0.96))
        pygame.draw.circle(hi, col, (int(cx), int(cy)), int(r * 0.80))
        pygame.draw.circle(hi, face, (int(cx), int(cy)), int(r * 0.56))
        # Crisp clock hands
        w = max(4, int(scale * 2.2))
        pygame.draw.line(hi, dark, (cx, cy), (cx, cy - r * 0.40), w)
        pygame.draw.line(hi, dark, (cx, cy), (cx + r * 0.30, cy + r * 0.12), w)
        pygame.draw.circle(hi, dark, (int(cx), int(cy)), max(3, int(r * 0.11)))
        if is_haste:
            _draw_cursed_crack(hi, cx, cy, r, scale)

    elif kind == FoodKind.SHIELD:
        col = theme.shield_color
        dark = _lerp_color(col, (16, 46, 76), 0.58)
        pygame.draw.ellipse(hi, (0, 0, 0, 65), (cx - r * 0.72, cy + r * 0.7, r * 1.44, r * 0.44))
        shield_pts = [
            (cx, cy - r * 1.05),
            (cx + r * 0.88, cy - r * 0.64),
            (cx + r * 0.74, cy + r * 0.28),
            (cx, cy + r * 1.05),
            (cx - r * 0.74, cy + r * 0.28),
            (cx - r * 0.88, cy - r * 0.64),
        ]
        pygame.draw.polygon(hi, dark, shield_pts)
        inner_s = [(cx + (px - cx) * 0.80, cy + (py - cy) * 0.80) for px, py in shield_pts]
        pygame.draw.polygon(hi, col, inner_s)
        # Left sheen half
        sheen = [inner_s[0], (cx, cy + r * 0.84), inner_s[4], inner_s[5]]
        pygame.draw.polygon(hi, _lerp_color(col, (255, 255, 255), 0.46), sheen)
        pygame.draw.polygon(hi, (240, 252, 255), shield_pts, width=max(3, int(scale * 1.4)))

    elif kind in (FoodKind.GHOST, FoodKind.INVERT):
        is_invert = kind == FoodKind.INVERT
        col = _lerp_color(theme.ghost_tint, (192, 92, 232), 0.48) if is_invert else theme.ghost_tint
        dark = _lerp_color(col, (48, 18, 66) if is_invert else (48, 36, 92), 0.52)
        pygame.draw.ellipse(hi, (0, 0, 0, 52), (cx - r * 0.65, cy + r * 0.74, r * 1.3, r * 0.4))
        # Cute stylized phantom silhouette
        pygame.draw.circle(hi, col, (int(cx), int(cy - r * 0.16)), int(r * 0.76))
        body_rect = pygame.Rect(int(cx - r * 0.76), int(cy - r * 0.16), int(r * 1.52), int(r * 0.86))
        pygame.draw.rect(hi, col, body_rect)
        # Wavy skirt
        for i in range(3):
            wx = cx - r * 0.50 + i * r * 0.50
            pygame.draw.circle(hi, col, (int(wx), int(cy + r * 0.68)), int(r * 0.26))
        # Eyes (crimson glint for cursed Invert phantom)
        er = int(r * 0.16)
        eye_col = (196, 28, 92) if is_invert else dark
        pygame.draw.circle(hi, eye_col, (int(cx - r * 0.28), int(cy - r * 0.18)), er)
        pygame.draw.circle(hi, eye_col, (int(cx + r * 0.28), int(cy - r * 0.18)), er)
        pygame.draw.circle(hi, (255, 255, 255), (int(cx - r * 0.32), int(cy - r * 0.23)), max(2, er // 2))
        pygame.draw.circle(hi, (255, 255, 255), (int(cx + r * 0.24), int(cy - r * 0.23)), max(2, er // 2))
        if is_invert:
            _draw_cursed_crack(hi, cx, cy + r * 0.08, r, scale)

    elif kind == FoodKind.SHRINK:
        _draw_tonic_vial(
            hi,
            cx,
            cy,
            r,
            scale,
            liquid=(82, 242, 198),
            deep=(18, 96, 86),
            glass=(224, 255, 246),
            cork=(196, 148, 96),
            highlight=(176, 255, 232),
            chevron_up=False,
        )

    elif kind == FoodKind.BLOAT:
        _draw_tonic_vial(
            hi,
            cx,
            cy,
            r,
            scale,
            liquid=(86, 206, 196),
            deep=(46, 16, 66),
            glass=(228, 206, 248),
            cork=(112, 68, 126),
            highlight=(208, 148, 255),
            chevron_up=True,
            cursed_crack=True,
        )

    elif kind == FoodKind.CURSED:
        return make_cursed_food_sprite("tier1", tile_size, theme)

    return _supersample_done(hi, size)


def _draw_tonic_vial(
    hi: pygame.Surface,
    cx: float,
    cy: float,
    r: float,
    scale: int,
    *,
    liquid: Color,
    deep: Color,
    glass: Color,
    cork: Color,
    highlight: Color,
    chevron_up: bool,
    cursed_crack: bool = False,
) -> None:
    """Draw a supersampled potion vial with directional trim/bloat chevrons."""
    pygame.draw.ellipse(hi, (0, 0, 0, 62), (cx - r * 0.68, cy + r * 0.72, r * 1.36, r * 0.42))
    pygame.draw.rect(hi, cork, (cx - r * 0.26, cy - r * 1.06, r * 0.52, r * 0.32), border_radius=int(r * 0.10))
    pygame.draw.rect(hi, glass, (cx - r * 0.30, cy - r * 0.78, r * 0.60, r * 0.34), border_radius=int(r * 0.08))
    pygame.draw.rect(hi, deep, (cx - r * 0.34, cy - r * 0.76, r * 0.68, r * 0.14), border_radius=int(r * 0.06))
    bulb_cy = cy + r * 0.20
    bulb_r = r * 0.80
    pygame.draw.circle(hi, deep, (int(cx), int(bulb_cy)), int(bulb_r * 1.08))
    pygame.draw.circle(hi, liquid, (int(cx), int(bulb_cy)), int(bulb_r * 0.92))
    pygame.draw.circle(hi, highlight, (int(cx - r * 0.22), int(bulb_cy - r * 0.20)), int(bulb_r * 0.36))
    pygame.draw.circle(hi, (255, 255, 255), (int(cx - r * 0.28), int(bulb_cy - r * 0.26)), max(2, int(bulb_r * 0.16)))
    cw = max(4, int(scale * 2.0))
    tip_dir = -1.0 if chevron_up else 1.0
    for dy in (-0.06, 0.26):
        yy = bulb_cy + r * dy
        pygame.draw.lines(
            hi,
            deep,
            False,
            [
                (cx - r * 0.30, yy - tip_dir * r * 0.14),
                (cx, yy + tip_dir * r * 0.14),
                (cx + r * 0.30, yy - tip_dir * r * 0.14),
            ],
            width=cw,
        )
    if cursed_crack:
        _draw_cursed_crack(hi, cx, bulb_cy, r, scale)


def _draw_cursed_crack(hi: pygame.Surface, cx: float, cy: float, r: float, scale: int) -> None:
    """Draw a crisp 4x-supersampled dark-obsidian fracture with a glowing crimson vein."""
    crack = [
        (cx + r * 0.56, cy - r * 0.42),
        (cx + r * 0.24, cy - r * 0.12),
        (cx + r * 0.42, cy + r * 0.10),
        (cx + r * 0.14, cy + r * 0.46),
    ]
    spur = [(cx + r * 0.24, cy - r * 0.12), (cx + r * 0.04, cy - r * 0.22)]
    pygame.draw.lines(hi, (28, 8, 36, 225), False, crack, width=max(4, int(scale * 1.4)))
    pygame.draw.lines(hi, (28, 8, 36, 210), False, spur, width=max(3, int(scale * 1.0)))
    pygame.draw.lines(hi, (242, 48, 128, 225), False, crack, width=max(2, int(scale * 0.65)))


def make_cursed_food_sprite(variant: str, tile_size: int, theme: Theme) -> pygame.Surface:
    """Create a glossy, alluring yet unmistakably cursed twin of any regular edible variant."""
    base = make_regular_food_sprite(variant, tile_size, theme).copy().convert_alpha()
    w, h = base.get_size()
    rgb = pygame.surfarray.pixels3d(base)

    # Preserve silky anti-aliased edges and bright specular sparkle while shifting
    # midtones into alluring, forbidden dark-berry/violet-tainted hues.
    orig_r = rgb[:, :, 0].astype(np.float32)
    orig_g = rgb[:, :, 1].astype(np.float32)
    orig_b = rgb[:, :, 2].astype(np.float32)
    lum = 0.299 * orig_r + 0.587 * orig_g + 0.114 * orig_b

    taint_r = np.clip(orig_r * 0.66 + 26.0, 0, 255)
    taint_g = np.clip(orig_g * 0.36 + 4.0, 0, 255)
    taint_b = np.clip(orig_b * 0.78 + 52.0, 0, 255)

    keep = np.where(lum > 190.0, 0.88, 0.46).astype(np.float32)
    rgb[:, :, 0] = np.clip(orig_r * keep + taint_r * (1.0 - keep), 0, 255).astype(np.uint8)
    rgb[:, :, 1] = np.clip(orig_g * keep + taint_g * (1.0 - keep), 0, 255).astype(np.uint8)
    rgb[:, :, 2] = np.clip(orig_b * keep + taint_b * (1.0 - keep), 0, 255).astype(np.uint8)
    del rgb

    # Overlay a 4x-supersampled forked dark-obsidian + crimson fissure (zero jagged pixels!)
    scale = 4
    hi = pygame.Surface((w * scale, h * scale), pygame.SRCALPHA)
    cx, cy = w * scale * 0.54, h * scale * 0.54
    s = min(w, h) * scale * 0.21
    crack = [
        (cx - s * 0.68, cy - s * 0.44),
        (cx - s * 0.12, cy - s * 0.06),
        (cx + s * 0.16, cy + s * 0.12),
        (cx + s * 0.62, cy + s * 0.56),
    ]
    spur = [(cx - s * 0.12, cy - s * 0.06), (cx - s * 0.42, cy + s * 0.22)]
    pygame.draw.lines(hi, (24, 6, 32, 230), False, crack, width=max(5, int(scale * 1.45)))
    pygame.draw.lines(hi, (24, 6, 32, 210), False, spur, width=max(4, int(scale * 1.05)))
    pygame.draw.lines(hi, (244, 46, 126, 230), False, crack, width=max(2, int(scale * 0.68)))
    pygame.draw.lines(hi, (244, 46, 126, 200), False, spur, width=max(2, int(scale * 0.50)))
    crack_1x = pygame.transform.smoothscale(hi, (w, h))
    # Mask the fissure cleanly to the sprite's opaque body so it never spills outside
    mask = pygame.surfarray.pixels_alpha(base).copy()
    c_alpha = pygame.surfarray.pixels_alpha(crack_1x)
    c_alpha[:] = ((c_alpha.astype(np.float32) * (mask.astype(np.float32) / 255.0))).astype(np.uint8)
    del c_alpha
    base.blit(crack_1x, (0, 0))
    return base


def make_wall_sprite(tile_size: int, theme: Theme) -> pygame.Surface:
    """Create a tactile 4x supersampled beveled 3D obstacle block."""
    scale = 4
    s = tile_size * scale
    hi = pygame.Surface((s, s), pygame.SRCALPHA)
    pad = int(s * 0.08)
    w = s - pad * 2
    rad = int(s * 0.20)
    depth = int(s * 0.16)

    # Drop shadow
    pygame.draw.rect(hi, theme.wall_shadow, (pad + 3, pad + depth // 2 + 4, w, w - 2), border_radius=rad)
    # Extruded side
    pygame.draw.rect(hi, theme.wall_side, (pad, pad + depth, w, w - depth), border_radius=rad)
    # Top face
    top_rect = pygame.Rect(pad, pad, w, w - depth)
    pygame.draw.rect(hi, theme.wall_top, top_rect, border_radius=rad)

    # Theme-specific detail
    if theme.organic_details:
        # Mossy stone highlight & vine tuft
        moss = pygame.Rect(top_rect.x + 4, top_rect.y + 3, int(w * 0.62), int(top_rect.h * 0.36))
        pygame.draw.rect(hi, theme.wall_accent, moss, border_radius=rad // 2)
        pygame.draw.circle(hi, _lerp_color(theme.wall_accent, (220, 255, 190), 0.3), (moss.x + 12, moss.y + 10), 6)
    elif theme.id == "synth":
        pygame.draw.rect(hi, theme.wall_accent, top_rect, width=max(2, scale * 2), border_radius=rad)
        inner = top_rect.inflate(-int(w * 0.38), -int(top_rect.h * 0.38))
        pygame.draw.rect(hi, _lerp_color(theme.wall_top, theme.wall_accent, 0.4), inner, border_radius=rad // 3)
    else:
        pygame.draw.rect(hi, theme.wall_accent, top_rect, width=max(2, scale * 2), border_radius=rad)
        pygame.draw.line(
            hi,
            (255, 240, 200, 90),
            (top_rect.x + rad, top_rect.y + 4),
            (top_rect.right - rad, top_rect.y + 4),
            2,
        )

    return pygame.transform.smoothscale(hi, (tile_size, tile_size))


class SpriteCache:
    """Lazy cache keyed by (theme_id, tile_size, width, height, show_grid)."""

    def __init__(self) -> None:
        self._bg_key: tuple[str, int, int] | None = None
        self.bg: pygame.Surface | None = None
        self.scanlines: pygame.Surface | None = None
        self.menu_scrim: pygame.Surface | None = None
        self._logos: dict[str, TitleLogo] = {}

        self._arena_key: tuple[str, int, int, int, bool] | None = None
        self.arena: pygame.Surface | None = None

        self._sprite_key: tuple[str, int] | None = None
        self.foods: dict[FoodKind, pygame.Surface] = {}
        self.glows: dict[FoodKind, pygame.Surface] = {}
        self.regular_foods: dict[str, pygame.Surface] = {}
        self.regular_glows: dict[str, pygame.Surface] = {}
        self.cursed_foods: dict[str, pygame.Surface] = {}
        self.cursed_glow: pygame.Surface | None = None
        self.wall: pygame.Surface | None = None
        self.head_glow: pygame.Surface | None = None
        self.portal_glow_a: pygame.Surface | None = None
        self.portal_glow_b: pygame.Surface | None = None

    def get_title_logo(self, theme: Theme, font_path: str | None) -> TitleLogo:
        cached = self._logos.get(theme.id)
        if cached is not None:
            return cached
        logo = make_title_logo(theme, font_path)
        self._logos[theme.id] = logo
        return logo

    def get_bg(self, width: int, height: int, theme: Theme) -> pygame.Surface:
        key = (theme.id, width, height)
        if self._bg_key != key or self.bg is None:
            self._bg_key = key
            self.bg = make_background(width, height, theme)
            self.scanlines = make_scanlines(width, height, alpha=20) if theme.draw_scanlines else None
            self.menu_scrim = make_left_scrim(width, height, theme.bg_outer)
        return self.bg

    def get_arena(self, cols: int, rows: int, tile_size: int, theme: Theme, show_grid: bool) -> pygame.Surface:
        key = (theme.id, cols, rows, tile_size, show_grid)
        if self._arena_key != key or self.arena is None:
            self._arena_key = key
            self.arena = make_arena_surface(cols, rows, tile_size, theme, show_grid)
        return self.arena

    def ensure_sprites(self, tile_size: int, theme: Theme) -> None:
        key = (theme.id, tile_size)
        if self._sprite_key == key and self.foods:
            return
        self._sprite_key = key
        self.foods = {k: make_food_sprite(k, tile_size, theme) for k in FoodKind}
        self.regular_foods = {
            "tier1": self.foods[FoodKind.APPLE],
            "tier2": make_regular_food_sprite("tier2", tile_size, theme),
            "tier3": make_regular_food_sprite("tier3", tile_size, theme),
        }
        self.cursed_foods = {
            "tier1": make_cursed_food_sprite("tier1", tile_size, theme),
            "tier2": make_cursed_food_sprite("tier2", tile_size, theme),
            "tier3": make_cursed_food_sprite("tier3", tile_size, theme),
        }
        glow_sz = max(48, int(tile_size * 2.5))
        self.glows = {
            FoodKind.APPLE: make_radial_glow(glow_sz, theme.apple_glow[:3], theme.apple_glow[3], 2.4),
            FoodKind.GOLDEN: make_radial_glow(glow_sz, theme.golden_glow[:3], theme.golden_glow[3], 2.1),
            FoodKind.CHRONO: make_radial_glow(glow_sz, theme.chrono_color, 105, 2.2),
            FoodKind.SHIELD: make_radial_glow(glow_sz, theme.shield_color, 110, 2.2),
            FoodKind.GHOST: make_radial_glow(glow_sz, theme.ghost_tint, 105, 2.2),
            FoodKind.SHRINK: make_radial_glow(glow_sz, (82, 242, 198), 118, 2.1),
            FoodKind.CURSED: make_radial_glow(glow_sz, (224, 64, 148), 114, 2.0),
            FoodKind.BLOAT: make_radial_glow(glow_sz, (168, 96, 232), 116, 2.0),
            FoodKind.HASTE: make_radial_glow(glow_sz, (244, 78, 108), 114, 2.0),
            FoodKind.INVERT: make_radial_glow(glow_sz, (192, 82, 238), 114, 2.0),
        }
        self.cursed_glow = self.glows[FoodKind.CURSED]
        if theme.food_shape == "apple":
            t2_col, t3_col = (242, 68, 128), (255, 96, 118)
        elif theme.food_shape == "orb":
            t2_col = theme.portal_a if theme.id == "synth" else (255, 152, 76)
            t3_col = theme.portal_b if theme.id == "synth" else (255, 224, 96)
        else:
            t2_col = (68, 222, 162) if theme.id == "obsidian" else (96, 238, 224)
            t3_col = (192, 114, 255) if theme.id == "obsidian" else (148, 168, 255)
        self.regular_glows = {
            "tier1": self.glows[FoodKind.APPLE],
            "tier2": make_radial_glow(glow_sz, t2_col, 92, 2.3),
            "tier3": make_radial_glow(glow_sz, t3_col, 112, 2.1),
        }
        self.wall = make_wall_sprite(tile_size, theme)
        self.head_glow = make_radial_glow(max(56, int(tile_size * 2.8)), theme.snake_glow[:3], theme.snake_glow[3], 2.5)
        p_sz = max(64, int(tile_size * 3.0))
        self.portal_glow_a = make_radial_glow(p_sz, theme.portal_a, 130, 2.2)
        self.portal_glow_b = make_radial_glow(p_sz, theme.portal_b, 130, 2.2)
