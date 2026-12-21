"""Particles, shockwaves, floating text, screen shake, and ambient atmosphere."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

import pygame

Color = tuple[int, int, int]


@dataclass
class Particle:
    x: float
    y: float
    vx: float
    vy: float
    radius: float
    color: Color
    age: float
    life: float
    gravity: float = 0.0
    drag: float = 0.94
    glow: bool = False
    kind: str = "circle"  # "circle", "spark", "leaf"
    angle: float = 0.0
    spin: float = 0.0


@dataclass
class Shockwave:
    x: float
    y: float
    radius: float
    max_radius: float
    color: Color
    age: float
    life: float
    width: int = 3


@dataclass
class FloatingText:
    x: float
    y: float
    text: str
    color: Color
    age: float
    life: float
    scale: float = 1.0


@dataclass
class AmbientMote:
    x: float
    y: float
    vx: float
    vy: float
    radius: float
    phase: float
    speed: float
    color_idx: int


class EffectsManager:
    """Manages game-feel juice effects independently of simulation logic."""

    def __init__(self, width: int = 1200, height: int = 820) -> None:
        self.width = width
        self.height = height
        self.rng = random.Random()
        self.particles: list[Particle] = []
        self.shockwaves: list[Shockwave] = []
        self.texts: list[FloatingText] = []
        self.motes: list[AmbientMote] = []

        self.shake_mag = 0.0
        self.shake_x = 0.0
        self.shake_y = 0.0
        self.flash_alpha = 0.0
        self.flash_color: Color = (255, 255, 255)
        self.hitstop_timer = 0.0
        self.eat_punch = 0.0  # 0..1 brief head scale pop

        self._init_motes(34)

    def resize(self, width: int, height: int) -> None:
        self.width = width
        self.height = height

    def _init_motes(self, count: int) -> None:
        self.motes = [
            AmbientMote(
                x=self.rng.uniform(0, self.width),
                y=self.rng.uniform(0, self.height),
                vx=self.rng.uniform(-14, 14),
                vy=self.rng.uniform(-22, -6),
                radius=self.rng.uniform(1.4, 3.2),
                phase=self.rng.uniform(0, math.tau),
                speed=self.rng.uniform(1.0, 2.4),
                color_idx=i,
            )
            for i in range(count)
        ]

    def clear_gameplay(self) -> None:
        self.particles.clear()
        self.shockwaves.clear()
        self.texts.clear()
        self.shake_mag = 0.0
        self.flash_alpha = 0.0
        self.hitstop_timer = 0.0
        self.eat_punch = 0.0

    def add_shake(self, amount: float) -> None:
        self.shake_mag = min(18.0, max(self.shake_mag, amount))

    def add_flash(self, color: Color, alpha: float = 90.0) -> None:
        self.flash_color = color
        self.flash_alpha = max(self.flash_alpha, alpha)

    def add_hitstop(self, seconds: float) -> None:
        self.hitstop_timer = max(self.hitstop_timer, seconds)

    def trigger_eat_punch(self, strength: float = 1.0) -> None:
        self.eat_punch = max(self.eat_punch, min(1.4, strength))

    def spawn_burst(
        self,
        x: float,
        y: float,
        color: Color,
        count: int = 16,
        speed_min: float = 60.0,
        speed_max: float = 220.0,
        radius_min: float = 2.5,
        radius_max: float = 6.0,
        life_min: float = 0.32,
        life_max: float = 0.72,
        gravity: float = 210.0,
        glow: bool = False,
        kind: str = "circle",
    ) -> None:
        for _ in range(count):
            ang = self.rng.uniform(0, math.tau)
            spd = self.rng.uniform(speed_min, speed_max)
            self.particles.append(
                Particle(
                    x=x,
                    y=y,
                    vx=math.cos(ang) * spd,
                    vy=math.sin(ang) * spd,
                    radius=self.rng.uniform(radius_min, radius_max),
                    color=color,
                    age=0.0,
                    life=self.rng.uniform(life_min, life_max),
                    gravity=gravity,
                    drag=0.93,
                    glow=glow,
                    kind=kind,
                    angle=self.rng.uniform(0, math.tau),
                    spin=self.rng.uniform(-8.0, 8.0),
                )
            )

    def spawn_shockwave(
        self,
        x: float,
        y: float,
        max_radius: float,
        color: Color,
        life: float = 0.42,
        width: int = 3,
    ) -> None:
        self.shockwaves.append(
            Shockwave(x=x, y=y, radius=8.0, max_radius=max_radius, color=color, age=0.0, life=life, width=width)
        )

    def spawn_text(self, x: float, y: float, text: str, color: Color, scale: float = 1.0, life: float = 0.95) -> None:
        self.texts.append(FloatingText(x=x, y=y, text=text, color=color, age=0.0, life=life, scale=scale))

    def update(self, dt: float) -> bool:
        """Advance FX. Returns True if hit-stop is currently active (caller should pause sim)."""
        # Always decay shake & flash nicely
        if self.shake_mag > 0.15:
            self.shake_x = self.rng.uniform(-self.shake_mag, self.shake_mag)
            self.shake_y = self.rng.uniform(-self.shake_mag, self.shake_mag)
            self.shake_mag *= max(0.0, 1.0 - dt * 13.0)
        else:
            self.shake_mag = 0.0
            self.shake_x = 0.0
            self.shake_y = 0.0

        if self.flash_alpha > 0.5:
            self.flash_alpha = max(0.0, self.flash_alpha - dt * 320.0)
        else:
            self.flash_alpha = 0.0

        if self.eat_punch > 0:
            self.eat_punch = max(0.0, self.eat_punch - dt * 5.2)

        # Ambient floating motes
        for m in self.motes:
            m.phase += dt * m.speed
            m.x += (m.vx + math.sin(m.phase) * 10.0) * dt
            m.y += m.vy * dt
            if m.y < -12:
                m.y = self.height + 10
                m.x = self.rng.uniform(0, self.width)
            if m.x < -12:
                m.x = self.width + 10
            elif m.x > self.width + 12:
                m.x = -10

        # Particles
        drag_pow = dt * 60.0
        alive_p: list[Particle] = []
        for p in self.particles:
            p.age += dt
            if p.age >= p.life:
                continue
            damp = p.drag ** drag_pow
            p.vx *= damp
            p.vy = p.vy * damp + p.gravity * dt
            p.x += p.vx * dt
            p.y += p.vy * dt
            p.angle += p.spin * dt
            alive_p.append(p)
        self.particles = alive_p

        # Shockwaves
        alive_s: list[Shockwave] = []
        for s in self.shockwaves:
            s.age += dt
            if s.age >= s.life:
                continue
            t = s.age / s.life
            # Ease-out cubic
            eased = 1.0 - (1.0 - t) ** 3
            s.radius = 8.0 + (s.max_radius - 8.0) * eased
            alive_s.append(s)
        self.shockwaves = alive_s

        # Floating texts
        alive_t: list[FloatingText] = []
        for ft in self.texts:
            ft.age += dt
            if ft.age >= ft.life:
                continue
            ft.y -= dt * (46.0 * (1.0 - 0.55 * (ft.age / ft.life)))
            alive_t.append(ft)
        self.texts = alive_t

        if self.hitstop_timer > 0:
            self.hitstop_timer = max(0.0, self.hitstop_timer - dt)
            return True
        return False

    def draw_ambient(self, surface: pygame.Surface, colors: tuple[Color, ...], time_sec: float) -> None:
        for m in self.motes:
            col = colors[m.color_idx % len(colors)]
            twinkle = 0.45 + 0.55 * (0.5 + 0.5 * math.sin(time_sec * m.speed + m.phase))
            alpha = int(40 + 110 * twinkle)
            r = max(1, int(m.radius * (0.8 + 0.35 * twinkle)))
            sz = r * 4 + 4
            glow = pygame.Surface((sz, sz), pygame.SRCALPHA)
            pygame.draw.circle(glow, (*col, int(alpha * 0.28)), (sz // 2, sz // 2), r * 2)
            pygame.draw.circle(glow, (*col, alpha), (sz // 2, sz // 2), r)
            surface.blit(glow, (int(m.x - sz // 2), int(m.y - sz // 2)))

    def draw_world_fx(self, surface: pygame.Surface, font: pygame.font.Font) -> None:
        # Shockwaves
        for s in self.shockwaves:
            t = s.age / s.life
            alpha = int(220 * (1.0 - t) ** 1.6)
            if alpha <= 2:
                continue
            r = int(s.radius)
            sz = r * 2 + 10
            ring = pygame.Surface((sz, sz), pygame.SRCALPHA)
            w = max(1, int(s.width * (1.0 - t * 0.6)))
            pygame.draw.circle(ring, (*s.color, alpha), (sz // 2, sz // 2), r, width=w)
            surface.blit(ring, (int(s.x - sz // 2), int(s.y - sz // 2)))

        # Particles
        for p in self.particles:
            t = p.age / p.life
            alpha = int(255 * (1.0 - t) ** 1.4)
            if alpha <= 4:
                continue
            r = max(1, int(p.radius * (1.0 - t * 0.55)))
            if p.kind == "leaf":
                sz = r * 4 + 6
                surf = pygame.Surface((sz, sz), pygame.SRCALPHA)
                cx, cy = sz // 2, sz // 2
                pts = [
                    (cx + math.cos(p.angle) * r * 1.6, cy + math.sin(p.angle) * r * 1.6),
                    (cx + math.cos(p.angle + 1.9) * r * 0.85, cy + math.sin(p.angle + 1.9) * r * 0.85),
                    (cx + math.cos(p.angle + math.pi) * r * 1.2, cy + math.sin(p.angle + math.pi) * r * 1.2),
                    (cx + math.cos(p.angle - 1.9) * r * 0.85, cy + math.sin(p.angle - 1.9) * r * 0.85),
                ]
                pygame.draw.polygon(surf, (*p.color, alpha), pts)
                surface.blit(surf, (int(p.x - cx), int(p.y - cy)))
            elif p.kind == "spark":
                lx = p.x - p.vx * 0.025
                ly = p.y - p.vy * 0.025
                pygame.draw.line(surface, p.color, (int(lx), int(ly)), (int(p.x), int(p.y)), max(1, r // 2))
            else:
                sz = r * 4 + 4 if p.glow else r * 2 + 4
                surf = pygame.Surface((sz, sz), pygame.SRCALPHA)
                cx = sz // 2
                if p.glow:
                    pygame.draw.circle(surf, (*p.color, int(alpha * 0.3)), (cx, cx), r * 2)
                pygame.draw.circle(surf, (*p.color, alpha), (cx, cx), r)
                surface.blit(surf, (int(p.x - cx), int(p.y - cx)))

        # Floating texts
        for ft in self.texts:
            t = ft.age / ft.life
            alpha = int(255 * (1.0 - max(0.0, (t - 0.35) / 0.65)) ** 1.4)
            if alpha <= 4:
                continue
            pop = 1.0 + 0.32 * math.sin(min(1.0, t * 4.5) * math.pi) * (1.0 - min(1.0, t * 2.0))
            txt_surf = font.render(ft.text, True, ft.color)
            shadow_surf = font.render(ft.text, True, (8, 12, 10))
            sc = ft.scale * pop
            if abs(sc - 1.0) > 0.03:
                w = max(1, int(txt_surf.get_width() * sc))
                h = max(1, int(txt_surf.get_height() * sc))
                txt_surf = pygame.transform.smoothscale(txt_surf, (w, h))
                shadow_surf = pygame.transform.smoothscale(shadow_surf, (w, h))
            txt_surf.set_alpha(alpha)
            shadow_surf.set_alpha(int(alpha * 0.72))
            rect = txt_surf.get_rect(center=(int(ft.x), int(ft.y)))
            surface.blit(shadow_surf, (rect.x + 1, rect.y + 2))
            surface.blit(txt_surf, rect.topleft)

    def draw_flash(self, surface: pygame.Surface) -> None:
        if self.flash_alpha > 1.0:
            overlay = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
            overlay.fill((*self.flash_color, int(min(220, self.flash_alpha))))
            surface.blit(overlay, (0, 0))
