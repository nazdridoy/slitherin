"""Unit tests for SnakeSimulation core invariants."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from slitherin.config import (
    DIR_DOWN,
    DIR_LEFT,
    DIR_RIGHT,
    DIR_UP,
    FoodKind,
    GameMode,
)
from slitherin.engine import FoodItem, PortalPair, SnakeSimulation, WallBlock, load_highscores, save_highscores


class TestSnakeSimulation(unittest.TestCase):
    def test_input_queue_prevents_reverse_and_preserves_rapid_turns(self) -> None:
        sim = SnakeSimulation(mode=GameMode.CLASSIC, seed=1)
        # Moving right initially -> cannot reverse left directly
        self.assertFalse(sim.queue_direction(DIR_LEFT))
        # Rapid UP then LEFT should queue cleanly!
        self.assertTrue(sim.queue_direction(DIR_UP))
        self.assertTrue(sim.queue_direction(DIR_LEFT))
        self.assertEqual(list(sim.input_queue), [DIR_UP, DIR_LEFT])

        start_head = sim.head
        sim._step()
        self.assertEqual(sim.direction, DIR_UP)
        self.assertEqual(sim.head, (start_head[0], start_head[1] - 1))
        sim._step()
        self.assertEqual(sim.direction, DIR_LEFT)
        self.assertEqual(sim.head, (start_head[0] - 1, start_head[1] - 1))

    def test_eat_apple_grows_and_builds_combo(self) -> None:
        sim = SnakeSimulation(mode=GameMode.CLASSIC, seed=2)
        hx, hy = sim.head
        sim.foods = [FoodItem(pos=(hx + 1, hy), kind=FoodKind.APPLE)]
        initial_len = len(sim.body)
        sim._step()
        self.assertEqual(len(sim.body), initial_len + 1)
        self.assertEqual(sim.score, 10)
        self.assertEqual(sim.apples_eaten, 1)
        self.assertTrue(len(sim.swallow_waves) >= 1)

        # Eating immediately again increments combo to x2
        hx2, hy2 = sim.head
        sim.foods = [FoodItem(pos=(hx2 + 1, hy2), kind=FoodKind.APPLE)]
        sim._step()
        self.assertEqual(sim.combo, 2)
        self.assertEqual(sim.score, 30)

    def test_wrap_mode_teleports_across_edges(self) -> None:
        sim = SnakeSimulation(cols=10, rows=8, mode=GameMode.WRAP, seed=3)
        sim.body.clear()
        sim.body.extend([(9, 3), (8, 3), (7, 3)])
        sim.direction = DIR_RIGHT
        sim._step()
        self.assertTrue(sim.alive)
        self.assertTrue(sim.head_wrapped)
        self.assertEqual(sim.head, (0, 3))

    def test_portal_mode_teleports_through_pair(self) -> None:
        sim = SnakeSimulation(cols=16, rows=12, mode=GameMode.PORTALS, seed=4)
        sim.portals = [PortalPair(a=(10, 6), b=(2, 2), color_idx=0)]
        sim.body.clear()
        sim.body.extend([(9, 6), (8, 6), (7, 6)])
        sim.direction = DIR_RIGHT
        sim._step()
        self.assertTrue(sim.alive)
        self.assertEqual(sim.head, (2, 2))
        self.assertEqual(sim.head_portal_pair, ((10, 6), (2, 2)))

    def test_shield_saves_from_wall_and_obstacle(self) -> None:
        sim = SnakeSimulation(cols=10, rows=8, mode=GameMode.CLASSIC, seed=5)
        sim.body.clear()
        sim.body.extend([(9, 4), (8, 4), (7, 4)])
        sim.direction = DIR_RIGHT
        sim.has_shield = True
        sim._step()
        self.assertTrue(sim.alive)
        self.assertFalse(sim.has_shield)

    def test_zen_mode_never_dies(self) -> None:
        sim = SnakeSimulation(cols=10, rows=8, mode=GameMode.ZEN, seed=6)
        sim.body.clear()
        sim.body.extend([(5, 4), (6, 4), (6, 3), (5, 3), (4, 3), (4, 4)])
        sim.direction = DIR_DOWN
        sim._step()
        self.assertTrue(sim.alive)

    def test_ai_demo_runs_150_steps_safely(self) -> None:
        sim = SnakeSimulation(mode=GameMode.PORTALS, seed=42, is_demo=True)
        for _ in range(150):
            d = sim.choose_ai_direction()
            if d is not None:
                sim.queue_direction(d)
            sim._step()
            self.assertTrue(sim.alive)

    def test_multiple_varied_regular_edibles_and_tiers(self) -> None:
        sim = SnakeSimulation(mode=GameMode.CLASSIC, seed=11)
        regular = [f for f in sim.foods if f.kind == FoodKind.APPLE]
        self.assertEqual(len(regular), 2)
        self.assertTrue(any(f.variant == "tier1" for f in regular))

        # Refill timer gradually tops up to target_regular_foods (3) instead of flooding instantly
        sim.regular_refill_timer = 0.01
        sim._update_timers(0.05)
        self.assertEqual(sum(1 for f in sim.foods if f.kind == FoodKind.APPLE), 3)

        # Eating a tier3 edible awards 35 pts, grows by 2, and does not force an instant 3rd spawn
        hx, hy = sim.head
        sim.foods = [
            FoodItem(pos=(hx + 1, hy), kind=FoodKind.APPLE, variant="tier3", points=35, growth=2),
            FoodItem(pos=(2, 2), kind=FoodKind.APPLE, variant="tier1", points=10, growth=1),
        ]
        sim.regular_refill_timer = 5.0
        initial_len = len(sim.body)
        sim._step()
        self.assertEqual(sim.score, 35)
        self.assertEqual(sim.growth_pending, 1)
        sim._step()
        self.assertEqual(len(sim.body), initial_len + 2)
        self.assertEqual(sum(1 for f in sim.foods if f.kind == FoodKind.APPLE), 1)

    def test_cursed_edible_and_rare_shrink_tonic(self) -> None:
        sim = SnakeSimulation(mode=GameMode.CLASSIC, seed=19)
        sim.body.clear()
        sim.body.extend([(8, 6), (7, 6), (6, 6), (5, 6), (4, 6), (3, 6), (2, 6), (1, 6)])
        sim.direction = DIR_RIGHT
        sim.score = 100
        sim.combo = 3
        sim.combo_timer = 3.0

        # Cursed item deducts points, breaks combo, shrinks length by 2
        sim.foods = [
            FoodItem(pos=(9, 6), kind=FoodKind.CURSED, variant="tier2", points=25, growth=-2, lifetime=10.0),
            FoodItem(pos=(2, 2), kind=FoodKind.APPLE, variant="tier1", points=10, growth=1),
        ]
        sim._step()
        self.assertEqual(sim.score, 75)
        self.assertEqual(sim.combo, 1)
        self.assertEqual(len(sim.body), 6)

        # Shield purifies cursed edible without point/combo/length loss
        sim.has_shield = True
        sim.combo = 2
        sim.combo_timer = 3.0
        sim.foods.append(FoodItem(pos=(10, 6), kind=FoodKind.CURSED, variant="tier3", points=35, growth=-3, lifetime=10.0))
        sim._step()
        self.assertFalse(sim.has_shield)
        self.assertEqual(sim.score, 75)
        self.assertEqual(sim.combo, 2)
        self.assertEqual(len(sim.body), 6)

        # Rare shrink tonic trims length by 3 with NO point deduction and boosts combo
        sim.foods.append(FoodItem(pos=(11, 6), kind=FoodKind.SHRINK, points=15, growth=-3, lifetime=10.0))
        sim._step()
        self.assertEqual(sim.score, 75 + 15 * 3)
        self.assertEqual(sim.combo, 3)
        self.assertEqual(len(sim.body), 3)

        # Score never drops below zero and length never drops below MIN_SNAKE_LENGTH (3)
        sim.score = 5
        sim.foods.append(FoodItem(pos=(12, 6), kind=FoodKind.CURSED, variant="tier3", points=35, growth=-3, lifetime=10.0))
        sim._step()
        self.assertEqual(sim.score, 0)
        self.assertEqual(len(sim.body), 3)

    def test_nearest_food_ignores_cursed(self) -> None:
        sim = SnakeSimulation(mode=GameMode.CLASSIC, seed=21)
        hx, hy = sim.head
        sim.foods = [
            FoodItem(pos=(hx + 1, hy), kind=FoodKind.CURSED, variant="tier1", points=15, growth=-2, lifetime=10.0),
            FoodItem(pos=(hx + 2, hy), kind=FoodKind.BLOAT, variant="tonic", points=25, growth=3, lifetime=10.0),
            FoodItem(pos=(2, 2), kind=FoodKind.APPLE, variant="tier1", points=10, growth=1),
        ]
        self.assertEqual(sim.nearest_food_pos(), (2, 2))

    def test_cursed_bloat_tonic_increases_length_and_decreases_score(self) -> None:
        sim = SnakeSimulation(cols=16, rows=12, mode=GameMode.CLASSIC, seed=22)
        sim.body.clear()
        sim.body.extend([(6, 6), (5, 6), (4, 6), (3, 6), (2, 6)])
        sim.direction = DIR_RIGHT
        sim.score = 100
        sim.combo = 4
        sim.combo_timer = 3.0
        sim.best_before_run = 90
        sim.new_best = True
        sim.foods = [
            FoodItem(pos=(7, 6), kind=FoodKind.BLOAT, variant="tonic", points=25, growth=3, lifetime=10.0),
            FoodItem(pos=(2, 2), kind=FoodKind.APPLE, variant="tier1", points=10, growth=1),
        ]
        # Step 1: eat Bloat Tonic -> score drops 100 -> 75 (<= 90 so new_best clears), combo -> 1, +3 pending growth
        sim._step()
        self.assertEqual(sim.score, 75)
        self.assertEqual(sim.combo, 1)
        self.assertFalse(sim.new_best)
        self.assertEqual(len(sim.body), 6)  # +1 on step, +2 growth_pending remaining
        self.assertEqual(sim.growth_pending, 2)

        events = sim.drain_events()
        cursed_ev = [e for e in events if e.kind == "cursed_eat"]
        self.assertEqual(len(cursed_ev), 1)
        self.assertEqual(cursed_ev[0].value, -25)
        self.assertEqual(cursed_ev[0].extra, "+3")

        # Advance 2 more steps -> snake finishes growing by all 3 segments (5 -> 8)
        sim._step()
        sim._step()
        self.assertEqual(len(sim.body), 8)

        # Shield purifies Bloat Tonic without score/combo/length penalty
        sim.has_shield = True
        sim.score = 80
        sim.combo = 2
        sim.combo_timer = 2.0
        sim.foods.append(
            FoodItem(pos=(10, 6), kind=FoodKind.BLOAT, variant="tonic", points=25, growth=3, lifetime=10.0)
        )
        sim._step()
        self.assertFalse(sim.has_shield)
        self.assertEqual(sim.score, 80)
        self.assertEqual(sim.combo, 2)
        self.assertEqual(len(sim.body), 8)

    def test_cursed_haste_and_invert_powerups(self) -> None:
        sim = SnakeSimulation(cols=16, rows=12, mode=GameMode.CLASSIC, seed=23)
        sim.body.clear()
        sim.body.extend([(6, 6), (5, 6), (4, 6), (3, 6), (2, 6)])
        sim.direction = DIR_RIGHT
        sim.score = 100
        sim.combo = 3
        sim.combo_timer = 3.0
        sim.chrono_timer = 4.0
        base_speed = sim.ticks_per_sec

        # Eat HASTE: cancels SLOW, speeds up, deducts 20 pts, resets combo
        sim.foods = [
            FoodItem(pos=(7, 6), kind=FoodKind.HASTE, variant="chrono", points=20, growth=0, lifetime=10.0),
            FoodItem(pos=(2, 2), kind=FoodKind.APPLE, variant="tier1", points=10, growth=1),
        ]
        sim._step()
        self.assertEqual(sim.score, 80)
        self.assertEqual(sim.combo, 1)
        self.assertEqual(sim.chrono_timer, 0.0)
        self.assertGreater(sim.haste_timer, 0.0)
        self.assertGreater(sim.ticks_per_sec, base_speed)

        # Eat INVERT: cancels PHASE, enables invert_timer, deducts 25 pts
        sim.ghost_timer = 3.0
        sim.foods.append(
            FoodItem(pos=(8, 6), kind=FoodKind.INVERT, variant="ghost", points=25, growth=0, lifetime=10.0)
        )
        sim._step()
        self.assertEqual(sim.score, 55)
        self.assertEqual(sim.ghost_timer, 0.0)
        self.assertGreater(sim.invert_timer, 0.0)

        # Inverted controls flip UP -> DOWN and never cause an illegal 180 reversal
        sim.queue_direction(DIR_UP)
        self.assertEqual(list(sim.input_queue), [DIR_DOWN])
        sim.input_queue.clear()
        self.assertFalse(sim.queue_direction(DIR_RIGHT))  # flipped to LEFT (opposite of RIGHT)

        # Helpful CHRONO clears HASTE and GHOST clears INVERT
        sim.foods.append(FoodItem(pos=(9, 6), kind=FoodKind.CHRONO, points=20, growth=0, lifetime=10.0))
        sim._step()
        self.assertEqual(sim.haste_timer, 0.0)
        self.assertGreater(sim.chrono_timer, 0.0)
        sim.foods.append(FoodItem(pos=(10, 6), kind=FoodKind.GHOST, points=25, growth=0, lifetime=10.0))
        sim._step()
        self.assertEqual(sim.invert_timer, 0.0)
        self.assertGreater(sim.ghost_timer, 0.0)

    def test_classic_wall_death_and_score(self) -> None:
        sim = SnakeSimulation(cols=8, rows=8, mode=GameMode.CLASSIC, is_demo=True)
        # Turn off demo so _die actually sets alive=False
        sim.is_demo = False
        sim.body.clear()
        sim.body.extend([(7, 3), (6, 3), (5, 3)])
        sim.direction = DIR_RIGHT
        sim._step()
        self.assertFalse(sim.alive)
        self.assertEqual(sim.death_cause, "wall")

    def test_tailbite_mode_severs_small_tail_piece_and_deducts_proportional_score(self) -> None:
        sim = SnakeSimulation(cols=12, rows=10, mode=GameMode.TAILBITE, seed=31)
        # 10-segment snake coiled so moving DOWN from (5, 5) hits index 8 at (5, 6)
        sim.body.clear()
        sim.body.extend([
            (5, 5), (4, 5), (3, 5), (3, 6), (3, 7),
            (4, 7), (5, 7), (6, 7), (5, 6), (6, 6),
        ])
        sim.direction = DIR_DOWN
        sim.score = 200
        sim.combo = 3
        sim.combo_timer = 2.0
        sim._step()

        self.assertTrue(sim.alive)
        # Index 8 hit -> kept [new_head] + body[:8] = 9 segments (10% lost)
        self.assertEqual(len(sim.body), 9)
        self.assertEqual(sim.head, (5, 6))
        self.assertEqual(sim.score, 180)
        self.assertEqual(sim.combo, 1)

        events = sim.drain_events()
        bite_events = [e for e in events if e.kind == "tail_bite"]
        sever_events = [e for e in events if e.kind == "tail_sever"]
        self.assertEqual(len(bite_events), 1)
        self.assertEqual(bite_events[0].value, -20)
        self.assertEqual(bite_events[0].extra, "-10%")
        self.assertEqual(len(sever_events), 1)
        self.assertEqual(sever_events[0].pos, (6, 6))

    def test_tailbite_mode_severs_most_of_body_near_neck(self) -> None:
        sim = SnakeSimulation(cols=12, rows=10, mode=GameMode.TAILBITE, seed=32)
        # 10-segment snake coiled so moving DOWN from (5, 4) hits index 3 at (5, 5)
        sim.body.clear()
        sim.body.extend([
            (5, 4), (6, 4), (6, 5), (5, 5), (4, 5),
            (3, 5), (2, 5), (1, 5), (1, 6), (2, 6),
        ])
        sim.direction = DIR_DOWN
        sim.score = 200
        sim._step()

        self.assertTrue(sim.alive)
        # Index 3 hit -> kept [new_head] + body[:3] = 4 segments (60% lost)
        self.assertEqual(len(sim.body), 4)
        self.assertEqual(sim.score, 80)

    def test_tailbite_mode_walls_still_lethal_and_shield_preserved_on_self_bite(self) -> None:
        sim = SnakeSimulation(cols=10, rows=8, mode=GameMode.TAILBITE, seed=33)
        sim.body.clear()
        sim.body.extend([
            (5, 4), (6, 4), (6, 5), (5, 5), (4, 5), (3, 5),
        ])
        sim.direction = DIR_DOWN
        sim.has_shield = True
        sim.score = 100
        sim._step()
        self.assertTrue(sim.alive)
        self.assertTrue(sim.has_shield)
        self.assertEqual(len(sim.body), 4)

        # Wall collision without shield still kills
        sim.has_shield = False
        sim.body.clear()
        sim.body.extend([(9, 3), (8, 3), (7, 3)])
        sim.direction = DIR_RIGHT
        sim._step()
        self.assertFalse(sim.alive)
        self.assertEqual(sim.death_cause, "wall")

    def test_tailbite_clears_new_best_if_score_drops_below_previous_best(self) -> None:
        sim = SnakeSimulation(cols=12, rows=10, mode=GameMode.TAILBITE, seed=34)
        sim.best_before_run = 100
        sim.highscores[GameMode.TAILBITE.value] = 100
        hx, hy = sim.head
        sim.score = 95
        sim.foods = [FoodItem(pos=(hx + 1, hy), kind=FoodKind.APPLE)]
        sim._step()
        self.assertTrue(sim.new_best)
        self.assertEqual(sim.score, 105)

        # Bite 60% of body -> score drops to 42 (<= 100), so new_best clears
        sim.body.clear()
        sim.body.extend([
            (5, 4), (6, 4), (6, 5), (5, 5), (4, 5),
            (3, 5), (2, 5), (1, 5), (1, 6), (2, 6),
        ])
        sim.direction = DIR_DOWN
        sim._step()
        self.assertEqual(sim.score, 42)
        self.assertFalse(sim.new_best)

        # Dying afterwards should keep new_best False and not overwrite highscore 100
        sim.body.clear()
        sim.body.extend([(11, 4), (10, 4), (9, 4)])
        sim.direction = DIR_RIGHT
        sim._step()
        self.assertFalse(sim.alive)
        self.assertFalse(sim.new_best)
        self.assertEqual(sim.highscores[GameMode.TAILBITE.value], 100)

    def test_tailbite_ai_demo_runs_300_steps_safely(self) -> None:
        sim = SnakeSimulation(mode=GameMode.TAILBITE, seed=99, is_demo=True)
        for _ in range(300):
            d = sim.choose_ai_direction()
            if d is not None:
                sim.queue_direction(d)
            sim._step()
            self.assertTrue(sim.alive)

    def test_blitz_and_chaos_modes_setup_and_pacing(self) -> None:
        blitz = SnakeSimulation(mode=GameMode.BLITZ, seed=55)
        classic = SnakeSimulation(mode=GameMode.CLASSIC, seed=55)
        self.assertTrue(blitz.wraps)
        self.assertEqual(blitz.target_regular_foods, 5)
        self.assertGreater(blitz.ticks_per_sec, classic.ticks_per_sec)
        self.assertEqual(sum(1 for f in blitz.foods if f.kind == FoodKind.APPLE), 4)

        chaos = SnakeSimulation(mode=GameMode.CHAOS, seed=56)
        self.assertTrue(chaos.wraps)
        self.assertEqual(chaos.target_regular_foods, 4)
        self.assertEqual(len(chaos.portals), 1)
        self.assertLessEqual(chaos.cursed_spawn_timer, 7.0)
        # Chaos starts with bonus special + cursed items already on the board
        self.assertTrue(any(f.kind not in (FoodKind.APPLE,) for f in chaos.foods))
        # Self-collision in Chaos severs the tail rather than killing
        chaos.body.clear()
        chaos.body.extend([(5, 4), (6, 4), (6, 5), (5, 5), (4, 5), (3, 5)])
        chaos.direction = DIR_DOWN
        chaos.score = 100
        chaos._step()
        self.assertTrue(chaos.alive)
        self.assertLess(len(chaos.body), 6)

    def test_portal_exit_collision_validation_and_shield(self) -> None:
        # 1. Portal exit blocked by obstacle wall kills without shield
        sim = SnakeSimulation(cols=16, rows=12, mode=GameMode.PORTALS, seed=71)
        sim.portals = [PortalPair(a=(6, 6), b=(10, 6), color_idx=0)]
        sim.walls = {(10, 6): WallBlock(pos=(10, 6))}
        sim.body.clear()
        sim.body.extend([(5, 6), (4, 6), (3, 6)])
        sim.direction = DIR_RIGHT
        self.assertTrue(sim._is_lethal((6, 6)))
        sim._step()
        self.assertFalse(sim.alive)
        self.assertEqual(sim.death_cause, "obstacle")

        # 2. With Shield, portal exit obstacle is shattered and snake teleports through
        sim2 = SnakeSimulation(cols=16, rows=12, mode=GameMode.PORTALS, seed=72)
        sim2.portals = [PortalPair(a=(6, 6), b=(10, 6), color_idx=0)]
        sim2.walls = {(10, 6): WallBlock(pos=(10, 6))}
        sim2.has_shield = True
        sim2.body.clear()
        sim2.body.extend([(5, 6), (4, 6), (3, 6)])
        sim2.direction = DIR_RIGHT
        sim2._step()
        self.assertTrue(sim2.alive)
        self.assertFalse(sim2.has_shield)
        self.assertNotIn((10, 6), sim2.walls)
        self.assertEqual(sim2.head, (10, 6))

        # 3. Portal exit blocked by self-body kills in PORTALS mode without shield/ghost
        sim3 = SnakeSimulation(cols=16, rows=12, mode=GameMode.PORTALS, seed=73)
        sim3.portals = [PortalPair(a=(6, 6), b=(4, 5), color_idx=0)]
        sim3.body.clear()
        sim3.body.extend([(5, 6), (4, 6), (4, 5), (4, 4), (3, 4)])
        sim3.direction = DIR_RIGHT
        sim3._step()
        self.assertFalse(sim3.alive)
        self.assertEqual(sim3.death_cause, "self")

        # 4. In CHAOS mode, portal exit blocked by self-body severs tail instead of dying
        sim4 = SnakeSimulation(cols=16, rows=12, mode=GameMode.CHAOS, seed=74)
        sim4.portals = [PortalPair(a=(6, 6), b=(4, 5), color_idx=0)]
        sim4.walls.clear()
        sim4.body.clear()
        sim4.body.extend([(5, 6), (4, 6), (4, 5), (3, 5), (2, 5), (1, 5)])
        sim4.direction = DIR_RIGHT
        sim4.score = 100
        sim4._step()
        self.assertTrue(sim4.alive)
        self.assertEqual(sim4.head, (4, 5))
        self.assertEqual(sim4.head_portal_pair, ((6, 6), (4, 5)))
        self.assertLess(len(sim4.body), 6)

    def test_highscores_atomic_save_and_corrupt_load_recovery(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "highscores.json"
            save_highscores({"classic": 500, "wrap": -10}, p)
            loaded = load_highscores(p)
            self.assertEqual(loaded["classic"], 500)
            self.assertEqual(loaded["wrap"], 0)
            # Ensure no temp files were left behind
            self.assertEqual(list(Path(tmp).glob("*.tmp")), [])

            # Corrupt JSON falls back cleanly to zeroed defaults
            p.write_text("{not valid json", encoding="utf-8")
            recovered = load_highscores(p)
            self.assertEqual(recovered[GameMode.CLASSIC.value], 0)
            self.assertIn(GameMode.CHAOS.value, recovered)

            # Negative, bool, and non-numeric entries are sanitized
            p.write_text('{"classic": 250, "wrap": -5, "blitz": "bad", "zen": true}', encoding="utf-8")
            sanitized = load_highscores(p)
            self.assertEqual(sanitized["classic"], 250)
            self.assertEqual(sanitized["wrap"], 0)
            self.assertEqual(sanitized["blitz"], 0)
            self.assertEqual(sanitized["zen"], 0)

    def test_coyote_grace_accepts_buffered_safe_turn(self) -> None:
        sim = SnakeSimulation(cols=10, rows=8, mode=GameMode.CLASSIC, seed=81)
        sim.body.clear()
        sim.body.extend([(9, 4), (8, 4), (7, 4)])
        sim.direction = DIR_RIGHT
        sim.tick_accum = sim.tick_interval  # right at wall-impact tick
        sim.update(0.01)
        self.assertTrue(sim.alive)
        self.assertTrue(sim.coyote_active)
        # Pressing a safe perpendicular turn clears coyote grace immediately
        self.assertTrue(sim.queue_direction(DIR_UP))
        self.assertFalse(sim.coyote_active)
        sim.update(0.01)
        self.assertTrue(sim.alive)
        self.assertEqual(sim.head, (9, 3))

    def test_coyote_grace_duration_consistent_across_frame_rates(self) -> None:
        from slitherin.config import COYOTE_GRACE_SEC

        for fps in (20, 30, 60, 144):
            dt = 1.0 / fps
            sim = SnakeSimulation(cols=10, rows=8, mode=GameMode.CLASSIC, seed=82)
            sim.body.clear()
            sim.body.extend([(9, 4), (8, 4), (7, 4)])
            sim.direction = DIR_RIGHT
            # Position accumulator right at collision boundary with zero overshoot
            sim.tick_accum = sim.tick_interval
            elapsed = 0.0
            while sim.alive and elapsed < 0.25:
                sim.update(dt)
                elapsed += dt
            self.assertFalse(sim.alive, f"Expected death at {fps} FPS")
            # Death must occur at or after COYOTE_GRACE_SEC (never early from double-counting)
            self.assertGreaterEqual(elapsed + 1e-9, COYOTE_GRACE_SEC, f"Too early at {fps} FPS: {elapsed:.4f}s")
            self.assertLessEqual(elapsed, COYOTE_GRACE_SEC + dt + 1e-6, f"Too late at {fps} FPS: {elapsed:.4f}s")

    def test_portal_exit_vacating_tail_growth_shield_and_cooldown(self) -> None:
        # 1. Portal exit on vacating tail (no growth_pending) is legal
        sim = SnakeSimulation(cols=16, rows=12, mode=GameMode.PORTALS, seed=83)
        sim.portals = [PortalPair(a=(6, 6), b=(3, 6), color_idx=0)]
        sim.body.clear()
        sim.body.extend([(5, 6), (4, 6), (3, 6)])
        sim.direction = DIR_RIGHT
        sim._step()
        self.assertTrue(sim.alive)
        self.assertEqual(sim.head, (3, 6))
        self.assertEqual(sim.portal_cooldown, 1)

        # 2. Portal exit on tail during pending growth is lethal without shield
        sim2 = SnakeSimulation(cols=16, rows=12, mode=GameMode.PORTALS, seed=84)
        sim2.portals = [PortalPair(a=(6, 6), b=(3, 6), color_idx=0)]
        sim2.body.clear()
        sim2.body.extend([(5, 6), (4, 6), (3, 6)])
        sim2.growth_pending = 1
        sim2.direction = DIR_RIGHT
        sim2._step()
        self.assertFalse(sim2.alive)
        self.assertEqual(sim2.death_cause, "self")

        # 3. Shield + portal + self-collision phases safely
        sim3 = SnakeSimulation(cols=16, rows=12, mode=GameMode.PORTALS, seed=85)
        sim3.portals = [PortalPair(a=(6, 6), b=(4, 5), color_idx=0)]
        sim3.body.clear()
        sim3.body.extend([(5, 6), (4, 6), (4, 5), (4, 4), (3, 4)])
        sim3.has_shield = True
        sim3.direction = DIR_RIGHT
        sim3._step()
        self.assertTrue(sim3.alive)
        self.assertFalse(sim3.has_shield)
        self.assertGreater(sim3.ghost_timer, 0.0)
        self.assertEqual(sim3.head, (4, 5))

        # 4. Portal cooldown prevents immediate re-entry on the very next step
        sim4 = SnakeSimulation(cols=16, rows=12, mode=GameMode.PORTALS, seed=86)
        sim4.portals = [PortalPair(a=(6, 6), b=(10, 6), color_idx=0)]
        sim4.body.clear()
        sim4.body.extend([(5, 6), (4, 6), (3, 6)])
        sim4.direction = DIR_RIGHT
        sim4._step()
        self.assertEqual(sim4.head, (10, 6))
        self.assertEqual(sim4.portal_cooldown, 1)
        sim4.direction = DIR_LEFT
        sim4.portals = [PortalPair(a=(9, 6), b=(2, 2), color_idx=0)]
        sim4._step()
        self.assertEqual(sim4.head, (9, 6))
        self.assertEqual(sim4.portal_cooldown, 0)

    def test_ai_wrapping_food_selection_and_portal_flood_count(self) -> None:
        # Wrapping-aware nearest_food_pos chooses tile across wrap edge
        sim = SnakeSimulation(cols=10, rows=8, mode=GameMode.WRAP, seed=87)
        sim.body.clear()
        sim.body.extend([(0, 4), (1, 4), (2, 4)])
        sim.foods = [
            FoodItem(pos=(9, 4), kind=FoodKind.APPLE, variant="tier1", points=10, growth=1),  # wrap dist = 1
            FoodItem(pos=(5, 4), kind=FoodKind.APPLE, variant="tier1", points=10, growth=1),  # manhattan dist = 5
        ]
        self.assertEqual(sim.nearest_food_pos(), (9, 4))

        # Portal-aware _flood_count escapes a walled pocket through a portal
        sim2 = SnakeSimulation(cols=10, rows=8, mode=GameMode.PORTALS, seed=88)
        sim2.body.clear()
        sim2.body.extend([(8, 6), (7, 6), (6, 6)])
        sim2.walls = {
            (0, 1): WallBlock(pos=(0, 1)),
            (1, 0): WallBlock(pos=(1, 0)),
            (1, 1): WallBlock(pos=(1, 1)),
        }
        sim2.portals = [PortalPair(a=(0, 0), b=(4, 4), color_idx=0)]
        self.assertGreater(sim2._flood_count((0, 0), limit=50), 10)


if __name__ == "__main__":
    unittest.main()
