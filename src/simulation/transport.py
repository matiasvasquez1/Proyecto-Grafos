"""Data kept for soldiers that are travelling.

The movement rules live in ``Game``; these classes only remember where each
trip is, so the interface can draw it and the game can resume it.
Soldiers in a trip are in transit: they never attack.
"""

from src.algorithms.geometry import lerp


class GroundTrip:
    """One transport order on foot (1 soldier) or by motorcycle (1 or 2)."""

    def __init__(self, trip_id, soldier_ids, medium, origin, destination, path):
        self.id = trip_id                # Unique trip identifier.
        self.soldier_ids = soldier_ids   # Soldiers travelling together.
        self.medium = medium             # FOOT or MOTO (see models.connections).
        self.destination = destination   # Id of the tower they are going to.
        self.vertex = origin             # Last vertex reached.
        self.path = path                 # PathResult from ``vertex`` to the destination.
        self.step = 0                    # Index of the next edge in path.edges.
        self.edge = None                 # Road being crossed now, or None if on a vertex.
        self.target = None               # Vertex at the other end of ``edge``.
        self.elapsed = 0.0               # Seconds spent on the current edge.
        self.duration = 0.0              # Seconds needed to cross the current edge.
        self.stopped = False             # True if there is no route (waits for a rebuild).

    def remaining_edges(self):
        """Edges still to cross, from the next one to the destination."""
        return self.path.edges[self.step:] if self.path else []

    def replace_path(self, path):
        """Use a new route (e.g. after a bridge was destroyed or rebuilt)."""
        self.path = path
        self.step = 0   # The new path starts at the current vertex.

    def position(self, graph):
        """(x, y) to draw the trip: on its vertex, or part way along the edge."""
        start = graph.vertex(self.vertex)
        if self.edge is None:
            return start.x, start.y
        end = graph.vertex(self.target)
        # Fraction of the edge already crossed: 0.0 = start, 1.0 = end.
        return lerp(start.x, start.y, end.x, end.y, self.elapsed / self.duration)


class Flight:
    """One helicopter operation: pickup, destination, extra towers and return.

    All its legs belong to the same operation and use only one helicopter use.
    """

    def __init__(self, flight_id, helicopter, soldier_ids, pickup, destination, cost):
        self.id = flight_id                # Unique flight identifier.
        self.helicopter = helicopter       # Helicopter object doing the operation.
        self.waiting = list(soldier_ids)   # Soldiers waiting at the pickup point.
        self.aboard = []                   # Soldiers inside the helicopter.
        self.pickup = pickup               # Vertex id where soldiers get on.
        self.destination = destination     # Tower id where they should get off.
        self.cost = cost                   # Money reserved for this operation.
        self.phase = "to_pickup"           # to_pickup, to_destination, distributing, returning.
        self.from_xy = None                # (x, y) where the current leg starts.
        self.to_xy = None                  # (x, y) where the current leg ends.
        self.to_vertex = None              # Vertex id where the current leg ends.
        self.reservations = {}             # Tower id -> soldier ids reserved there.
        self.elapsed = 0.0                 # Seconds flown on the current leg.
        self.duration = 0.0                # Seconds the current leg takes (distance / speed).
        self.visited_towers = []           # Towers already tried, so none is visited twice.

    def all_soldiers(self):
        """Every soldier of this operation, waiting or aboard."""
        return self.waiting + self.aboard

    def position(self):
        """(x, y) to draw the helicopter."""
        if self.to_xy is None or self.duration == 0:
            return self.from_xy   # Not flying a leg: stay at the start point.
        return self._lerp()

    def _lerp(self):
        """Point along the current leg; min(1.0, ...) never goes past the end."""
        (ax, ay), (bx, by) = self.from_xy, self.to_xy
        return lerp(ax, ay, bx, by, min(1.0, self.elapsed / self.duration))
