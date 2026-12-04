"""Edges of both project graphs.

- GE (elevated network): edges are `Road` (paths or bridges).
- GM (maze):             edges are `Corridor`.

Edges keep their identity for the whole simulation. A destroyed bridge is
never removed from the graph: it is only marked as unavailable.
"""

# --- Travel mediums on GE -------------------------------------------------
FOOT = "foot"  # One soldier per trip; never wears down bridges.
MOTO = "moto"  # One or two soldiers per trip; each crossing wears a bridge by 1.

# Spanish display name for each medium (UI / reports).
MEDIUM_NAMES_ES = {FOOT: "a pie", MOTO: "en moto"}


class Road:
    """Undirected edge of GE: a path or a bridge between two positions."""

    def __init__(self, edge_id, u, v, foot_time=None, moto_time=None, bridge=None):
        self.id = edge_id             # Unique edge identifier; never changes.
        self.u = u                    # Id of one endpoint (a Position).
        self.v = v                    # Id of the other endpoint (a Position).
        self.foot_time = foot_time    # Seconds on foot; None = walking not allowed.
        self.moto_time = moto_time    # Seconds by moto; None = motorcycles not allowed.

        # `bridge` is a dict from the JSON, or None for a plain path.
        self.is_bridge = bridge is not None
        if self.is_bridge:
            self.max_resistance = bridge["max_resistance"]  # Resistance when new/rebuilt.
            self.resistance = bridge["max_resistance"]      # Current resistance; starts full.
            self.rebuild_time = bridge["rebuild_time"]      # Seconds needed to rebuild it.
            self.crew = bridge["crew"]                      # N people needed to rebuild it.
        else:
            # Plain paths have no resistance and are never destroyed.
            self.max_resistance = None
            self.resistance = None
            self.rebuild_time = None
            self.crew = 0

        self.destroyed = False        # True while the bridge is broken.
        self.rebuild_ends_at = None   # Clock time when the rebuild finishes.

    def is_enabled(self):
        """True if the edge is not destroyed (can take part in searches)."""
        return not self.destroyed

    def allows(self, medium):
        """True if the given medium (FOOT or MOTO) may use this edge at all."""
        if medium == FOOT:
            return self.foot_time is not None
        if medium == MOTO:
            return self.moto_time is not None
        return False  # Unknown medium.

    def time_for(self, medium):
        """Travel time in seconds with the given medium (None if not allowed)."""
        return self.foot_time if medium == FOOT else self.moto_time

    def usable_by(self, medium):
        """True if a new crossing with this medium can start now."""
        return self.is_enabled() and self.allows(medium)

    def __repr__(self):
        # Short debug representation, e.g. "Road(4, 1-2)".
        return f"Road({self.id}, {self.u}-{self.v})"


class Corridor:
    """Undirected edge of GM where the convoy moves. Never destroyed."""

    def __init__(self, edge_id, u, v, length, speed):
        self.id = edge_id    # Unique edge identifier.
        self.u = u           # Id of one endpoint (a MazeVertex).
        self.v = v           # Id of the other endpoint (a MazeVertex).
        self.length = length # l(e): corridor length (positive).
        self.speed = speed   # v(e): allowed speed (positive).

    def travel_time(self):
        """Travel time t(e) = l(e) / v(e), in seconds."""
        return self.length / self.speed

    def __repr__(self):
        # Short debug representation, e.g. "Corridor(2, 0-3)".
        return f"Corridor({self.id}, {self.u}-{self.v})"
