"""Danger estimate used by the convoy to choose routes.

D(q)  = sum of d_s * f_s for every soldier s whose effective range reaches q
P(e)  = average of D at start, middle and end of e, multiplied by t(e)
w(e)  = t(e) + alpha * P(e)

An artillery soldier counts once here, even though in real combat it hits
every machine in range.
Only soldiers inside towers are defenders: soldiers in transit never attack.
"""

from src.algorithms.geometry import distance, edge_points

# Tolerance for comparing floats (a point exactly on the range limit counts).
EPSILON = 1e-9


class Defender:
    """What the danger estimate needs to know about one soldier in a tower."""

    def __init__(self, x, y, effective_range, rate):
        self.x = x                               # X of the tower the soldier is in.
        self.y = y                               # Y of the tower the soldier is in.
        self.effective_range = effective_range   # Ref, already including the height bonus.
        self.rate = rate                         # Damage per second (d_s * f_s).


def effective_range(base_range, beta, height):
    """Ref = Rbase * (1 + beta * z): higher towers reach farther."""
    return base_range * (1.0 + beta * height)


def damage_rate_at(x, y, defenders):
    """D(q) for the point q = (x, y): sum of rates of defenders that reach it."""
    total = 0.0
    for d in defenders:
        if distance(d.x, d.y, x, y) <= d.effective_range + EPSILON:
            total += d.rate
    return total


def corridor_danger(maze, corridor, defenders):
    """P(e): average damage rate on the three sample points times t(e)."""
    points = edge_points(maze, corridor)   # (start, midpoint, end)
    average = sum(damage_rate_at(px, py, defenders) for px, py in points) / 3.0
    # Rate (damage/s) * time (s) = expected damage while crossing e.
    return average * corridor.travel_time()


def corridor_weight(maze, corridor, defenders, alpha):
    """w(e) = t(e) + alpha * P(e); alpha turns damage into extra seconds."""
    return corridor.travel_time() + alpha * corridor_danger(maze, corridor, defenders)


def all_weights(maze, defenders, alpha):
    """Corridor id -> w(e), computed once per convoy decision."""
    return {c.id: corridor_weight(maze, c, defenders, alpha) for c in maze.edges.values()}
