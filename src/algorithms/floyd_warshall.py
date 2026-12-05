"""Floyd-Warshall: shortest times between every pair of vertices.

Used as an extra query (for example, walking times between all towers).
Cost: O(V^3) time and O(V^2) memory.
"""

import math


def floyd_warshall(graph, weight, edge_filter=None):
    """Return dist[a][b]: the cheapest cost from a to b (math.inf if unreachable)."""
    # Sorted ids so the loops always run in the same order.
    ids = sorted(graph.vertices)
    # Start: 0 from a vertex to itself, infinity everywhere else.
    dist = {a: {b: (0.0 if a == b else math.inf) for b in ids} for a in ids}
    # Direct edges. With parallel edges, keep the cheapest one.
    for edge in graph.edges.values():
        if edge_filter is not None and not edge_filter(edge):
            continue
        w = weight(edge)
        if w < dist[edge.u][edge.v]:
            # Undirected graph: the matrix is symmetric.
            dist[edge.u][edge.v] = w
            dist[edge.v][edge.u] = w
    # After step k, dist[i][j] is the best path that may pass through
    # any of the vertices processed so far as intermediate stops.
    for k in ids:
        for i in ids:
            # If i cannot reach k, no path from i goes through k: skip the row.
            if dist[i][k] == math.inf:
                continue
            for j in ids:
                through_k = dist[i][k] + dist[k][j]
                if through_k < dist[i][j]:
                    dist[i][j] = through_k
    return dist
