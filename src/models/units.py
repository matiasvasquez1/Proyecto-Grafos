"""Soldiers (defenders) and enemy machines (convoy units)."""

# --- Soldier catalog (values from the assignment) --------------------------
# cost: price paid from the budget when buying the soldier.
# damage: d_s, damage per attack.
# range: R_base, base attack range (the tower height increases it).
# frequency: f_s, attacks per second.
SOLDIER_TYPES = {
    "infantry": {"name": "Infantería", "cost": 100, "damage": 10, "range": 5, "frequency": 1.0},
    "sniper": {"name": "Francotirador", "cost": 300, "damage": 50, "range": 20, "frequency": 0.5},
    "artillery": {"name": "Artillero", "cost": 500, "damage": 100, "range": 15, "frequency": 0.2},
}

# --- Enemy catalog (values from the assignment) ----------------------------
# hp: maximum resistance. reward: money earned once when the unit is destroyed.
ENEMY_TYPES = {
    "tank": {"name": "Tanque", "hp": 200, "reward": 150},
    "truck": {"name": "Camión", "hp": 100, "reward": 100},
    "robot": {"name": "Soldado robot", "hp": 50, "reward": 50},
}

# --- Soldier states ---------------------------------------------------------
# Only IN_TOWER soldiers attack; soldiers in transit never attack.
IDLE = "idle"            # Standing on a vertex, not inside a tower.
IN_TOWER = "in_tower"    # Inside a tower; can attack.
MOVING = "moving"        # Travelling on foot or by motorcycle.
FLYING = "flying"        # Inside a helicopter.
STOPPED = "stopped"      # Waiting on a vertex because there is no route.

# Spanish display name for each state (UI / reports).
STATE_NAMES_ES = {
    IDLE: "En posición",
    IN_TOWER: "En torre",
    MOVING: "En tránsito",
    FLYING: "En helicóptero",
    STOPPED: "Detenido (sin ruta)",
}


class Soldier:
    """A defender bought by the player. It spawns at the base."""

    def __init__(self, soldier_id, kind, location):
        info = SOLDIER_TYPES[kind]       # Fails fast if `kind` is unknown.
        self.id = soldier_id             # Unique soldier identifier.
        self.kind = kind                 # Key of SOLDIER_TYPES.
        self.damage = info["damage"]     # d_s: damage per attack.
        self.base_range = info["range"]  # R_base: range before the height bonus.
        self.frequency = info["frequency"]  # f_s: attacks per second.
        self.state = IDLE                # One of the soldier states above.
        self.location = location         # Vertex id while not moving.
        self.tower_id = None             # Tower id while inside a tower.
        self.ready_at = None             # First clock time when it may attack.
        self.next_attack_at = None       # Next clock time when it may attack again.

    def damage_rate(self):
        """Damage per second d_s * f_s, used by the danger estimate D(q)."""
        return self.damage * self.frequency

    def is_available(self):
        """True if the soldier can receive a new transport order."""
        return self.state in (IDLE, IN_TOWER)

    def name(self):
        """Spanish name of the soldier type, for the UI."""
        return SOLDIER_TYPES[self.kind]["name"]

    def __repr__(self):
        # Short debug representation, e.g. "Soldier(1, sniper, idle)".
        return f"Soldier({self.id}, {self.kind}, {self.state})"


class EnemyUnit:
    """A machine of the convoy, with its own identity and resistance (HP)."""

    def __init__(self, unit_id, kind):
        info = ENEMY_TYPES[kind]       # Fails fast if `kind` is unknown.
        self.id = unit_id              # Unique unit identifier.
        self.kind = kind               # Key of ENEMY_TYPES.
        self.max_hp = info["hp"]       # Maximum resistance.
        self.hp = info["hp"]           # Current resistance; starts full.
        self.reward = info["reward"]   # Money earned when destroyed.
        self.alive = True              # False once hp reaches 0.
        self.reward_paid = False       # Guarantees the reward is paid only once.

    def receive_damage(self, amount):
        """Apply damage. Return True only the moment the unit dies."""
        if not self.alive:
            return False                     # Dead units take no more attacks.
        self.hp = max(0, self.hp - amount)   # HP never goes below 0.
        if self.hp == 0:
            self.alive = False
            return True                      # Caller pays the reward once.
        return False

    def name(self):
        """Spanish name of the enemy type, for the UI."""
        return ENEMY_TYPES[self.kind]["name"]

    def __repr__(self):
        # Short debug representation, e.g. "EnemyUnit(3, 50/200)".
        return f"EnemyUnit({self.id}, {self.hp}/{self.max_hp})"
