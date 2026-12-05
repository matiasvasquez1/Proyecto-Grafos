"""Small geometry helpers shared by several algorithms.

Points are passed as separate x and y numbers; results are (x, y) tuples.
"""

import math


def distance(ax, ay, bx, by):
    """Euclidean (horizontal) distance between two points."""
    # hypot computes sqrt(dx**2 + dy**2) without overflow problems.
    return math.hypot(ax - bx, ay - by)


def midpoint(ax, ay, bx, by):
    """Point halfway between a and b."""
    return (ax + bx) / 2.0, (ay + by) / 2.0


def lerp(ax, ay, bx, by, fraction):
    """Point at ``fraction`` (0..1) of the segment from a to b."""
    # Linear interpolation: fraction 0 gives a, 1 gives b, 0.5 gives the midpoint.
    return ax + (bx - ax) * fraction, ay + (by - ay) * fraction


def edge_points(graph, edge):
    """Start, middle and end points of an edge, as (x, y) tuples."""
    # The edge only stores vertex ids, so look up the vertices to get coordinates.
    a = graph.vertex(edge.u)
    b = graph.vertex(edge.v)
    return (a.x, a.y), midpoint(a.x, a.y, b.x, b.y), (b.x, b.y)
