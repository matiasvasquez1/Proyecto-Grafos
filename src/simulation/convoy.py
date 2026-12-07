"""Enemy convoy: a compact formation that moves through the maze GM.

All living machines share one position and one route. The convoy only makes
decisions on intersections (vertices) and never turns around in the middle
of a corridor.
"""

from src.algorithms.geometry import lerp
from src.algorithms.shortest_path import dijkstra


class RouteDecision:
    """What the convoy decided at a vertex and why (shown in the UI log)."""

    def __init__(self, path, reason, used_alternative, backtracked):
        self.path = path                          # PathResult to the exit.
        self.reason = reason                      # Explanation in Spanish.
        self.used_alternative = used_alternative  # True if the "no going back" rule changed the route.
        self.backtracked = backtracked            # True if it had to go back (no alternative).


def choose_route(maze, current, previous, exit_id, weights):
    """Reactive navigation with the "no going back" rule.

    1. Best path to the exit with the current weights w(e).
    2. If its first move returns to the previous vertex, look for the best
       path whose first move is different. Use it if it exists.
    3. Otherwise going back is allowed.

    weights: corridor id -> w(e), recomputed before every decision.
    Returns None if the exit cannot be reached.
    """
    weight = lambda corridor: weights[corridor.id]
    best = dijkstra(maze, current, exit_id, weight)
    if best is None:
        return None
    # At the entrance (no previous vertex) or not going back: use the best path.
    if previous is None or best.next_vertex() != previous:
        return RouteDecision(best, "ruta de menor costo", False, False)

    # The best path goes back: search again forbidding that first move.
    alternative = dijkstra(maze, current, exit_id, weight, banned_first_vertex=previous)
    if alternative is not None:
        reason = (f"la mejor ruta volvía a {previous}; se usa la alternativa de menor costo "
                  f"({alternative.cost:.1f} contra {best.cost:.1f})")
        return RouteDecision(alternative, reason, True, False)
    # No other way out (e.g. a dead end): going back is allowed.
    return RouteDecision(best, f"no hay alternativa: se permite regresar a {previous}", False, True)


class Convoy:
    """The enemy formation: its machines and where it is in GM."""

    def __init__(self, units, entrance):
        self.units = units                 # EnemyUnit list, sorted by id.
        self.vertex = entrance             # Current vertex (or start of current corridor).
        self.previous = None               # Vertex visited just before (for "no going back").
        self.corridor = None               # Corridor being crossed, or None if on a vertex.
        self.target = None                 # End vertex of the current corridor.
        self.elapsed = 0.0                 # Seconds already spent in the corridor.
        self.duration = 0.0                # t(e) of the current corridor.
        self.planned_path = None           # Last PathResult chosen (for the UI).
        self.arrived = False               # True once it reaches the exit.
        self.visited = [entrance]          # Vertices visited, in order (for the UI).

    def alive_units(self):
        """Machines still alive (the only ones that can be attacked)."""
        return [u for u in self.units if u.alive]

    def all_destroyed(self):
        """True if every machine is dead (victory by elimination)."""
        return not any(u.alive for u in self.units)

    def position(self, maze):
        """(x, y) of the formation: on its vertex, or part way along the corridor."""
        start = maze.vertex(self.vertex)
        if self.corridor is None:
            return start.x, start.y
        end = maze.vertex(self.target)
        # Fraction of the corridor already crossed: 0.0 = start, 1.0 = end.
        return lerp(start.x, start.y, end.x, end.y, self.elapsed / self.duration)

    def start_corridor(self, corridor, target):
        """Enter a corridor; the convoy cannot change direction until it ends."""
        self.corridor = corridor
        self.target = target
        self.elapsed = 0.0
        self.duration = corridor.travel_time()   # t(e) = l(e) / v(e)

    def advance(self, seconds):
        """Move along the current corridor. Return the leftover time if it ends.

        Returns None while still inside the corridor. When it reaches the end,
        it moves to the target vertex and returns the unused seconds, so the
        game can make the next decision in the same step.
        """
        remaining = self.duration - self.elapsed
        if seconds < remaining - 1e-9:
            self.elapsed += seconds   # Still inside the corridor.
            return None
        # Reached the end: the target becomes the current vertex.
        self.previous = self.vertex
        self.vertex = self.target
        self.corridor = None
        self.target = None
        self.elapsed = 0.0
        self.visited.append(self.vertex)
        return seconds - remaining
