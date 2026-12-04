"""Vertices of both project graphs.

- GE (elevated network): vertices are `Position`.
- GM (maze):             vertices are `MazeVertex`.
"""

# --- Position kinds in GE -------------------------------------------------
# Every Position stores one of these values in its `kind` attribute.
BASE = "base"            # Exactly one per scenario; bought soldiers spawn here.
CANDIDATE = "candidate"  # Can be chosen as a tower (has a watch radius RV).
TRANSIT = "transit"      # Regular position; soldiers only pass through it.
HELIPAD = "helipad"      # Helipad position in GE.

# All valid kinds, handy to validate a position's `kind`.
POSITION_KINDS = (BASE, CANDIDATE, TRANSIT, HELIPAD)

# Spanish display name for each kind (UI / reports).
KIND_NAMES_ES = {
    BASE: "Base",
    CANDIDATE: "Candidato a torre",
    TRANSIT: "Tránsito",
    HELIPAD: "Helipuerto",
}


class Position:
    """Vertex of GE (elevated network): a point on the plane with a kind."""

    def __init__(self, vertex_id, x, y, kind, watch_radius=0.0, height=0.0):
        self.id = vertex_id                # Unique and immutable inside GE.
        self.x = x                         # X coordinate (finite, positive).
        self.y = y                         # Y coordinate (finite, positive; grows downward).
        self.kind = kind                   # One of POSITION_KINDS.
        # RV: a corridor is watched if the horizontal distance from this
        # position to the corridor's midpoint is <= RV. Candidates only.
        self.watch_radius = watch_radius
        # z >= 0: tower height. Effective range = R_base * (1 + beta * z).
        self.height = height

    def is_candidate(self):
        """Return True if this position is a watchtower candidate."""
        return self.kind == CANDIDATE

    def __repr__(self):
        # Short debug representation, e.g. "Position(3, candidate)".
        return f"Position({self.id}, {self.kind})"


class MazeVertex:
    """Vertex of GM (maze), where the enemy convoy moves.

    Shares the coordinate system with GE, but no edge connects GE and GM.
    """

    def __init__(self, vertex_id, x, y):
        self.id = vertex_id  # Unique inside GM.
        self.x = x           # X coordinate (finite).
        self.y = y           # Y coordinate (finite).

    def __repr__(self):
        # Short debug representation, e.g. "MazeVertex(7)".
        return f"MazeVertex({self.id})"
