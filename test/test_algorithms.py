"""Unit tests for the graph algorithms in src/algorithms.

Run from the project root so that ``src`` can be imported.
"""

import math
import unittest

from src.algorithms.danger import Defender, corridor_danger, corridor_weight, damage_rate_at
from src.algorithms.floyd_warshall import floyd_warshall
from src.algorithms.mst import kruskal, tree_distances
from src.algorithms.shortest_path import dijkstra
from src.algorithms.tower_selection import select_towers
from src.algorithms.traversal import bfs_component, has_path
from src.models.connections import Corridor, Road
from src.models.positions import MazeVertex, Position
from src.structures.graph import Graph


def square_graph():
    """A-B-C-D square plus a diagonal A-C and an isolated vertex E."""
    graph = Graph("GE")
    for vid, x, y in [("A", 1, 1), ("B", 2, 1), ("C", 2, 2), ("D", 1, 2), ("E", 9, 9)]:
        graph.add_vertex(Position(vid, x, y, "transit"))
    graph.add_edge(Road("ab", "A", "B", foot_time=1))
    graph.add_edge(Road("bc", "B", "C", foot_time=1))
    graph.add_edge(Road("cd", "C", "D", foot_time=1))
    graph.add_edge(Road("da", "D", "A", foot_time=1))
    graph.add_edge(Road("ac", "A", "C", foot_time=3))
    return graph


# Weight function used by most tests: walking time of a road.
FOOT = lambda e: e.foot_time


class TraversalTest(unittest.TestCase):
    def test_component_excludes_isolated_vertex(self):
        graph = square_graph()
        # BFS from A reaches the square but never E, which has no edges.
        self.assertEqual(bfs_component(graph, "A"), {"A", "B", "C", "D"})
        self.assertFalse(has_path(graph, "A", "E"))


class DijkstraTest(unittest.TestCase):
    def test_cheapest_path_and_tie_break(self):
        graph = square_graph()
        path = dijkstra(graph, "A", "C", FOOT)
        self.assertEqual(path.cost, 2)
        # A-B-C and A-D-C cost the same; B < D, so B is settled first.
        self.assertEqual(path.vertices, ["A", "B", "C"])

    def test_no_path_returns_none(self):
        self.assertIsNone(dijkstra(square_graph(), "A", "E", FOOT))

    def test_filter_disables_edges(self):
        graph = square_graph()
        # Without ab and da the only way left is the diagonal A-C (cost 3).
        path = dijkstra(graph, "A", "C", FOOT, edge_filter=lambda e: e.id not in ("ab", "da"))
        self.assertEqual(path.vertices, ["A", "C"])
        self.assertEqual(path.cost, 3)

    def test_banned_first_vertex(self):
        graph = square_graph()
        # The first move may not go to B, so the path must start through D.
        path = dijkstra(graph, "A", "C", FOOT, banned_first_vertex="B")
        self.assertEqual(path.vertices, ["A", "D", "C"])


class MstTest(unittest.TestCase):
    def test_kruskal_weight_and_tie_break(self):
        graph = square_graph()
        tree, total = kruskal(graph, {"A", "B", "C", "D"}, FOOT)
        self.assertEqual(total, 3)
        # Four edges weigh 1; sorted by id: ab, bc, cd closes the tree first.
        self.assertEqual([e.id for e in tree], ["ab", "bc", "cd"])

    def test_tree_distances_follow_tree_not_graph(self):
        graph = square_graph()
        tree, _ = kruskal(graph, {"A", "B", "C", "D"}, FOOT)
        distance, parent = tree_distances(tree, "A", FOOT)
        # In the graph A-D costs 1, but along the tree it is A-B-C-D = 3.
        self.assertEqual(distance["D"], 3)
        self.assertEqual(parent["D"], "C")


class FloydWarshallTest(unittest.TestCase):
    def test_matches_dijkstra(self):
        graph = square_graph()
        table = floyd_warshall(graph, FOOT)
        # All-pairs results must agree with running Dijkstra pair by pair.
        for a in "ABCD":
            for b in "ABCD":
                self.assertAlmostEqual(table[a][b], dijkstra(graph, a, b, FOOT).cost)
        # E is isolated, so it stays unreachable (infinity).
        self.assertEqual(table["A"]["E"], math.inf)


def small_maze():
    """Maze with a P-Q-R line and a branch Q-S; each corridor takes 10 s."""
    maze = Graph("GM")
    for vid, x, y in [("P", 0, 0), ("Q", 10, 0), ("R", 20, 0), ("S", 10, 10)]:
        maze.add_vertex(MazeVertex(vid, x, y))
    maze.add_edge(Corridor("pq", "P", "Q", 10, 1))
    maze.add_edge(Corridor("qr", "Q", "R", 10, 2))
    maze.add_edge(Corridor("qs", "Q", "S", 10, 1))
    return maze


class TowerSelectionTest(unittest.TestCase):
    def test_greedy_choice_and_recalculated_coverage(self):
        maze = small_maze()
        # X watches pq and qr (midpoints (5,0) and (15,0)); Y watches qr only; Z watches qs.
        x = Position("X", 10, -3, "candidate", watch_radius=6)
        y = Position("Y", 15, 2, "candidate", watch_radius=3)
        z = Position("Z", 10, 6, "candidate", watch_radius=2)
        # DT(B,p): tree distance from the base to each candidate.
        dt = {"X": 10.0, "Y": 0.0, "Z": 0.0}
        plan = select_towers([x, y, z], maze, dt, max_towers=3, d0=10)
        # S(X) = 20 / (1 + 10/10) = 10; S(Y) = 10; S(Z) = 10. Tie -> smaller DT -> Y, then Z.
        self.assertEqual(plan.tower_ids()[0], "Y")
        self.assertEqual(plan.tower_ids()[1], "Z")
        # After Y covers qr, X only adds pq: 10 / 2 = 5.
        self.assertAlmostEqual(plan.steps[2].score, 5.0)
        self.assertEqual(plan.covered, {"pq", "qr", "qs"})

    def test_stops_when_nobody_adds_coverage(self):
        maze = small_maze()
        # F is far from every corridor, so it covers nothing and is not chosen.
        far = Position("F", 100, 100, "candidate", watch_radius=1)
        plan = select_towers([far], maze, {"F": 0.0}, max_towers=3, d0=10)
        self.assertEqual(plan.tower_ids(), [])

    def test_id_breaks_last_tie(self):
        maze = small_maze()
        # A1 and A2 cover the same corridor with the same DT: the smaller id wins.
        a = Position("A2", 15, 1, "candidate", watch_radius=2)
        b = Position("A1", 15, -1, "candidate", watch_radius=2)
        plan = select_towers([a, b], maze, {"A1": 0.0, "A2": 0.0}, max_towers=1, d0=10)
        self.assertEqual(plan.tower_ids(), ["A1"])


class DangerTest(unittest.TestCase):
    def test_damage_rate_and_weight(self):
        maze = small_maze()
        corridor = maze.edge("pq")                  # (0,0) -> (10,0), t = 10
        sniper = Defender(0, 0, 6, 25)              # reaches start and middle only
        artillery = Defender(10, 0, 1, 20)          # reaches the end only, counted once
        # At (0,0) only the sniper is in range.
        self.assertEqual(damage_rate_at(0, 0, [sniper, artillery]), 25)
        # P(e) = average damage at start, middle and end, times the corridor time.
        danger = corridor_danger(maze, corridor, [sniper, artillery])
        self.assertAlmostEqual(danger, (25 + 25 + 20) / 3 * 10)
        # w(e) = t(e) + alpha * P(e)
        weight = corridor_weight(maze, corridor, [sniper, artillery], alpha=0.1)
        self.assertAlmostEqual(weight, 10 + 0.1 * danger)

    def test_alpha_zero_means_only_time(self):
        maze = small_maze()
        # With alpha = 0 danger is ignored: weight is just the corridor time.
        self.assertEqual(corridor_weight(maze, maze.edge("qr"), [Defender(15, 0, 50, 99)], 0), 5)


if __name__ == "__main__":
    unittest.main()
