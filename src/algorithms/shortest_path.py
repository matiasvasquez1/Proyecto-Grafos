"""Dijkstra's shortest path with the project's own MinHeap.

All weights in this project are non-negative (times are positive and the
danger penalty alpha * P(e) is >= 0), so Dijkstra is correct.
"""

import math

from src.structures.min_heap import MinHeap


class PathResult:
    """Result of a shortest-path search."""

    def __init__(self, cost, vertices, edges):
        self.cost = cost
        self.vertices = vertices   # [source, ..., target]
        self.edges = edges         # edge objects, one less than vertices

    def first_edge(self):
        """First edge to take from the source, or None if already at the target."""
        return self.edges[0] if self.edges else None

    def next_vertex(self):
        """Vertex reached after the first move, or None if already at the target."""
        return self.vertices[1] if len(self.vertices) > 1 else None

    def __repr__(self):
        return f"PathResult({self.cost:.2f}, {self.vertices})"


def dijkstra(graph, source, target, weight, edge_filter=None, banned_first_vertex=None):
    """Cheapest path from source to target, or None if there is none.

    weight(edge) -> non-negative number.
    edge_filter(edge) -> bool, edges returning False are ignored.
    banned_first_vertex: if given, the first move may not go to this vertex
    (used by the convoy's "no going back" rule).

    Ties are broken by vertex id because the heap stores (cost, vertex_id).
    Cost: O((V + E) log V).
    """
    # Already there: empty path with zero cost.
    if source == target:
        return PathResult(0.0, [source], [])

    best = {source: 0.0}   # vertex id -> cheapest cost found so far
    previous = {}          # vertex id -> (previous vertex id, edge used)
    done = set()           # vertices whose cost is final
    heap = MinHeap()
    heap.push((0.0, source), source)

    while not heap.is_empty():
        (cost, _), current = heap.pop()
        # Old heap entries are not removed when a cheaper cost is found
        # (lazy deletion), so skip vertices that were already finalized.
        if current in done:
            continue
        done.add(current)
        # The first time the target is popped its cost is final: stop early.
        if current == target:
            break
        for neighbor, edge in graph.neighbors(current, edge_filter):
            if current == source and neighbor == banned_first_vertex:
                continue
            new_cost = cost + weight(edge)
            # Relax the edge. The small epsilon avoids replacing a path with
            # one that is only "cheaper" because of floating point noise.
            if new_cost < best.get(neighbor, math.inf) - 1e-12:
                best[neighbor] = new_cost
                previous[neighbor] = (current, edge)
                heap.push((new_cost, neighbor), neighbor)

    # The target was never finalized, so it is unreachable.
    if target not in done:
        return None
    return _rebuild(source, target, best[target], previous)


def _rebuild(source, target, cost, previous):
    """Follow the ``previous`` links back from target to source to build the path."""
    vertices = [target]
    edges = []
    current = target
    while current != source:
        parent, edge = previous[current]
        edges.append(edge)
        vertices.append(parent)
        current = parent
    # The walk went target -> source; flip it to source -> target.
    vertices.reverse()
    edges.reverse()
    return PathResult(cost, vertices, edges)
