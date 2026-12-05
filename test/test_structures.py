"""Unit tests for the data structures in src/structures.

Run from the project root so that ``src`` can be imported, e.g.:
    PYTHONPATH=. python test/test_structures.py
"""

import unittest

from src.models.positions import Position
from src.models.connections import Road
from src.structures.fifo_queue import FifoQueue
from src.structures.graph import Graph
from src.structures.min_heap import MinHeap
from src.structures.union_find import UnionFind


class MinHeapTest(unittest.TestCase):
    def test_pops_in_ascending_order(self):
        # Push values in random order; pop must return them smallest first.
        heap = MinHeap()
        for value in [5, 3, 8, 1, 9, 2, 7]:
            heap.push(value, f"v{value}")
        self.assertEqual([heap.pop()[0] for _ in range(7)], [1, 2, 3, 5, 7, 8, 9])
        self.assertTrue(heap.is_empty())

    def test_tuple_priorities_break_ties(self):
        # Same distance (1.0): the second tuple element decides, so "A" wins over "B"
        # even though "B" was pushed first.
        heap = MinHeap()
        heap.push((1.0, "B"), "B")
        heap.push((1.0, "A"), "A")
        self.assertEqual(heap.pop()[1], "A")

    def test_pop_empty_raises(self):
        with self.assertRaises(IndexError):
            MinHeap().pop()


class UnionFindTest(unittest.TestCase):
    def test_union_and_find(self):
        sets = UnionFind(["a", "b", "c", "d"])
        # Joining different sets returns True.
        self.assertTrue(sets.union("a", "b"))
        self.assertTrue(sets.union("c", "d"))
        # a and b are already together: this would close a cycle, so False.
        self.assertFalse(sets.union("b", "a"))
        # {a, b} and {c, d} are still separate sets.
        self.assertNotEqual(sets.find("a"), sets.find("c"))
        # Linking b with d merges both sets, so a and c now share a root.
        sets.union("b", "d")
        self.assertEqual(sets.find("a"), sets.find("c"))


class FifoQueueTest(unittest.TestCase):
    def test_first_in_first_out(self):
        queue = FifoQueue()
        for value in (1, 2, 3):
            queue.enqueue(value)
        self.assertEqual(queue.to_list(), [1, 2, 3])
        # The first value added is the first one out.
        self.assertEqual(queue.dequeue(), 1)
        # peek shows the new front without removing it.
        self.assertEqual(queue.peek(), 2)
        self.assertEqual(len(queue), 2)


class GraphTest(unittest.TestCase):
    def setUp(self):
        # Small path graph A - B - C:
        #   r1 (A-B) can only be walked on foot,
        #   r2 (B-C) can only be used by motorcycle.
        self.graph = Graph("GE")
        for vid in ("A", "B", "C"):
            self.graph.add_vertex(Position(vid, 1, 1, "transit"))
        self.graph.add_edge(Road("r1", "A", "B", foot_time=2))
        self.graph.add_edge(Road("r2", "B", "C", moto_time=1))

    def test_adjacency_is_undirected(self):
        # Each edge is seen from both ends: B reaches A and C, A reaches B.
        self.assertEqual([n for n, _ in self.graph.neighbors("B")], ["A", "C"])
        self.assertEqual([n for n, _ in self.graph.neighbors("A")], ["B"])

    def test_filter_hides_edges(self):
        # Keeping only foot edges hides r2, so from B only A is reachable.
        only_foot = lambda e: e.allows("foot")
        self.assertEqual([n for n, _ in self.graph.neighbors("B", only_foot)], ["A"])

    def test_rejects_bad_edges(self):
        with self.assertRaises(ValueError):
            self.graph.add_edge(Road("r1", "A", "C", foot_time=1))   # repeated id
        with self.assertRaises(ValueError):
            self.graph.add_edge(Road("r9", "A", "Z", foot_time=1))   # missing vertex
        with self.assertRaises(ValueError):
            self.graph.add_edge(Road("r8", "A", "A", foot_time=1))   # loop

    def test_destroyed_bridge_keeps_identity(self):
        # A destroyed bridge stays in the graph as the same object (so it can be
        # rebuilt later), but nobody can cross it while it is destroyed.
        bridge = Road("p", "A", "C", foot_time=3, moto_time=1,
                      bridge={"max_resistance": 1, "rebuild_time": 5, "crew": 1})
        self.graph.add_edge(bridge)
        bridge.destroyed = True
        self.assertIs(self.graph.edge("p"), bridge)
        self.assertFalse(bridge.usable_by("foot"))


if __name__ == "__main__":
    unittest.main()
