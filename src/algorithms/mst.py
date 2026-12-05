"""Minimum spanning tree (Kruskal) and distances along the tree."""

from src.structures.fifo_queue import FifoQueue
from src.structures.union_find import UnionFind


def kruskal(graph, vertex_ids, weight, edge_filter=None):
    """Minimum spanning tree of the vertices in ``vertex_ids``.

    Only edges whose both ends are in vertex_ids are considered.
    Tie-break: edges with the same weight are taken in ascending edge id
    order, so the chosen tree is always the same for the same input.

    Returns (tree_edges, total_weight). Cost: O(E log E) for sorting.
    """
    vertex_ids = set(vertex_ids)
    # Keep only allowed edges that stay inside the chosen vertex set.
    candidates = []
    for edge in graph.edges.values():
        if edge.u in vertex_ids and edge.v in vertex_ids:
            if edge_filter is None or edge_filter(edge):
                candidates.append(edge)
    # Cheapest edges first; the edge id breaks ties.
    candidates.sort(key=lambda e: (weight(e), e.id))

    sets = UnionFind(vertex_ids)
    tree = []
    total = 0.0
    for edge in candidates:
        # union() returns False when both ends are already connected,
        # meaning the edge would close a cycle, so it is skipped.
        if sets.union(edge.u, edge.v):
            tree.append(edge)
            total += weight(edge)
            # A spanning tree of n vertices has n - 1 edges: nothing left to add.
            if len(tree) == len(vertex_ids) - 1:
                break
    # If the vertices are not all connected, this is a spanning forest
    # with fewer than n - 1 edges.
    return tree, total


def tree_distances(tree_edges, root, weight):
    """Sum of weights from ``root`` to every vertex, walking only tree edges.

    A tree has exactly one path between two vertices, so a BFS is enough.
    Returns (distance, parent) dictionaries. Cost: O(V).
    """
    # Build a small adjacency list that contains only the tree edges.
    adjacency = {root: []}
    for edge in tree_edges:
        adjacency.setdefault(edge.u, []).append(edge)
        adjacency.setdefault(edge.v, []).append(edge)

    distance = {root: 0.0}
    parent = {root: None}
    queue = FifoQueue()
    queue.enqueue(root)
    while not queue.is_empty():
        current = queue.dequeue()
        for edge in adjacency.get(current, []):
            other = edge.v if edge.u == current else edge.u
            # Being in ``distance`` also marks a vertex as visited.
            if other not in distance:
                distance[other] = distance[current] + weight(edge)
                parent[other] = current
                queue.enqueue(other)
    # Vertices not connected to root through the tree do not appear in the result.
    return distance, parent
