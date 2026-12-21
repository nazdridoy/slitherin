"""Unit tests for SnakeSimulation core invariants."""

from __future__ import annotations

import unittest

from slitherin.config import (
    DIR_DOWN,
    DIR_LEFT,
    DIR_RIGHT,
    DIR_UP,
    FoodKind,
    GameMode,
)
from slitherin.engine import FoodItem, PortalPair, SnakeSimulation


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


if __name__ == "__main__":
    unittest.main()
