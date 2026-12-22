"""Deterministic grid-based snake simulation, input buffering, portals, AI demo, and persistence."""

from __future__ import annotations

import json
import logging
import os
import random
import tempfile
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path

logger = logging.getLogger(__name__)

from .config import (
    ALL_DIRS,
    BASE_TICKS_PER_SEC,
    CHRONO_DURATION_SEC,
    CHRONO_SPEED_MULT,
    COMBO_WINDOW_SEC,
    COYOTE_GRACE_SEC,
    CURSED_FOOD_KINDS,
    CURSED_FOOD_TIERS,
    CURSED_LIFETIME_SEC,
    DIR_DOWN,
    DIR_LEFT,
    DIR_RIGHT,
    DIR_UP,
    FoodKind,
    GameMode,
    GHOST_DURATION_SEC,
    GOLDEN_LIFETIME_SEC,
    GRID_COLS,
    GRID_ROWS,
    GridPos,
    Direction,
    HASTE_DURATION_SEC,
    HASTE_SPEED_MULT,
    HIGHSCORE_FILE,
    INVERT_DURATION_SEC,
    MAX_COMBO,
    MAX_INPUT_QUEUE,
    MAX_SPEED_BONUS,
    MIN_SNAKE_LENGTH,
    REGULAR_FOOD_TIERS,
    SHRINK_LIFETIME_SEC,
    SPECIAL_LIFETIME_SEC,
    SPEED_RAMP_PER_APPLE,
    TIER3_LIFETIME_SEC,
    is_opposite,
)


@dataclass
class FoodItem:
    pos: GridPos
    kind: FoodKind
    age: float = 0.0
    lifetime: float | None = None  # None = permanent until eaten
    variant: str = "tier1"  # "tier1" (+10), "tier2" (+20), "tier3" (+35)
    points: int = 10
    growth: int = 1

    @property
    def time_ratio(self) -> float:
        if self.lifetime is None or self.lifetime <= 0:
            return 1.0
        return max(0.0, 1.0 - self.age / self.lifetime)


@dataclass
class PortalPair:
    a: GridPos
    b: GridPos
    color_idx: int = 0

    def other(self, pos: GridPos) -> GridPos | None:
        if pos == self.a:
            return self.b
        if pos == self.b:
            return self.a
        return None


@dataclass
class SimEvent:
    kind: str
    pos: GridPos | None = None
    value: int = 0
    combo: int = 1
    food_kind: FoodKind | None = None
    extra: str = ""
    target: GridPos | None = None
    variant: str = "tier1"


@dataclass
class WallBlock:
    pos: GridPos
    spawn_age: float = 0.0


@dataclass
class SwallowWave:
    """Visual bulge that glides from head (0.0) to tail."""

    dist: float = 0.0
    strength: float = 1.0


def load_highscores(path: Path = HIGHSCORE_FILE) -> dict[str, int]:
    defaults = {m.value: 0 for m in GameMode}
    try:
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                result = dict(defaults)
                for k, v in data.items():
                    try:
                        iv = int(v)
                    except (ValueError, TypeError):
                        continue
                    if not isinstance(v, bool) and iv >= 0:
                        result[str(k)] = iv
                return result
    except (OSError, ValueError, TypeError) as exc:
        logger.warning("Failed to load high scores from %s: %s", path, exc)
    return defaults


def save_highscores(scores: dict[str, int], path: Path = HIGHSCORE_FILE) -> None:
    tmp_path: Path | None = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        sanitized = {
            str(k): max(0, int(v))
            for k, v in scores.items()
            if not isinstance(v, bool)
        }
        payload = json.dumps(sanitized, indent=2, sort_keys=True)
        fd, tmp_name = tempfile.mkstemp(prefix=".highscores-", suffix=".tmp", dir=str(path.parent))
        tmp_path = Path(tmp_name)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(payload)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_path, path)
    except (OSError, ValueError, TypeError) as exc:
        logger.warning("Failed to save high scores to %s: %s", path, exc)
        if tmp_path is not None:
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass


class SnakeSimulation:
    """Pure grid logic decoupled from rendering for 100% fair collisions + silky interpolation."""

    def __init__(
        self,
        cols: int = GRID_COLS,
        rows: int = GRID_ROWS,
        mode: GameMode = GameMode.CLASSIC,
        speed_preset: str = "normal",
        seed: int | None = None,
        is_demo: bool = False,
    ) -> None:
        self.cols = cols
        self.rows = rows
        self.mode = mode
        self.speed_preset = speed_preset if speed_preset in BASE_TICKS_PER_SEC else "normal"
        self.rng = random.Random(seed)
        self.is_demo = is_demo

        # High scores
        self.highscores = load_highscores() if not is_demo else {m.value: 0 for m in GameMode}

        # State fields initialized in reset()
        self.body: deque[GridPos] = deque()
        self.prev_body: list[GridPos] = []
        self.direction: Direction = DIR_RIGHT
        self.prev_direction: Direction = DIR_RIGHT
        self.input_queue: deque[Direction] = deque()

        self.foods: list[FoodItem] = []
        self.walls: dict[GridPos, WallBlock] = {}
        self.portals: list[PortalPair] = []

        self.growth_pending = 0
        self.grew_last_tick = False
        self.head_portal_pair: tuple[GridPos, GridPos] | None = None  # (entry, exit)
        self.tail_portal_pair: tuple[GridPos, GridPos] | None = None
        self.head_wrapped = False

        self.alive = True
        self.won = False
        self.score = 0
        self.best_before_run = 0
        self.new_best = False
        self.apples_eaten = 0
        self.max_length = 4
        self.max_combo = 1

        self.combo = 1
        self.combo_timer = 0.0
        self.has_shield = False
        self.chrono_timer = 0.0
        self.haste_timer = 0.0
        self.ghost_timer = 0.0
        self.invert_timer = 0.0

        self.tick_accum = 0.0
        self.coyote_timer = 0.0
        self.coyote_active = False
        self.elapsed_time = 0.0
        self.last_eat_age = 99.0
        self.death_cause = ""
        self.death_time = 0.0
        self.portal_cooldown = 0
        self.shield_flash_timer = 0.0
        self.special_spawn_timer = 7.5
        self.cursed_spawn_timer = 11.5
        self.regular_refill_timer = 2.0

        self.swallow_waves: list[SwallowWave] = []
        self.events: list[SimEvent] = []
        self.tick_count = 0

        self.reset(mode=mode, speed_preset=self.speed_preset)

    def reset(
        self,
        mode: GameMode | None = None,
        speed_preset: str | None = None,
    ) -> None:
        if mode is not None:
            self.mode = mode
        if speed_preset is not None and speed_preset in BASE_TICKS_PER_SEC:
            self.speed_preset = speed_preset

        cx = self.cols // 2
        cy = self.rows // 2
        self.body = deque([(cx, cy), (cx - 1, cy), (cx - 2, cy), (cx - 3, cy)])
        self.prev_body = list(self.body)
        self.direction = DIR_RIGHT
        self.prev_direction = DIR_RIGHT
        self.input_queue.clear()

        self.foods.clear()
        self.walls.clear()
        self.portals.clear()

        self.growth_pending = 0
        self.grew_last_tick = False
        self.head_portal_pair = None
        self.tail_portal_pair = None
        self.head_wrapped = False

        self.alive = True
        self.won = False
        self.score = 0
        self.best_before_run = self.highscores.get(self.mode.value, 0)
        self.new_best = False
        self.apples_eaten = 0
        self.max_length = len(self.body)
        self.max_combo = 1

        self.combo = 1
        self.combo_timer = 0.0
        self.has_shield = False
        self.chrono_timer = 0.0
        self.haste_timer = 0.0
        self.ghost_timer = 0.0
        self.invert_timer = 0.0

        self.tick_accum = 0.0
        self.coyote_timer = 0.0
        self.coyote_active = False
        self.elapsed_time = 0.0
        self.last_eat_age = 99.0
        self.death_cause = ""
        self.death_time = 0.0
        self.portal_cooldown = 0
        self.shield_flash_timer = 0.0
        self.special_spawn_timer = (
            self.rng.uniform(3.5, 6.0)
            if self.mode == GameMode.CHAOS and not self.is_demo
            else (
                self.rng.uniform(4.5, 7.5)
                if self.mode == GameMode.BLITZ and not self.is_demo
                else (self.rng.uniform(7.5, 13.0) if not self.is_demo else 9.0)
            )
        )
        self.cursed_spawn_timer = (
            self.rng.uniform(4.0, 7.0)
            if self.mode == GameMode.CHAOS and not self.is_demo
            else (self.rng.uniform(10.0, 16.5) if not self.is_demo else 14.0)
        )
        self.regular_refill_timer = self._next_regular_refill_delay()

        self.swallow_waves.clear()
        self.events.clear()
        self.tick_count = 0

        if self.mode == GameMode.PORTALS:
            self._spawn_portal_pair(color_idx=0)
            self._spawn_portal_pair(color_idx=1)
        elif self.mode == GameMode.CHAOS:
            self._spawn_portal_pair(color_idx=0)

        # Start with 1 guaranteed tier1 + randomized regular edibles for organic pacing
        self._spawn_regular_food("tier1", force_permanent=True)
        self._spawn_regular_food()
        if self.mode == GameMode.ZEN:
            self._spawn_regular_food()
        elif self.mode == GameMode.BLITZ:
            self._spawn_regular_food()
            self._spawn_regular_food()
        elif self.mode == GameMode.CHAOS:
            self._spawn_regular_food()
            self._spawn_special_food()
            if not self.is_demo:
                self._spawn_cursed_food()

    @property
    def head(self) -> GridPos:
        return self.body[0]

    @property
    def current_best(self) -> int:
        return max(self.best_before_run, self.score)

    @property
    def wraps(self) -> bool:
        return self.mode in (GameMode.WRAP, GameMode.ZEN, GameMode.BLITZ, GameMode.CHAOS)

    @property
    def target_regular_foods(self) -> int:
        if self.cols * self.rows < 120:
            return 3 if self.mode in (GameMode.BLITZ, GameMode.CHAOS) else 2
        if self.mode == GameMode.BLITZ:
            return 5
        if self.mode in (GameMode.ZEN, GameMode.CHAOS):
            return 4
        return 3

    @property
    def ticks_per_sec(self) -> float:
        base = BASE_TICKS_PER_SEC[self.speed_preset]
        if self.mode == GameMode.BLITZ:
            base *= 1.22
        if self.is_demo:
            return base
        if self.mode == GameMode.ZEN:
            ramp = min(2.2, self.apples_eaten * 0.045)
        else:
            ramp = min(MAX_SPEED_BONUS[self.speed_preset], self.apples_eaten * SPEED_RAMP_PER_APPLE)
        speed = base + ramp
        if self.chrono_timer > 0:
            speed *= CHRONO_SPEED_MULT
        if self.haste_timer > 0:
            speed *= HASTE_SPEED_MULT
        return max(3.5, speed)

    @property
    def tick_interval(self) -> float:
        return 1.0 / self.ticks_per_sec

    @property
    def interp_alpha(self) -> float:
        if not self.alive:
            return 1.0
        return max(0.0, min(1.0, self.tick_accum / self.tick_interval))

    @property
    def combo_ratio(self) -> float:
        if self.combo <= 1 or self.combo_timer <= 0:
            return 0.0
        return max(0.0, min(1.0, self.combo_timer / COMBO_WINDOW_SEC))

    def drain_events(self) -> list[SimEvent]:
        ev = self.events
        self.events = []
        return ev

    def queue_direction(self, d: Direction) -> bool:
        """Buffer up to MAX_INPUT_QUEUE legal turns so fast inputs never drop."""
        if not self.alive:
            return False
        if self.invert_timer > 0:
            d = (-d[0], -d[1])
        ref_dir = self.input_queue[-1] if self.input_queue else self.direction
        if d == ref_dir or is_opposite(d, ref_dir):
            return False
        if len(self.input_queue) >= MAX_INPUT_QUEUE:
            self.input_queue.pop()
        self.input_queue.append(d)
        # If player is in coyote grace window and pressed a safe turn, execute promptly
        if self.coyote_active:
            target = self._peek_next_pos(d)
            if not self._is_lethal(target):
                self.coyote_active = False
                self.coyote_timer = 0.0
                self.tick_accum = self.tick_interval
        return True

    def _portal_exit(self, pos: GridPos) -> GridPos | None:
        for pair in self.portals:
            other = pair.other(pos)
            if other is not None:
                return other
        return None

    def _peek_next_pos(self, d: Direction) -> GridPos:
        hx, hy = self.body[0]
        nx, ny = hx + d[0], hy + d[1]
        if self.wraps:
            nx %= self.cols
            ny %= self.rows
        return (nx, ny)

    def _is_out_of_bounds(self, pos: GridPos) -> bool:
        x, y = pos
        return x < 0 or x >= self.cols or y < 0 or y >= self.rows

    def _body_collision_set(self) -> set[GridPos]:
        # Tail vacates its tile on non-growth ticks so chasing your own tail tip is legal!
        items = list(self.body)
        if self.growth_pending == 0 and len(items) > 1:
            items = items[:-1]
        return set(items)

    def _is_lethal(self, pos: GridPos, check_self: bool = True) -> bool:
        if self.mode == GameMode.ZEN:
            return False
        if not self.wraps and self._is_out_of_bounds(pos):
            return True
        if self.portal_cooldown == 0:
            portal_exit = self._portal_exit(pos)
            if portal_exit is not None:
                pos = portal_exit
        if pos in self.walls:
            return True
        if check_self and self.mode not in (GameMode.TAILBITE, GameMode.CHAOS) and self.ghost_timer <= 0:
            if pos in self._body_collision_set():
                return True
        return False

    def _update_timers(self, dt: float) -> None:
        self.elapsed_time += dt
        self.last_eat_age += dt

        for wb in self.walls.values():
            wb.spawn_age += dt

        if self.shield_flash_timer > 0:
            self.shield_flash_timer = max(0.0, self.shield_flash_timer - dt)

        if self.chrono_timer > 0:
            self.chrono_timer = max(0.0, self.chrono_timer - dt)

        if self.haste_timer > 0:
            self.haste_timer = max(0.0, self.haste_timer - dt)

        if self.ghost_timer > 0:
            self.ghost_timer = max(0.0, self.ghost_timer - dt)

        if self.invert_timer > 0:
            self.invert_timer = max(0.0, self.invert_timer - dt)

        if self.combo_timer > 0:
            self.combo_timer = max(0.0, self.combo_timer - dt)
            if self.combo_timer <= 0:
                self.combo = 1

        # Update temporary foods
        kept: list[FoodItem] = []
        for f in self.foods:
            f.age += dt
            if f.lifetime is not None and f.age >= f.lifetime:
                self.events.append(SimEvent("food_expire", pos=f.pos, food_kind=f.kind))
                continue
            kept.append(f)
        self.foods = kept

        # Never strand the player with zero regular edibles
        regular_count = sum(1 for f in self.foods if f.kind == FoodKind.APPLE)
        if regular_count == 0:
            if self._spawn_regular_food("tier1", force_permanent=True):
                regular_count = 1
            self.regular_refill_timer = self._next_regular_refill_delay()
        elif regular_count < self.target_regular_foods:
            self.regular_refill_timer -= dt
            if self.regular_refill_timer <= 0:
                self._spawn_regular_food()
                self.regular_refill_timer = self._next_regular_refill_delay()

        # Periodically spawn a rare helpful pickup (up to 2 active in Chaos!)
        if self.alive and not self.is_demo:
            self.special_spawn_timer -= dt
            if self.special_spawn_timer <= 0:
                special_cap = 2 if self.mode == GameMode.CHAOS else 1
                special_count = sum(
                    1 for f in self.foods if f.kind != FoodKind.APPLE and f.kind not in CURSED_FOOD_KINDS
                )
                if special_count < special_cap:
                    self._spawn_special_food()
                self.special_spawn_timer = (
                    self.rng.uniform(3.5, 6.0)
                    if self.mode == GameMode.CHAOS
                    else (
                        self.rng.uniform(4.5, 7.5)
                        if self.mode == GameMode.BLITZ
                        else self.rng.uniform(8.5, 14.5)
                    )
                )

            # Occasionally spawn a shadow/cursed risk-reward item (up to 2 active in Chaos!)
            min_cursed_len = 4 if self.mode == GameMode.CHAOS else 5
            if self.mode != GameMode.ZEN and len(self.body) >= min_cursed_len:
                self.cursed_spawn_timer -= dt
                if self.cursed_spawn_timer <= 0:
                    cursed_cap = 2 if self.mode == GameMode.CHAOS else 1
                    cursed_count = sum(1 for f in self.foods if f.kind in CURSED_FOOD_KINDS)
                    if cursed_count < cursed_cap:
                        self._spawn_cursed_food()
                    self.cursed_spawn_timer = (
                        self.rng.uniform(4.0, 7.0)
                        if self.mode == GameMode.CHAOS
                        else self.rng.uniform(11.0, 18.0)
                    )

        # Advance swallow waves smoothly along the spine
        advance = dt * self.ticks_per_sec
        max_dist = len(self.body) + 1.0
        alive_waves: list[SwallowWave] = []
        for w in self.swallow_waves:
            w.dist += advance
            if w.dist < max_dist:
                alive_waves.append(w)
        self.swallow_waves = alive_waves

    def update(self, dt: float) -> None:
        dt = max(0.0, min(dt, 0.05))
        if not self.alive:
            self.death_time += dt
            return

        self._update_timers(dt)
        self.tick_accum += dt

        while self.tick_accum >= self.tick_interval and self.alive:
            if self.is_demo and not self.input_queue:
                ai_dir = self.choose_ai_direction()
                if ai_dir is not None and ai_dir != self.direction and not is_opposite(ai_dir, self.direction):
                    self.input_queue.append(ai_dir)

            # Determine prospective direction without popping yet if coyote triggers
            next_dir = self.input_queue[0] if self.input_queue else self.direction
            target = self._peek_next_pos(next_dir)

            # Coyote grace window: give player ~85ms to turn away before death
            if (
                not self.is_demo
                and self._is_lethal(target)
                and not self.has_shield
                and self.mode != GameMode.ZEN
            ):
                if not self.coyote_active:
                    self.coyote_active = True
                    self.coyote_timer = 0.0
                self.coyote_timer += self.tick_accum - self.tick_interval
                self.tick_accum = self.tick_interval
                if self.coyote_timer < COYOTE_GRACE_SEC:
                    break
                # Grace expired, die now!
                self.coyote_active = False

            self.tick_accum -= self.tick_interval
            self._step()

    def _step(self) -> None:
        self.tick_count += 1
        self.prev_body = list(self.body)
        self.prev_direction = self.direction
        self.head_portal_pair = None
        self.tail_portal_pair = None
        self.head_wrapped = False

        # Consume next buffered valid turn
        while self.input_queue:
            candidate = self.input_queue.popleft()
            if candidate != self.direction and not is_opposite(candidate, self.direction):
                self.direction = candidate
                self.events.append(SimEvent("turn", pos=self.body[0]))
                break

        hx, hy = self.body[0]
        raw_nx, raw_ny = hx + self.direction[0], hy + self.direction[1]
        if self.wraps:
            if raw_nx < 0 or raw_nx >= self.cols or raw_ny < 0 or raw_ny >= self.rows:
                self.head_wrapped = True
            next_pos = (raw_nx % self.cols, raw_ny % self.rows)
        else:
            next_pos = (raw_nx, raw_ny)

        # Resolve portal teleport BEFORE validating collisions so blocked exits are handled fairly
        portal_ready = self.portal_cooldown == 0
        if self.portal_cooldown > 0:
            self.portal_cooldown -= 1
        portal_entry: GridPos | None = None
        if portal_ready and (self.wraps or not self._is_out_of_bounds(next_pos)):
            portal_exit = self._portal_exit(next_pos)
            if portal_exit is not None:
                portal_entry = next_pos
                next_pos = portal_exit

        # Check collisions against actual destination tile (including portal exit!)
        lethal_wall = (not self.wraps and self._is_out_of_bounds(next_pos))
        lethal_block = next_pos in self.walls
        self_hit = self.ghost_timer <= 0 and next_pos in self._body_collision_set()
        lethal_self = self.mode not in (GameMode.ZEN, GameMode.TAILBITE, GameMode.CHAOS) and self_hit

        if self.mode != GameMode.ZEN and (lethal_wall or lethal_block or lethal_self):
            if self.has_shield and not lethal_wall:
                # Shield shatters! Remove obstacle block if we hit one, or phase through self
                self.has_shield = False
                self.shield_flash_timer = 0.65
                if lethal_block:
                    self.walls.pop(next_pos, None)
                else:
                    self.ghost_timer = max(self.ghost_timer, 1.4)
                self.events.append(SimEvent("shield_break", pos=next_pos))
            elif self.has_shield and lethal_wall:
                # Shield bounces us along a safe perpendicular direction!
                self.has_shield = False
                self.shield_flash_timer = 0.65
                safe_turn = self._find_safe_bounce_dir()
                if safe_turn is not None:
                    self.direction = safe_turn
                    next_pos = self._peek_next_pos(safe_turn)
                    self_hit = self.ghost_timer <= 0 and next_pos in self._body_collision_set()
                    self.events.append(SimEvent("shield_break", pos=self.body[0]))
                else:
                    self._die("wall")
                    return
            else:
                cause = "wall" if lethal_wall else ("obstacle" if lethal_block else "self")
                self._die(cause)
                return

        if portal_entry is not None:
            self.head_portal_pair = (portal_entry, next_pos)
            self.events.append(SimEvent("portal", pos=portal_entry, target=next_pos))
            self.portal_cooldown = 1

        # Tail Bite & Chaos modes: biting your own body severs the tail & deducts score
        if self.mode in (GameMode.TAILBITE, GameMode.CHAOS) and self_hit:
            pre_len = len(self.body)
            body_list = list(self.body)
            bite_idx = body_list.index(next_pos)
            keep_prefix = max(MIN_SNAKE_LENGTH - 1, bite_idx)
            severed_positions = body_list[keep_prefix + 1 :]
            new_body = [next_pos] + body_list[:keep_prefix]
            if len(new_body) >= pre_len and len(new_body) > MIN_SNAKE_LENGTH:
                severed_positions = [new_body.pop()] + severed_positions

            lost_segments = len(severed_positions)
            pct_eaten = lost_segments / pre_len if pre_len > 0 else 0.0
            deduction = max(1, round(self.score * pct_eaten)) if (self.score > 0 and lost_segments > 0) else 0
            self.score = max(0, self.score - deduction)
            if self.score <= self.best_before_run:
                self.new_best = False
            self.combo = 1
            self.combo_timer = 0.0
            self.growth_pending = 0
            self.grew_last_tick = True

            self.body = deque(new_body)
            max_dist = len(self.body) + 1.0
            self.swallow_waves = [w for w in self.swallow_waves if w.dist < max_dist]

            pct_int = max(1, int(round(pct_eaten * 100))) if lost_segments > 0 else 0
            self.events.append(
                SimEvent(
                    "tail_bite",
                    pos=next_pos,
                    value=-deduction,
                    extra=f"-{pct_int}%",
                )
            )
            for seg_pos in severed_positions:
                self.events.append(SimEvent("tail_sever", pos=seg_pos))
            return

        # Move head
        self.body.appendleft(next_pos)

        # Check food consumption
        ate_food: FoodItem | None = None
        for idx, f in enumerate(self.foods):
            if f.pos == next_pos:
                ate_food = self.foods.pop(idx)
                break

        if ate_food is not None:
            self._handle_eat(ate_food)

        # Move tail or grow
        if self.growth_pending > 0:
            self.growth_pending -= 1
            self.grew_last_tick = True
        elif len(self.body) <= MIN_SNAKE_LENGTH:
            self.grew_last_tick = False
        else:
            self.grew_last_tick = False
            removed = self.body.pop()
            # Check if tail just exited a portal pair
            if len(self.prev_body) >= 2:
                prev_tail = self.prev_body[-1]
                prev_before = self.prev_body[-2]
                if abs(prev_tail[0] - prev_before[0]) > 1 or abs(prev_tail[1] - prev_before[1]) > 1:
                    # Either wrapped or portal
                    if self._portal_exit(prev_tail) == prev_before:
                        self.tail_portal_pair = (prev_tail, prev_before)

        if len(self.body) > self.max_length:
            self.max_length = len(self.body)

        # Subtle near-miss detection for electrifying tight coils
        if not self.is_demo and self.alive and ate_food is None:
            self._check_near_miss()

        # Check full board win condition
        total_open = self.cols * self.rows - len(self.walls)
        if len(self.body) >= total_open - 1:
            self.won = True
            self._die("victory")

    def _find_safe_bounce_dir(self) -> Direction | None:
        hx, hy = self.body[0]
        candidates = [d for d in ALL_DIRS if not is_opposite(d, self.direction) and d != self.direction]
        self.rng.shuffle(candidates)
        for d in candidates:
            p = (hx + d[0], hy + d[1])
            if not self._is_lethal(p):
                return d
        return None

    def _check_near_miss(self) -> None:
        hx, hy = self.body[0]
        body_set = set(list(self.body)[3:])
        adj_count = 0
        for d in ALL_DIRS:
            if d == self.direction or is_opposite(d, self.direction):
                continue
            p = (hx + d[0], hy + d[1])
            if p in body_set or p in self.walls:
                adj_count += 1
        if adj_count >= 1 and self.rng.random() < 0.35:
            self.events.append(SimEvent("near_miss", pos=self.body[0]))

    def _shrink_snake(self, count: int) -> int:
        """Trim pending growth first, then tail segments down to MIN_SNAKE_LENGTH."""
        removed = 0
        while removed < count and self.growth_pending > 0:
            self.growth_pending -= 1
            removed += 1
        while removed < count and len(self.body) > MIN_SNAKE_LENGTH:
            self.body.pop()
            removed += 1
        return removed

    def _next_regular_refill_delay(self) -> float:
        if self.mode == GameMode.BLITZ:
            return self.rng.uniform(0.7, 1.6)
        if self.mode == GameMode.ZEN:
            return self.rng.uniform(0.9, 2.6)
        return self.rng.uniform(1.4, 3.9)

    def _handle_eat(self, food: FoodItem) -> None:
        self.last_eat_age = 0.0

        # Shadow/cursed items deduct points and break combo (CURSED shrinks; BLOAT expands; HASTE/INVERT debuff)
        if food.kind in CURSED_FOOD_KINDS:
            if self.has_shield:
                self.has_shield = False
                self.shield_flash_timer = 0.65
                self.events.append(SimEvent("shield_break", pos=food.pos, extra="PURIFIED"))
                return
            actual_loss = min(self.score, food.points)
            self.score = max(0, self.score - food.points)
            if self.score <= self.best_before_run:
                self.new_best = False
            self.combo = 1
            self.combo_timer = 0.0
            if food.kind == FoodKind.BLOAT:
                added = max(1, food.growth)
                self.growth_pending += added
                self.swallow_waves.append(SwallowWave(dist=0.0, strength=1.22))
                len_extra = f"+{added}"
            elif food.kind == FoodKind.HASTE:
                self.chrono_timer = 0.0
                self.haste_timer = HASTE_DURATION_SEC
                len_extra = "HASTE!"
            elif food.kind == FoodKind.INVERT:
                self.ghost_timer = 0.0
                self.invert_timer = INVERT_DURATION_SEC
                len_extra = "INVERT!"
            else:
                removed = self._shrink_snake(abs(food.growth))
                len_extra = f"-{removed}" if removed > 0 else ""
            self.events.append(
                SimEvent(
                    "cursed_eat",
                    pos=food.pos,
                    value=-actual_loss,
                    combo=1,
                    food_kind=food.kind,
                    variant=food.variant,
                    extra=len_extra,
                )
            )
            return

        # Rare purifying shrink tonic: trims length with NO point penalty (+bonus!)
        if food.kind == FoodKind.SHRINK:
            if self.combo_timer > 0:
                self.combo = min(MAX_COMBO, self.combo + 1)
            else:
                self.combo = 1
            self.combo_timer = COMBO_WINDOW_SEC * (1.25 if self.mode == GameMode.BLITZ else 1.0)
            if self.combo > self.max_combo:
                self.max_combo = self.combo
            pts = 15 * self.combo
            self.score += pts
            removed = self._shrink_snake(abs(food.growth))
            self.events.append(
                SimEvent(
                    "shrink",
                    pos=food.pos,
                    value=pts,
                    combo=self.combo,
                    food_kind=food.kind,
                    extra=f"-{removed}" if removed > 0 else "TRIM",
                )
            )
            return

        wave_str = (
            1.25
            if food.kind == FoodKind.GOLDEN
            else (1.18 if food.variant == "tier3" else (1.06 if food.variant == "tier2" else 1.0))
        )
        self.swallow_waves.append(SwallowWave(dist=0.0, strength=wave_str))

        # Update combo
        if self.combo_timer > 0:
            self.combo = min(MAX_COMBO, self.combo + 1)
        else:
            self.combo = 1
        self.combo_timer = COMBO_WINDOW_SEC * (1.25 if self.mode == GameMode.BLITZ else 1.0)
        if self.combo > self.max_combo:
            self.max_combo = self.combo

        if food.kind == FoodKind.APPLE:
            self.apples_eaten += 1
            pts = food.points * self.combo
            self.score += pts
            self.growth_pending += food.growth
            self.events.append(
                SimEvent(
                    "eat",
                    pos=food.pos,
                    value=pts,
                    combo=self.combo,
                    food_kind=food.kind,
                    variant=food.variant,
                )
            )
            # Only respawn immediately if the board would otherwise be empty
            if not any(f.kind == FoodKind.APPLE for f in self.foods):
                self._spawn_regular_food("tier1", force_permanent=True)
                self.regular_refill_timer = self._next_regular_refill_delay()
            elif self.regular_refill_timer > 2.2:
                self.regular_refill_timer = self.rng.uniform(1.0, 2.2)
            if self.mode == GameMode.WALLS and self.apples_eaten % 2 == 0:
                self._spawn_wall()
            elif self.mode == GameMode.CHAOS and self.apples_eaten % 4 == 0:
                if len(self.walls) < (self.cols * self.rows) // 10:
                    self._spawn_wall()

        elif food.kind == FoodKind.GOLDEN:
            self.apples_eaten += 1
            pts = 40 * self.combo
            self.score += pts
            self.growth_pending += 2
            self.events.append(
                SimEvent("golden_eat", pos=food.pos, value=pts, combo=self.combo, food_kind=food.kind)
            )

        elif food.kind == FoodKind.CHRONO:
            pts = 20 * self.combo
            self.score += pts
            self.haste_timer = 0.0
            self.chrono_timer = CHRONO_DURATION_SEC
            self.events.append(
                SimEvent("powerup", pos=food.pos, value=pts, combo=self.combo, food_kind=food.kind, extra="SLOW")
            )

        elif food.kind == FoodKind.SHIELD:
            pts = 20 * self.combo
            self.score += pts
            self.has_shield = True
            self.events.append(
                SimEvent("powerup", pos=food.pos, value=pts, combo=self.combo, food_kind=food.kind, extra="SHIELD")
            )

        elif food.kind == FoodKind.GHOST:
            pts = 25 * self.combo
            self.score += pts
            self.invert_timer = 0.0
            self.ghost_timer = GHOST_DURATION_SEC
            self.events.append(
                SimEvent("powerup", pos=food.pos, value=pts, combo=self.combo, food_kind=food.kind, extra="PHASE")
            )

        # Track new best in real time
        if not self.is_demo and self.score > self.best_before_run and not self.new_best:
            self.new_best = True
            if self.best_before_run > 0:
                self.events.append(SimEvent("new_best", pos=food.pos, value=self.score))

        # Keep demo snake a pleasing visual length
        if self.is_demo and len(self.body) > 22:
            self.growth_pending = 0

    def _die(self, cause: str) -> None:
        self.alive = False
        self.death_cause = cause
        self.death_time = 0.0
        if self.is_demo:
            # Auto-reset demo seamlessly
            self.reset(mode=self.mode)
            return
        self.new_best = self.score > self.best_before_run
        if self.score > self.highscores.get(self.mode.value, 0):
            self.highscores[self.mode.value] = self.score
            save_highscores(self.highscores)
        self.events.append(SimEvent("die", pos=self.body[0], value=self.score, extra=cause))

    def _occupied_tiles(self) -> set[GridPos]:
        occ = set(self.body) | set(self.walls.keys())
        for f in self.foods:
            occ.add(f.pos)
        for p in self.portals:
            occ.add(p.a)
            occ.add(p.b)
        return occ

    def _random_empty_tile(self, margin: int = 0) -> GridPos | None:
        occ = self._occupied_tiles()
        candidates: list[GridPos] = []
        for y in range(margin, self.rows - margin):
            for x in range(margin, self.cols - margin):
                if (x, y) not in occ:
                    candidates.append((x, y))
        if not candidates:
            # Fallback to whole grid
            candidates = [
                (x, y)
                for y in range(self.rows)
                for x in range(self.cols)
                if (x, y) not in occ
            ]
        return self.rng.choice(candidates) if candidates else None

    def _spawn_food(
        self,
        kind: FoodKind,
        lifetime: float | None = None,
        variant: str = "tier1",
        points: int = 10,
        growth: int = 1,
    ) -> bool:
        pos = self._random_empty_tile()
        if pos is None:
            return False
        self.foods.append(
            FoodItem(
                pos=pos,
                kind=kind,
                age=0.0,
                lifetime=lifetime,
                variant=variant,
                points=points,
                growth=growth,
            )
        )
        return True

    def _spawn_regular_food(self, variant: str | None = None, force_permanent: bool = False) -> bool:
        """Spawn a regular edible with balanced randomized tier weights."""
        tier_map = {v: (p, g) for v, p, g, _ in REGULAR_FOOD_TIERS}
        if variant is not None and variant in tier_map:
            chosen = variant
        else:
            has_tier3 = any(f.kind == FoodKind.APPLE and f.variant == "tier3" for f in self.foods)
            candidates = [
                (v, w) for v, _, _, w in REGULAR_FOOD_TIERS if not (has_tier3 and v == "tier3")
            ]
            total_w = sum(w for _, w in candidates)
            roll = self.rng.random() * total_w
            chosen = candidates[0][0]
            acc = 0.0
            for v, w in candidates:
                acc += w
                if roll <= acc:
                    chosen = v
                    break
        pts, grow = tier_map[chosen]
        lifetime = None
        if chosen == "tier3" and not force_permanent:
            lifetime = self.rng.uniform(TIER3_LIFETIME_SEC - 1.5, TIER3_LIFETIME_SEC + 1.8)
        return self._spawn_food(FoodKind.APPLE, lifetime=lifetime, variant=chosen, points=pts, growth=grow)

    def _spawn_cursed_food(self) -> bool:
        """Spawn a shadow/cursed edible at a fair distance from the snake head."""
        hx, hy = self.body[0]
        occ = self._occupied_tiles()
        candidates = [
            (x, y)
            for y in range(self.rows)
            for x in range(self.cols)
            if (x, y) not in occ and abs(x - hx) + abs(y - hy) >= 3
        ]
        if not candidates:
            return False
        pos = self.rng.choice(candidates)
        lifetime = self.rng.uniform(CURSED_LIFETIME_SEC - 1.2, CURSED_LIFETIME_SEC + 1.5)
        kind_roll = self.rng.random()
        if kind_roll < 0.18:
            self.foods.append(
                FoodItem(
                    pos=pos,
                    kind=FoodKind.BLOAT,
                    age=0.0,
                    lifetime=lifetime,
                    variant="tonic",
                    points=25,
                    growth=3,
                )
            )
            return True
        if kind_roll < 0.33:
            self.foods.append(
                FoodItem(
                    pos=pos,
                    kind=FoodKind.HASTE,
                    age=0.0,
                    lifetime=lifetime,
                    variant="chrono",
                    points=20,
                    growth=0,
                )
            )
            return True
        if kind_roll < 0.48:
            self.foods.append(
                FoodItem(
                    pos=pos,
                    kind=FoodKind.INVERT,
                    age=0.0,
                    lifetime=lifetime,
                    variant="ghost",
                    points=25,
                    growth=0,
                )
            )
            return True
        total_w = sum(w for _, _, _, w in CURSED_FOOD_TIERS)
        roll = self.rng.random() * total_w
        chosen = CURSED_FOOD_TIERS[0]
        acc = 0.0
        for item in CURSED_FOOD_TIERS:
            acc += item[3]
            if roll <= acc:
                chosen = item
                break
        variant, penalty, shrink_amt, _ = chosen
        self.foods.append(
            FoodItem(
                pos=pos,
                kind=FoodKind.CURSED,
                age=0.0,
                lifetime=lifetime,
                variant=variant,
                points=penalty,
                growth=-shrink_amt,
            )
        )
        return True

    def _spawn_special_food(self) -> None:
        pool: list[FoodKind] = [FoodKind.GOLDEN, FoodKind.GOLDEN, FoodKind.CHRONO]
        if self.mode == GameMode.BLITZ:
            pool.append(FoodKind.GOLDEN)
        if len(self.body) >= 7:
            pool.append(FoodKind.SHRINK)
            if len(self.body) >= 14:
                pool.append(FoodKind.SHRINK)
        if self.mode != GameMode.ZEN:
            if not self.has_shield:
                pool.append(FoodKind.SHIELD)
            pool.append(FoodKind.GHOST)
        kind = self.rng.choice(pool)
        if kind == FoodKind.GOLDEN:
            life = self.rng.uniform(GOLDEN_LIFETIME_SEC - 1.0, GOLDEN_LIFETIME_SEC + 1.5)
            self._spawn_food(kind, lifetime=life, points=40, growth=2)
        elif kind == FoodKind.SHRINK:
            life = self.rng.uniform(SHRINK_LIFETIME_SEC - 1.0, SHRINK_LIFETIME_SEC + 1.5)
            self._spawn_food(kind, lifetime=life, points=15, growth=-3)
        else:
            life = self.rng.uniform(SPECIAL_LIFETIME_SEC - 1.0, SPECIAL_LIFETIME_SEC + 1.5)
            self._spawn_food(kind, lifetime=life)

    def _spawn_portal_pair(self, color_idx: int) -> None:
        a = self._random_empty_tile(margin=2)
        if a is None:
            return
        # Ensure partner portal is far enough away to be fun
        occ = self._occupied_tiles() | {a}
        candidates = [
            (x, y)
            for y in range(2, self.rows - 2)
            for x in range(2, self.cols - 2)
            if (x, y) not in occ and abs(x - a[0]) + abs(y - a[1]) >= 8
        ]
        if not candidates:
            return
        b = self.rng.choice(candidates)
        self.portals.append(PortalPair(a=a, b=b, color_idx=color_idx))

    def _spawn_wall(self) -> None:
        if len(self.walls) >= (self.cols * self.rows) // 5:
            return
        occ = self._occupied_tiles()
        hx, hy = self.body[0]
        candidates: list[GridPos] = []
        for y in range(1, self.rows - 1):
            for x in range(1, self.cols - 1):
                p = (x, y)
                if p in occ:
                    continue
                # Keep a fair clearance from snake head and straight ahead path
                if abs(x - hx) + abs(y - hy) < 4:
                    continue
                if (x - hx) * self.direction[0] > 0 and abs(y - hy) <= 1 and abs(x - hx) < 6:
                    continue
                candidates.append(p)
        if not candidates:
            return
        # Pick one that keeps the board well-connected
        self.rng.shuffle(candidates)
        for p in candidates[:8]:
            self.walls[p] = WallBlock(pos=p, spawn_age=0.0)
            if self._food_reachable():
                self.events.append(SimEvent("wall_spawn", pos=p))
                return
            self.walls.pop(p, None)

    def _food_reachable(self) -> bool:
        safe_foods = [f for f in self.foods if f.kind not in CURSED_FOOD_KINDS]
        if not safe_foods:
            return True
        target = safe_foods[0].pos
        start = self.body[0]
        blocked = set(self.walls.keys()) | set(list(self.body)[1:-1])
        q: deque[GridPos] = deque([start])
        seen = {start}
        while q:
            cur = q.popleft()
            if cur == target:
                return True
            for d in ALL_DIRS:
                nx, ny = cur[0] + d[0], cur[1] + d[1]
                if self.wraps:
                    nx %= self.cols
                    ny %= self.rows
                elif nx < 0 or nx >= self.cols or ny < 0 or ny >= self.rows:
                    continue
                nxt = (nx, ny)
                if nxt in seen or nxt in blocked:
                    continue
                seen.add(nxt)
                q.append(nxt)
        return False

    def _flood_count(self, start: GridPos, limit: int = 120) -> int:
        ex_start = self._portal_exit(start)
        if ex_start is not None:
            start = ex_start
        blocked = set(self.walls.keys()) | self._body_collision_set()
        q: deque[GridPos] = deque([start])
        seen = {start}
        while q and len(seen) < limit:
            cur = q.popleft()
            for d in ALL_DIRS:
                nx, ny = cur[0] + d[0], cur[1] + d[1]
                if self.wraps:
                    nx %= self.cols
                    ny %= self.rows
                elif nx < 0 or nx >= self.cols or ny < 0 or ny >= self.rows:
                    continue
                nxt = (nx, ny)
                ex = self._portal_exit(nxt)
                if ex is not None:
                    nxt = ex
                if nxt in seen or nxt in blocked:
                    continue
                seen.add(nxt)
                q.append(nxt)
        return len(seen)

    def nearest_food_pos(self) -> GridPos | None:
        safe_foods = [f for f in self.foods if f.kind not in CURSED_FOOD_KINDS]
        if not safe_foods:
            return None
        hx, hy = self.body[0]

        def _dist(f: FoodItem) -> int:
            dx = abs(f.pos[0] - hx)
            dy = abs(f.pos[1] - hy)
            if self.wraps:
                dx = min(dx, self.cols - dx)
                dy = min(dy, self.rows - dy)
            return dx + dy

        return min(safe_foods, key=_dist).pos

    def choose_ai_direction(self) -> Direction | None:
        """Smart autonomous pilot for the live animated title screen."""
        target = self.nearest_food_pos()
        legal: list[Direction] = [
            d
            for d in ALL_DIRS
            if not is_opposite(d, self.direction) and not self._is_lethal(self._peek_next_pos(d))
        ]
        if not legal:
            return None

        best_dir = legal[0]
        best_score = -1e9
        for d in legal:
            nxt = self._peek_next_pos(d)
            ex = self._portal_exit(nxt)
            eval_pos = ex if ex is not None else nxt
            space = self._flood_count(eval_pos, limit=90)
            dist = 0
            if target is not None:
                dx = abs(eval_pos[0] - target[0])
                dy = abs(eval_pos[1] - target[1])
                if self.wraps:
                    dx = min(dx, self.cols - dx)
                    dy = min(dy, self.rows - dy)
                dist = dx + dy
            # Prefer lots of open space (avoid self-trapping), then chase food gently
            straight_bonus = 0.35 if d == self.direction else 0.0
            score = space * 1.4 - dist * 1.1 + straight_bonus + self.rng.uniform(-0.15, 0.15)
            if space < len(self.body) + 2:
                score -= 200.0
            if score > best_score:
                best_score = score
                best_dir = d
        return best_dir
