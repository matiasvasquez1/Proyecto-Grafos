"""Breadth-first search: connected components and reachability."""

from src.structures.fifo_queue import FifoQueue


def bfs_component(graph, start, edge_filter=None):
    """Return the set of vertex ids reachable from ``start``.

    edge_filter(edge) -> bool, edges returning False are not crossed
    (for example, only foot roads or bridges that are not destroyed).

    Cost: O(V + E), each vertex enters the queue at most once.
    """
    # Mark a vertex as visited when it is added to the queue, not when it
    # leaves it, so the same vertex is never queued twice.
    visited = {start}
    queue = FifoQueue()
    queue.enqueue(start)
    while not queue.is_empty():
        # FIFO order: vertices are explored level by level, closest first.
        current = queue.dequeue()
        for neighbor, _edge in graph.neighbors(current, edge_filter):
            if neighbor not in visited:
                visited.add(neighbor)
                queue.enqueue(neighbor)
    return visited


def has_path(graph, source, target, edge_filter=None):
    """True if target can be reached from source using only allowed edges."""
    # Simple but complete: it explores the whole component of source.
    return target in bfs_component(graph, source, edge_filter)
