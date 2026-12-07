"""Tests for the convoy route choice (no going back) and its reaction to danger."""

import unittest

from src.models.connections import Corridor
from src.models.positions import MazeVertex
from src.persistence.scenario_loader import load_scenario
from src.simulation.convoy import choose_route
from src.simulation.game import Game
from src.structures.graph import Graph


def maze_with(edges):
    """Build a small maze with vertices P, Q, R, OUT and the given corridors.

    Each edge is a tuple (id, u, v). Positions and corridor values do not
    matter here because the tests pass their own weights w(e).
    """
    maze = Graph("GM")
    for vid in ("P", "Q", "R", "OUT"):
        maze.add_vertex(MazeVertex(vid, 0, 0))
    for eid, u, v in edges:
        maze.add_edge(Corridor(eid, u, v, 1, 1))
    return maze


class NoGoingBackTest(unittest.TestCase):
    """choose_route must avoid returning to the previous vertex when possible."""

    def test_uses_alternative_when_best_goes_back(self):
        # Convoy is at Q and came from P.
        maze = maze_with([("pq", "P", "Q"), ("pout", "P", "OUT"), ("qout", "Q", "OUT"),
                          ("qr", "Q", "R"), ("rout", "R", "OUT")])
        weights = {"pq": 1, "pout": 1, "qout": 100, "qr": 1, "rout": 200}
        decision = choose_route(maze, "Q", "P", "OUT", weights)
        # Best is Q-P-OUT (2) but it returns to P. Alternative Q-OUT (100) beats Q-R-OUT (201).
        self.assertTrue(decision.used_alternative)
        self.assertEqual(decision.path.vertices, ["Q", "OUT"])

    def test_goes_back_when_there_is_no_alternative(self):
        # Q is a dead end: the only way to OUT is going back through P.
        maze = maze_with([("pq", "P", "Q"), ("pout", "P", "OUT")])
        decision = choose_route(maze, "Q", "P", "OUT", {"pq": 1, "pout": 1})
        self.assertTrue(decision.backtracked)
        self.assertEqual(decision.path.vertices, ["Q", "P", "OUT"])

    def test_normal_choice_without_previous(self):
        # At the entrance there is no previous vertex, so no rule applies.
        maze = maze_with([("pq", "P", "Q"), ("qout", "Q", "OUT")])
        decision = choose_route(maze, "P", None, "OUT", {"pq": 1, "qout": 1})
        self.assertFalse(decision.used_alternative or decision.backtracked)


class DangerChangesRouteTest(unittest.TestCase):
    """With the real simple scenario: defenses make the convoy change its route."""

    def setUp(self):
        # Load the real JSON; it must have no validation errors.
        scenario, errors = load_scenario("data/escenario_simple.json")
        self.assertEqual(errors, [])
        self.scenario = scenario

    def first_move(self, game):
        """Advance the game until the convoy plans a route; return its next vertex.

        The convoy waits convoy_delay seconds at the entrance, so we step
        several times. Returns None if it never plans a route.
        """
        for _ in range(400):
            game.step()
            if game.convoy.planned_path is not None:
                return game.convoy.planned_path.vertices[1]
        return None

    def test_without_defense_takes_fastest_route(self):
        # No soldiers: every w(e) is just travel time, so it goes to M1.
        game = Game(self.scenario)
        game.confirm_towers()
        self.assertEqual(self.first_move(game), "M1")

    def test_artillery_pushes_convoy_to_other_side(self):
        # An artilleryman in T3 makes the M1 side dangerous, so it goes to M2.
        game = Game(self.scenario)
        game.confirm_towers()
        game.buy_soldier("artillery")
        self.assertTrue(game.move_soldiers(["S01"], "T3", "moto").ok)
        self.assertEqual(self.first_move(game), "M2")


if __name__ == "__main__":
    unittest.main()
