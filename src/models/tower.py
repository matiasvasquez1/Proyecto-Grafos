"""Towers (defensive positions) and helicopters (air transport)."""

# Max soldiers per tower, of any type: occupants + reservations.
TOWER_CAPACITY = 3


class Tower:
    """A selected candidate position. Holds at most three soldiers.

    Capacity counts soldiers already inside plus confirmed reservations
    (soldiers travelling towards the tower). Counting reservations prevents
    two simultaneous trips from overfilling the same tower.
    Towers are fixed: they are never moved once the battle starts.
    """

    def __init__(self, position):
        # Copy the data of the chosen candidate Position.
        self.id = position.id          # Same id as its Position in GE.
        self.x = position.x            # X coordinate on the plane.
        self.y = position.y            # Y coordinate on the plane.
        self.height = position.height  # z: increases the soldiers' range.
        self.occupants = []     # Soldier ids inside the tower (they can attack).
        self.reserved = []      # Soldier ids travelling to the tower (slot kept).

    def used_slots(self):
        """Slots taken: soldiers inside plus soldiers on their way."""
        return len(self.occupants) + len(self.reserved)

    def free_slots(self):
        """Slots still available for new reservations or entries."""
        return TOWER_CAPACITY - self.used_slots()

    def reserve(self, soldier_id):
        """Keep a slot for a soldier that starts travelling to this tower."""
        if self.free_slots() <= 0:
            raise ValueError(f"La torre {self.id} no tiene cupo")
        self.reserved.append(soldier_id)

    def cancel_reservation(self, soldier_id):
        """Free the slot of a soldier that will no longer arrive."""
        if soldier_id in self.reserved:
            self.reserved.remove(soldier_id)

    def enter(self, soldier_id):
        """Turn a reservation into an occupant (or enter directly if there is room)."""
        if soldier_id in self.reserved:
            self.reserved.remove(soldier_id)   # Its slot was already counted.
        elif self.free_slots() <= 0:
            raise ValueError(f"La torre {self.id} está llena")
        self.occupants.append(soldier_id)

    def leave(self, soldier_id):
        """Remove a soldier that leaves the tower (e.g. for a new transport)."""
        if soldier_id in self.occupants:
            self.occupants.remove(soldier_id)

    def __repr__(self):
        # Short debug representation, e.g. "Tower(5, 2+1r)" = 2 inside, 1 reserved.
        return f"Tower({self.id}, {len(self.occupants)}+{len(self.reserved)}r)"


class Helicopter:
    """Air transport: up to four soldiers, fixed cost and limited uses.

    Flight time = euclidean distance / speed. One operation (including
    dropping surplus soldiers at other towers and returning) counts as one use.
    """

    CAPACITY = 4  # Max soldiers per flight.

    def __init__(self, heli_id, speed, cost, max_uses, home):
        self.id = heli_id          # Unique helicopter identifier.
        self.speed = speed         # Constant speed (distance units per second).
        self.cost = cost           # Fixed price charged per operation.
        self.max_uses = max_uses   # Max number of operations allowed.
        self.uses = 0              # Operations already authorized.
        self.location = home       # Vertex id where it is parked.
        self.busy = False          # True while an operation is in progress.
        self.x = None              # Drawing position while flying (None when parked).
        self.y = None

    def uses_left(self):
        """Operations that can still be authorized."""
        return self.max_uses - self.uses

    def is_available(self):
        """True if it is parked and still has uses left."""
        return not self.busy and self.uses < self.max_uses

    def __repr__(self):
        # Short debug representation, e.g. "Helicopter(1, uses 2/3)".
        return f"Helicopter({self.id}, uses {self.uses}/{self.max_uses})"
