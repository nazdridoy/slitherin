"""Main Pygame-CE application loop, state machine, input handling, and FX routing."""

from __future__ import annotations

import pygame

from .audio import SoundEngine
from .config import (
    AppState,
    DEFAULT_HEIGHT,
    DEFAULT_WIDTH,
    DIR_DOWN,
    DIR_LEFT,
    DIR_RIGHT,
    DIR_UP,
    FPS,
    FoodKind,
    GameMode,
    MIN_HEIGHT,
    MIN_WIDTH,
    MODES,
    WINDOW_TITLE,
)
from .effects import EffectsManager
from .engine import SimEvent, SnakeSimulation
from .renderer import ArenaLayout, GameRenderer
from .themes import THEMES, Theme


class SnakeApp:
    """Orchestrates window, simulation, audio, FX, and rendering."""

    def __init__(self) -> None:
        pygame.init()
        pygame.display.set_caption(WINDOW_TITLE)
        self.screen = pygame.display.set_mode(
            (DEFAULT_WIDTH, DEFAULT_HEIGHT), pygame.RESIZABLE
        )
        self.clock = pygame.time.Clock()
        self.running = True

        self.theme_idx = 0
        self.show_grid = False
        self.state = AppState.MENU
        self.selected_mode = GameMode.CLASSIC
        self.selected_speed = "normal"
        self.mode_scroll = 0
        self.time_sec = 0.0

        self.sound = SoundEngine(enabled=True, initial_theme=self.theme.id)
        self.sound.preload_themes(tuple(t.id for t in THEMES))
        self.effects = EffectsManager(DEFAULT_WIDTH, DEFAULT_HEIGHT)
        self.renderer = GameRenderer()

        # Live AI demo runs smoothly behind the title screen!
        self.demo_sim = SnakeSimulation(mode=self.selected_mode, speed_preset=self.selected_speed, is_demo=True)
        self.game_sim = SnakeSimulation(mode=self.selected_mode, speed_preset=self.selected_speed, is_demo=False)
        self.demo_sim.highscores = self.game_sim.highscores
        self.last_layout: ArenaLayout = self.renderer.compute_layout(
            DEFAULT_WIDTH, DEFAULT_HEIGHT, self.game_sim.cols, self.game_sim.rows
        )

    @property
    def theme(self) -> Theme:
        return THEMES[self.theme_idx]

    @property
    def active_sim(self) -> SnakeSimulation:
        return self.demo_sim if self.state == AppState.MENU else self.game_sim

    def _start_game(self) -> None:
        self.sound.play("click")
        self.effects.clear_gameplay()
        self.game_sim = SnakeSimulation(
            mode=self.selected_mode,
            speed_preset=self.selected_speed,
            is_demo=False,
        )
        self.state = AppState.PLAYING

    def _cycle_theme(self) -> None:
        self.theme_idx = (self.theme_idx + 1) % len(THEMES)
        self.sound.set_theme(self.theme.id)
        self.sound.play("click")

    def _set_theme(self, theme_id: str) -> None:
        for i, t in enumerate(THEMES):
            if t.id == theme_id:
                self.theme_idx = i
                self.sound.set_theme(self.theme.id)
                self.sound.play("click")
                break

    def _scroll_modes(self, delta: int) -> None:
        max_scroll = max(0, len(MODES) - 5)
        self.mode_scroll = max(0, min(max_scroll, self.mode_scroll + delta))

    def _ensure_mode_visible(self, mode: GameMode) -> None:
        idx = next((i for i, m in enumerate(MODES) if m.id == mode), 0)
        visible = 5
        if idx < self.mode_scroll:
            self.mode_scroll = idx
        elif idx >= self.mode_scroll + visible:
            self.mode_scroll = idx - visible + 1
        max_scroll = max(0, len(MODES) - visible)
        self.mode_scroll = max(0, min(max_scroll, self.mode_scroll))

    def _set_mode(self, mode: GameMode) -> None:
        self.selected_mode = mode
        self._ensure_mode_visible(mode)
        self.game_sim.mode = mode
        self.demo_sim.reset(mode=mode, speed_preset=self.selected_speed)
        self.demo_sim.highscores = self.game_sim.highscores
        self.sound.play("click")

    def _set_speed(self, speed_preset: str) -> None:
        self.selected_speed = speed_preset
        self.game_sim.speed_preset = speed_preset
        self.demo_sim.speed_preset = speed_preset
        self.demo_sim.tick_accum = 0.0
        self.sound.play("click")

    def _return_to_menu(self) -> None:
        self.sound.play("click")
        self.effects.clear_gameplay()
        self.demo_sim.highscores = self.game_sim.highscores
        if self.demo_sim.mode != self.selected_mode:
            self.demo_sim.reset(mode=self.selected_mode, speed_preset=self.selected_speed)
        else:
            self.demo_sim.speed_preset = self.selected_speed
        self.state = AppState.MENU

    def _handle_button_action(self, action: str) -> None:
        if action == "play":
            self._start_game()
        elif action == "restart":
            self._start_game()
        elif action == "resume":
            self.sound.play("click")
            self.state = AppState.PLAYING
        elif action == "pause":
            self.sound.play("click")
            self.state = AppState.PAUSED if self.state == AppState.PLAYING else AppState.PLAYING
        elif action == "menu":
            self._return_to_menu()
        elif action == "theme":
            self._cycle_theme()
        elif action == "grid":
            self.sound.play("click")
            self.show_grid = not self.show_grid
        elif action == "sound":
            self.sound.toggle()
            if self.sound.enabled:
                self.sound.play("click")
        elif action.startswith("mode:"):
            self._set_mode(GameMode(action.split(":", 1)[1]))
        elif action.startswith("scroll_modes:"):
            self._scroll_modes(int(action.split(":", 1)[1]))
        elif action.startswith("speed:"):
            self._set_speed(action.split(":", 1)[1])
        elif action.startswith("set_theme:"):
            self._set_theme(action.split(":", 1)[1])

    def _handle_keydown(self, event: pygame.event.Event) -> None:
        key = event.key

        if key == pygame.K_t:
            self._cycle_theme()
            return
        if key == pygame.K_m:
            self.sound.toggle()
            return
        if key == pygame.K_g:
            self.show_grid = not self.show_grid
            self.sound.play("click")
            return

        if self.state == AppState.MENU:
            if key in (pygame.K_RETURN, pygame.K_SPACE):
                self._start_game()
            elif key in (pygame.K_UP, pygame.K_w):
                idx = next((i for i, m in enumerate(MODES) if m.id == self.selected_mode), 0)
                self._set_mode(MODES[(idx - 1) % len(MODES)].id)
            elif key in (pygame.K_DOWN, pygame.K_s):
                idx = next((i for i, m in enumerate(MODES) if m.id == self.selected_mode), 0)
                self._set_mode(MODES[(idx + 1) % len(MODES)].id)
            elif key in (pygame.K_1, pygame.K_2, pygame.K_3, pygame.K_4, pygame.K_5, pygame.K_6, pygame.K_7, pygame.K_8):
                idx = key - pygame.K_1
                if 0 <= idx < len(MODES):
                    self._set_mode(MODES[idx].id)
            elif key == pygame.K_ESCAPE:
                self.running = False
            return

        if self.state == AppState.PLAYING:
            if key in (pygame.K_UP, pygame.K_w):
                self.game_sim.queue_direction(DIR_UP)
            elif key in (pygame.K_DOWN, pygame.K_s):
                self.game_sim.queue_direction(DIR_DOWN)
            elif key in (pygame.K_LEFT, pygame.K_a):
                self.game_sim.queue_direction(DIR_LEFT)
            elif key in (pygame.K_RIGHT, pygame.K_d):
                self.game_sim.queue_direction(DIR_RIGHT)
            elif key in (pygame.K_SPACE, pygame.K_p, pygame.K_ESCAPE):
                self.sound.play("click")
                self.state = AppState.PAUSED
            elif key == pygame.K_r:
                self._start_game()
            return

        if self.state == AppState.PAUSED:
            if key in (pygame.K_SPACE, pygame.K_p, pygame.K_ESCAPE, pygame.K_RETURN):
                self.sound.play("click")
                self.state = AppState.PLAYING
            elif key == pygame.K_r:
                self._start_game()
            return

        if self.state == AppState.GAME_OVER:
            if key in (pygame.K_SPACE, pygame.K_RETURN, pygame.K_r):
                self._start_game()
            elif key == pygame.K_ESCAPE:
                self._return_to_menu()

    def _route_events(self, sim: SnakeSimulation, events: list[SimEvent], is_demo: bool) -> None:
        layout = self.last_layout
        th = self.theme
        for ev in events:
            cx, cy = layout.tile_center(ev.pos) if ev.pos is not None else (self.screen.get_width() / 2, self.screen.get_height() / 2)

            if ev.kind == "eat":
                is_t3 = ev.variant == "tier3"
                is_t2 = ev.variant == "tier2"
                if th.food_shape == "apple":
                    burst_col = (255, 96, 118) if is_t3 else ((242, 68, 128) if is_t2 else th.apple_main)
                elif th.food_shape == "orb":
                    burst_col = (
                        (th.portal_b if th.id == "synth" else (255, 224, 96))
                        if is_t3
                        else ((th.portal_a if th.id == "synth" else (255, 152, 76)) if is_t2 else th.apple_main)
                    )
                else:
                    burst_col = (
                        ((192, 114, 255) if th.id == "obsidian" else (148, 168, 255))
                        if is_t3
                        else (((68, 222, 162) if th.id == "obsidian" else (96, 238, 224)) if is_t2 else th.apple_main)
                    )

                if not is_demo:
                    self.sound.play("eat", combo=ev.combo + (1 if is_t3 else 0))
                    shake_amt = (3.6 if is_t3 else (3.0 if is_t2 else 2.6)) + min(3.0, ev.combo * 0.5)
                    self.effects.add_shake(shake_amt)
                    txt = f"+{ev.value}" if ev.combo == 1 else f"+{ev.value}  x{ev.combo}"
                    txt_col = th.ui_gold if (ev.combo >= 3 or is_t3) else th.ui_text
                    txt_sc = (1.12 if is_t3 else (1.02 if is_t2 else 0.95)) + ev.combo * 0.06
                    self.effects.spawn_text(cx, cy - 12, txt, txt_col, scale=txt_sc)
                self.effects.trigger_eat_punch(1.22 if is_t3 else (1.08 if is_t2 else 1.0))
                p_count = (18 if is_t3 else (16 if is_t2 else 14)) if not is_demo else 8
                self.effects.spawn_burst(
                    cx, cy, burst_col, count=p_count,
                    speed_min=65, speed_max=235 if is_t3 else 200, radius_min=2.5, radius_max=6.0 if is_t3 else 5.5,
                    glow=th.add_glow_pass or is_t3,
                )
                if th.organic_details:
                    self.effects.spawn_burst(
                        cx, cy, th.apple_leaf, count=4, speed_min=50, speed_max=140,
                        radius_min=3.5, radius_max=5.0, gravity=120, kind="leaf",
                    )
                self.effects.spawn_shockwave(
                    cx, cy, layout.tile_size * (1.85 if is_t3 else 1.45), burst_col, life=0.38 if is_t3 else 0.34, width=3
                )

            elif ev.kind == "golden_eat":
                if not is_demo:
                    self.sound.play("golden")
                    self.effects.add_shake(5.5)
                    self.effects.add_hitstop(0.03)
                    self.effects.add_flash(th.golden_main, alpha=38)
                    self.effects.spawn_text(cx, cy - 16, f"+{ev.value}!", th.ui_gold, scale=1.22, life=1.15)
                self.effects.trigger_eat_punch(1.35)
                self.effects.spawn_burst(
                    cx, cy, th.golden_main, count=24, speed_min=85, speed_max=290,
                    radius_min=3.0, radius_max=6.5, gravity=140, glow=True,
                )
                self.effects.spawn_shockwave(cx, cy, layout.tile_size * 2.2, th.golden_main, life=0.48, width=4)

            elif ev.kind == "powerup":
                col = (
                    th.chrono_color
                    if ev.food_kind == FoodKind.CHRONO
                    else (th.shield_color if ev.food_kind == FoodKind.SHIELD else th.ghost_tint)
                )
                if not is_demo:
                    self.sound.play("powerup")
                    self.effects.add_shake(4.0)
                    self.effects.add_flash(col, alpha=36)
                    self.effects.spawn_text(cx, cy - 16, f"{ev.extra}!", col, scale=1.18, life=1.15)
                self.effects.trigger_eat_punch(1.2)
                self.effects.spawn_burst(cx, cy, col, count=20, speed_min=70, speed_max=240, gravity=60, glow=True)
                self.effects.spawn_shockwave(cx, cy, layout.tile_size * 2.0, col, life=0.45, width=3)

            elif ev.kind == "portal":
                if not is_demo:
                    self.sound.play("portal")
                self.effects.spawn_burst(cx, cy, th.portal_a, count=12, speed_min=55, speed_max=170, gravity=0, glow=True)
                self.effects.spawn_shockwave(cx, cy, layout.tile_size * 1.4, th.portal_a, life=0.32, width=3)
                if ev.target is not None:
                    tx, ty = layout.tile_center(ev.target)
                    self.effects.spawn_burst(tx, ty, th.portal_b, count=12, speed_min=55, speed_max=170, gravity=0, glow=True)
                    self.effects.spawn_shockwave(tx, ty, layout.tile_size * 1.5, th.portal_b, life=0.36, width=3)

            elif ev.kind == "turn":
                if not is_demo:
                    self.sound.play("turn")

            elif ev.kind == "near_miss":
                if not is_demo:
                    self.sound.play("near_miss")
                    self.effects.spawn_burst(
                        cx, cy, th.spark_color, count=4, speed_min=80, speed_max=150,
                        radius_min=2.0, radius_max=3.5, life_min=0.14, life_max=0.26, gravity=0, kind="spark",
                    )

            elif ev.kind == "cursed_eat":
                if not is_demo:
                    self.sound.play("cursed")
                    self.effects.add_shake(4.8)
                    self.effects.add_flash((168, 36, 118), alpha=42)
                    parts = [f"{ev.value}" if ev.value < 0 else "CURSED!"]
                    if ev.extra:
                        parts.append(f"LEN {ev.extra}" if ev.extra[0] in "+-" else ev.extra)
                    self.effects.spawn_text(cx, cy - 16, "  •  ".join(parts), (255, 108, 152), scale=1.06, life=1.15)
                self.effects.spawn_burst(
                    cx, cy, (206, 48, 138), count=18, speed_min=65, speed_max=220,
                    radius_min=2.5, radius_max=6.0, gravity=90, glow=True,
                )
                self.effects.spawn_shockwave(cx, cy, layout.tile_size * 1.9, (206, 48, 138), life=0.40, width=3)

            elif ev.kind == "shrink":
                mint = (82, 242, 198)
                if not is_demo:
                    self.sound.play("shrink")
                    self.effects.add_shake(3.0)
                    self.effects.add_flash(mint, alpha=30)
                    label = f"+{ev.value}  TRIM {ev.extra}" if ev.extra.startswith("-") else f"+{ev.value}  TRIM"
                    self.effects.spawn_text(cx, cy - 16, label, mint, scale=1.12, life=1.15)
                self.effects.spawn_burst(
                    cx, cy, mint, count=18, speed_min=60, speed_max=215, gravity=40, glow=True,
                )
                self.effects.spawn_shockwave(cx, cy, layout.tile_size * 1.9, mint, life=0.42, width=3)

            elif ev.kind == "tail_bite":
                bite_col = (255, 118, 92)
                if not is_demo:
                    self.sound.play("cursed")
                    pct_val = int(ev.extra.strip("-%")) / 100.0 if ev.extra else 0.0
                    self.effects.add_shake(4.5 + 5.0 * pct_val)
                    self.effects.add_hitstop(0.04)
                    self.effects.add_flash(th.ui_danger, alpha=42)
                    label = f"{ev.value}  ({ev.extra})" if ev.value < 0 else f"CHOMP! ({ev.extra})"
                    self.effects.spawn_text(cx, cy - 16, label, bite_col, scale=1.12, life=1.2)
                self.effects.spawn_burst(
                    cx, cy, bite_col, count=18, speed_min=75, speed_max=240,
                    radius_min=2.5, radius_max=6.0, gravity=120, glow=True,
                )
                self.effects.spawn_shockwave(cx, cy, layout.tile_size * 2.0, bite_col, life=0.40, width=3)

            elif ev.kind == "tail_sever":
                self.effects.spawn_burst(
                    cx, cy, th.snake_body_end, count=7, speed_min=45, speed_max=150,
                    radius_min=2.0, radius_max=4.5, gravity=110, glow=False,
                )

            elif ev.kind == "shield_break":
                self.sound.play("shield_break")
                self.effects.add_shake(9.0)
                self.effects.add_hitstop(0.055)
                self.effects.add_flash(th.shield_color, alpha=82)
                self.effects.spawn_burst(cx, cy, th.shield_color, count=26, speed_min=100, speed_max=320, gravity=160, glow=True)
                self.effects.spawn_shockwave(cx, cy, layout.tile_size * 2.6, th.shield_color, life=0.5, width=4)
                self.effects.spawn_text(cx, cy - 16, ev.extra or "SAVED!", th.shield_color, scale=1.25, life=1.1)

            elif ev.kind == "wall_spawn":
                self.sound.play("wall_spawn")
                self.effects.spawn_shockwave(cx, cy, layout.tile_size * 1.2, th.wall_top, life=0.30, width=2)

            elif ev.kind == "new_best":
                self.sound.play("new_best")
                self.effects.spawn_text(cx, cy - 38, "NEW BEST!", th.ui_gold, scale=1.28, life=1.35)
                self.effects.spawn_burst(cx, cy, th.ui_gold, count=20, speed_min=90, speed_max=280, gravity=120, glow=True)

            elif ev.kind == "die":
                if ev.extra == "victory":
                    self.sound.play("new_best")
                    self.effects.add_flash(th.ui_gold, alpha=95)
                else:
                    self.sound.play("die")
                    self.effects.add_shake(13.5)
                    self.effects.add_hitstop(0.085)
                    self.effects.add_flash(th.ui_danger, alpha=95)
                    # Staggered burst along the head
                    self.effects.spawn_burst(
                        cx, cy, th.snake_head, count=28, speed_min=90, speed_max=340,
                        radius_min=3.0, radius_max=7.0, gravity=260, glow=th.add_glow_pass,
                    )
                    self.effects.spawn_shockwave(cx, cy, layout.tile_size * 2.8, th.ui_danger, life=0.52, width=4)
                self.state = AppState.GAME_OVER

    def run(self) -> None:
        while self.running:
            dt = min(0.05, self.clock.tick(FPS) / 1000.0)
            self.time_sec += dt
            mouse_pos = pygame.mouse.get_pos()

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    self.running = False
                elif event.type == pygame.VIDEORESIZE:
                    nw = max(MIN_WIDTH, event.w)
                    nh = max(MIN_HEIGHT, event.h)
                    self.screen = pygame.display.set_mode((nw, nh), pygame.RESIZABLE)
                    self.effects.resize(nw, nh)
                elif event.type == pygame.KEYDOWN:
                    self._handle_keydown(event)
                elif event.type == pygame.MOUSEWHEEL and self.state == AppState.MENU:
                    if event.y != 0:
                        self._scroll_modes(-event.y)
                elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    for btn in self.renderer.buttons:
                        if btn.rect.collidepoint(event.pos):
                            self._handle_button_action(btn.action)
                            break

            hitstop_active = self.effects.update(dt)

            if self.state == AppState.PLAYING:
                self.sound.set_duck(1.0)
            elif self.state == AppState.MENU:
                self.sound.set_duck(0.85)
            else:
                self.sound.set_duck(0.48)
            self.sound.update(dt)

            if self.state == AppState.MENU:
                self.demo_sim.update(dt)
                self._route_events(self.demo_sim, self.demo_sim.drain_events(), is_demo=True)
            elif self.state == AppState.PLAYING and not hitstop_active:
                self.game_sim.update(dt)
                self._route_events(self.game_sim, self.game_sim.drain_events(), is_demo=False)

            self.last_layout = self.renderer.render(
                screen=self.screen,
                sim=self.active_sim,
                effects=self.effects,
                theme=self.theme,
                state=self.state,
                show_grid=self.show_grid,
                sound_enabled=self.sound.enabled,
                mouse_pos=mouse_pos,
                time_sec=self.time_sec,
                selected_mode=self.selected_mode,
                selected_speed=self.selected_speed,
                highscores=self.game_sim.highscores,
                mode_scroll=self.mode_scroll,
            )

            # Update cursor cleanly when hovering buttons
            hovering = any(btn.rect.collidepoint(mouse_pos) for btn in self.renderer.buttons)
            pygame.mouse.set_cursor(pygame.SYSTEM_CURSOR_HAND if hovering else pygame.SYSTEM_CURSOR_ARROW)

            pygame.display.flip()

        if pygame.mixer.get_init():
            pygame.mixer.stop()
        pygame.quit()
