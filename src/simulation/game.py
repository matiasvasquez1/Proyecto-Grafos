"""Game facade: the only object the interface talks to.

Every public action validates first and changes the state only if every
check passes. Invalid actions return ActionResult(ok=False) and leave the
state exactly as it was.

The interface calls ``step()`` to advance the logical clock by one ``dt``.
Order inside a step:
  1. timed events (bridge rebuilds)
  2. movements (convoy, ground trips, helicopters)
  3. attacks
  4. end conditions: all destroyed -> machine at the exit -> time limit
"""

from src.algorithms.danger import Defender, all_weights, effective_range
from src.algorithms.floyd_warshall import floyd_warshall
from src.algorithms.geometry import distance
from src.algorithms.mst import kruskal, tree_distances
from src.algorithms.shortest_path import dijkstra
from src.algorithms.tower_selection import select_towers
from src.algorithms.traversal import bfs_component
from src.models.connections import FOOT, MOTO, MEDIUM_NAMES_ES
from src.models.tower import Helicopter, Tower
from src.models.units import (FLYING, IDLE, IN_TOWER, MOVING, SOLDIER_TYPES,
                              STOPPED, EnemyUnit, Soldier)
from src.simulation.budget import Budget
from src.simulation.clock import Clock, EventQueue
from src.simulation.convoy import Convoy, choose_route
from src.simulation.transport import Flight, GroundTrip
from src.structures.fifo_queue import FifoQueue

MAX_LOG = 400   # Max entries kept in the "Qué pasó" log; the oldest are dropped.

# Possible results of the simulation (shown in the UI).
VICTORY_ELIMINATION = "Victoria por eliminación"
VICTORY_RESISTANCE = "Victoria por resistencia"
DEFEAT = "Derrota"


class ActionResult:
    """Answer to every public action: did it work, and a message for the UI."""

    def __init__(self, ok, message, details=None):
        self.ok = ok              # True if the action was applied.
        self.message = message    # Explanation in Spanish.
        self.details = details    # Optional extra data (e.g. the new soldier id).

    def __repr__(self):
        return f"ActionResult({self.ok}, {self.message!r})"


class LogEntry:
    """One line of the log: when, what kind of event, and what happened."""

    def __init__(self, time, category, text):
        self.time = time            # Clock time in seconds.
        self.category = category    # E.g. "Convoy", "Puente", "Vuelo".
        self.text = text            # Message in Spanish.

    def __repr__(self):
        return f"[{self.time:6.1f}s] {self.category}: {self.text}"


def _fail(message):
    """Shortcut for an invalid action: nothing was changed."""
    return ActionResult(False, message)


class Game:
    """Whole simulation state plus the actions the player can do."""

    def __init__(self, scenario):
        self.scenario = scenario
        self.ge = scenario.ge             # Elevated network (soldiers).
        self.gm = scenario.gm             # Maze (convoy).
        self.params = scenario.params     # Numeric parameters from the JSON.
        self.base_id = scenario.base_id

        self.clock = Clock(self.params["dt"])   # Logical clock, advances dt per step.
        self.events = EventQueue()              # Timed events (bridge rebuilds).
        self.budget = Budget(self.params["budget"])
        self.log = []                           # LogEntry list for the UI.

        # Planning (filled by _compute_plan)
        self.base_component = set()      # GE vertices reachable on foot from the base.
        self.tree_edges = []             # MST edges (Kruskal).
        self.tree_weight = 0.0           # Total walking time of the MST.
        self.tree_distance = {}          # Vertex id -> DT(B, p) along the MST.
        self.tree_parent = {}            # Vertex id -> parent in the MST (for drawing).
        self.excluded_candidates = []    # Candidates outside the base component.
        self.plan = None                 # TowerPlan proposed by the greedy selection.
        self.towers = {}                 # Tower id -> Tower (filled on confirm).
        self.towers_locked = False       # True after confirming: towers cannot move.

        # Defenders and transports (counters build ids like S01, V01, H01)
        self.soldiers = {}               # Soldier id -> Soldier.
        self._soldier_counter = 0
        self.trips = {}                  # Trip id -> GroundTrip in progress.
        self._trip_counter = 0
        self.flights = {}                # Flight id -> Flight in progress.
        self._flight_counter = 0
        home = scenario.base_id          # Helicopters start at the base by default.
        self.helicopters = {
            spec["id"]: Helicopter(spec["id"], spec["speed"], spec["cost"], spec["max_uses"],
                                   spec.get("home", home))
            for spec in scenario.helicopter_specs
        }

        # Bridges
        self.engineers_free = self.params["engineers"]   # The "N people" free to rebuild.
        self.waiting_rebuilds = FifoQueue()              # Bridge ids waiting for engineers.

        # Enemy
        self.convoy = Convoy(self._build_enemies(scenario.convoy_counts), scenario.entrance_id)
        self.last_weights = {}           # w(e) used in the last convoy decision (for the UI).

        # Result and indicators
        self.finished = False            # True when an end condition is met.
        self.result = None               # One of the result constants above.
        self.last_shots = []             # (soldier id, tower id) of the last step, for drawing.
        self.stats = {                   # Counters shown in the indicators panel.
            "damage_dealt": 0, "kills": 0, "shots": 0,
            "bridges_destroyed": 0, "bridges_rebuilt": 0,
            "convoy_decisions": 0, "convoy_alternatives": 0, "convoy_backtracks": 0,
            "route_recalculations": 0, "soldiers_stopped": 0,
            "ground_trips": 0, "flights": 0, "soldiers_bought": 0,
        }

        # Before the battle: propose towers and check the maze route.
        self._compute_plan()
        self._check_initial_route()

    # ------------------------------------------------------------------
    # Logging
    # ------------------------------------------------------------------

    def _log(self, category, text):
        """Add a line to the log, dropping the oldest one past MAX_LOG."""
        self.log.append(LogEntry(self.clock.time, category, text))
        if len(self.log) > MAX_LOG:
            del self.log[0]

    # ------------------------------------------------------------------
    # Setup
    # ------------------------------------------------------------------

    @staticmethod
    def _build_enemies(counts):
        """Create one EnemyUnit per machine, with ids like TK01, CM01, RB01."""
        units = []
        prefixes = {"tank": "TK", "truck": "CM", "robot": "RB"}
        for kind in ("tank", "truck", "robot"):
            for i in range(1, counts.get(kind, 0) + 1):
                units.append(EnemyUnit(f"{prefixes[kind]}{i:02d}", kind))
        units.sort(key=lambda u: u.id)   # Sorted ids make attack ties deterministic.
        return units

    def _check_initial_route(self):
        """Cheapest entrance -> exit route using only t(e) (no danger yet)."""
        weights = {c.id: c.travel_time() for c in self.gm.edges.values()}
        path = dijkstra(self.gm, self.scenario.entrance_id, self.scenario.exit_id,
                        lambda c: weights[c.id])
        self.initial_route = path
        self._log("Laberinto", f"Ruta inicial de menor tiempo {self.scenario.entrance_id}→"
                               f"{self.scenario.exit_id}: {' → '.join(path.vertices)} "
                               f"({path.cost:.1f} s)")

    @staticmethod
    def _foot_filter(edge):
        """Only roads that can be walked now (planning uses walking)."""
        return edge.usable_by(FOOT)

    @staticmethod
    def _foot_weight(edge):
        """MST weight: walking time of the road."""
        return edge.foot_time

    def _compute_plan(self):
        """MST over the base component, then greedy tower selection."""
        # 1) BFS: positions reachable on foot from the base.
        # 2) Kruskal: MST of that component. 3) DT(B, p) along the tree.
        self.base_component = bfs_component(self.ge, self.base_id, self._foot_filter)
        self.tree_edges, self.tree_weight = kruskal(self.ge, self.base_component,
                                                    self._foot_weight, self._foot_filter)
        self.tree_distance, self.tree_parent = tree_distances(self.tree_edges, self.base_id,
                                                              self._foot_weight)
        # Only candidates inside the base component can become towers.
        candidates = sorted((p for p in self.ge.vertices.values()
                             if p.is_candidate() and p.id in self.base_component),
                            key=lambda p: p.id)
        self.excluded_candidates = sorted(p.id for p in self.ge.vertices.values()
                                          if p.is_candidate() and p.id not in self.base_component)
        self.plan = select_towers(candidates, self.gm, self.tree_distance,
                                  self.params["max_towers"], self.params["d0"])

        # Explain the plan in the log, round by round.
        self._log("MST", f"Kruskal sobre {len(self.base_component)} posiciones conectadas a la "
                         f"base: {len(self.tree_edges)} aristas, peso total {self.tree_weight:.1f} s")
        if self.excluded_candidates:
            self._log("MST", "Candidatos fuera de la componente de la base (no elegibles): "
                             + ", ".join(self.excluded_candidates))
        for i, step in enumerate(self.plan.steps, start=1):
            self._log("Torres", f"Ronda {i}: {step.position_id} con S={step.score:.2f} "
                                f"(C={step.coverage:.1f}, DT={step.tree_distance:.1f}) "
                                f"cubre {', '.join(step.new_corridors)}")
        self._log("Torres", f"Cobertura total: {self.plan.covered_length:.1f} de "
                            f"{self.plan.total_length:.1f} ({self.plan.coverage_percent():.0f} %)")

    def confirm_towers(self):
        """Build the proposed towers. After this they can never be moved."""
        if self.towers_locked:
            return _fail("Las torres ya están confirmadas y no se pueden reubicar.")
        if not self.plan.steps:
            return _fail("No hay ninguna torre propuesta: ningún candidato aporta cobertura.")
        for tower_id in self.plan.tower_ids():
            self.towers[tower_id] = Tower(self.ge.vertex(tower_id))
        self.towers_locked = True
        self._log("Torres", "Torres confirmadas: " + ", ".join(self.towers)
                  + ". Ya no se pueden construir ni reubicar.")
        return ActionResult(True, f"{len(self.towers)} torres confirmadas.")

    # ------------------------------------------------------------------
    # Purchases
    # ------------------------------------------------------------------

    def buy_soldier(self, kind):
        """Buy a soldier of the given type; it appears at the base."""
        if self.finished:
            return _fail("La simulación terminó.")
        if not self.towers_locked:
            return _fail("Primero confirmen las torres.")
        if kind not in SOLDIER_TYPES:
            return _fail(f"Tipo de soldado desconocido: {kind}")
        cost = SOLDIER_TYPES[kind]["cost"]
        if not self.budget.can_pay(cost):
            return _fail(f"Presupuesto insuficiente: cuesta {cost} y hay {self.budget.available()} "
                         f"disponibles.")
        # Every check passed: now the state changes.
        self.budget.spend(cost)
        self._soldier_counter += 1
        soldier = Soldier(f"S{self._soldier_counter:02d}", kind, self.base_id)
        self.soldiers[soldier.id] = soldier
        self.stats["soldiers_bought"] += 1
        self._log("Compra", f"{soldier.name()} {soldier.id} comprado por {cost}; aparece en la "
                            f"base. Saldo disponible: {self.budget.available()}")
        return ActionResult(True, f"{soldier.name()} {soldier.id} comprado.", soldier.id)

    # ------------------------------------------------------------------
    # Ground transport
    # ------------------------------------------------------------------

    def _medium_filter(self, medium):
        """Edge filter for Dijkstra: roads this medium can use now."""
        return lambda edge: edge.usable_by(medium)

    def _medium_weight(self, medium):
        """Edge weight for Dijkstra: travel time with this medium."""
        return lambda edge: edge.time_for(medium)

    def route_preview(self, origin, destination, medium):
        """Fastest GE route with this medium (Dijkstra), or None if there is none."""
        if not (self.ge.has_vertex(origin) and self.ge.has_vertex(destination)):
            return None
        return dijkstra(self.ge, origin, destination, self._medium_weight(medium),
                        self._medium_filter(medium))

    def _check_group(self, soldier_ids, min_count, max_count, label):
        """Common checks for a group of soldiers. Return (error, origin)."""
        if not (min_count <= len(soldier_ids) <= max_count):
            return f"{label} lleva entre {min_count} y {max_count} soldados.", None
        if len(set(soldier_ids)) != len(soldier_ids):
            return "Hay soldados repetidos en la orden.", None
        for sid in soldier_ids:
            if sid not in self.soldiers:
                return f"El soldado {sid} no existe.", None
            if not self.soldiers[sid].is_available():
                return f"El soldado {sid} no está disponible ({self.soldiers[sid].state}).", None
        # A group travels together, so everyone must start at the same vertex.
        locations = {self.soldiers[sid].location for sid in soldier_ids}
        if len(locations) != 1:
            return "Los soldados deben estar en la misma posición.", None
        return None, locations.pop()

    def move_soldiers(self, soldier_ids, destination, medium):
        """Order a ground trip. Foot: exactly 1 soldier. Motorcycle: 1 or 2."""
        if self.finished:
            return _fail("La simulación terminó.")
        if not self.towers_locked:
            return _fail("Primero confirmen las torres.")
        if medium not in (FOOT, MOTO):
            return _fail("Medio de transporte desconocido.")
        max_count = 1 if medium == FOOT else 2
        error, origin = self._check_group(soldier_ids, 1, max_count,
                                          "A pie" if medium == FOOT else "La moto")
        if error:
            return _fail(error)
        if not self.ge.has_vertex(destination):
            return _fail(f"La posición destino {destination} no existe.")
        if destination == origin:
            return _fail("El origen y el destino son la misma posición.")
        # Capacity counts occupants + reservations. A non-tower destination has no limit.
        tower = self.towers.get(destination)
        if tower is not None and tower.free_slots() < len(soldier_ids):
            return _fail(f"La torre {destination} solo tiene {tower.free_slots()} cupo(s) libre(s) "
                         f"(ocupantes {len(tower.occupants)} + reservas {len(tower.reserved)}).")
        path = self.route_preview(origin, destination, medium)
        if path is None:
            return _fail(f"No hay ruta {MEDIUM_NAMES_ES[medium]} de {origin} a {destination} con "
                         f"los puentes y caminos habilitados.")

        # Every check passed: now the state changes.
        for sid in soldier_ids:
            self._leave_tower(self.soldiers[sid])
            self.soldiers[sid].state = MOVING
            self.soldiers[sid].location = None   # In transit: not on any vertex.
            if tower is not None:
                tower.reserve(sid)   # Keep the slot so no other trip takes it.
        self._trip_counter += 1
        trip = GroundTrip(f"V{self._trip_counter:02d}", list(soldier_ids), medium, origin,
                          destination, path)
        self.trips[trip.id] = trip
        self.stats["ground_trips"] += 1
        self._log("Traslado", f"{', '.join(soldier_ids)} salen {MEDIUM_NAMES_ES[medium]} de {origin} "
                              f"a {destination} por {' → '.join(path.vertices)} "
                              f"({path.cost:.1f} s, Dijkstra)")
        return ActionResult(True, f"Traslado {trip.id} en camino ({path.cost:.1f} s).", trip.id)

    def _leave_tower(self, soldier):
        """Take the soldier out of its tower (if any); it stops attacking."""
        if soldier.tower_id is not None:
            self.towers[soldier.tower_id].leave(soldier.id)
            soldier.tower_id = None
            soldier.ready_at = None
            soldier.next_attack_at = None

    def _place_soldier(self, soldier, vertex_id, now):
        """Soldier reaches a vertex at the end of a trip or flight."""
        tower = self.towers.get(vertex_id)
        if tower is not None and soldier.id in tower.reserved:
            tower.enter(soldier.id)
            soldier.state = IN_TOWER
            soldier.tower_id = vertex_id
            # It may attack from the next combat update, not in this one.
            soldier.ready_at = now + self.clock.dt * 0.5
            soldier.next_attack_at = soldier.ready_at
        else:
            # Not a tower (or no reservation there): just stands on the vertex.
            soldier.state = IDLE
        soldier.location = vertex_id

    def _advance_trip(self, trip, seconds, now):
        """Move a ground trip for `seconds`; it may cross several roads in one step."""
        while seconds > 1e-12 and not trip.stopped:
            if trip.edge is None:
                # On a vertex: arrived, or choose the next road.
                if trip.vertex == trip.destination:
                    self._finish_trip(trip, now)
                    return
                if not self._ensure_trip_route(trip):
                    return   # No route: the trip is now stopped.
                trip.edge = trip.path.edges[trip.step]
                trip.target = trip.path.vertices[trip.step + 1]
                trip.elapsed = 0.0
                trip.duration = trip.edge.time_for(trip.medium)
            remaining = trip.duration - trip.elapsed
            if seconds < remaining - 1e-12:
                trip.elapsed += seconds   # Still on the road.
                return
            # Road finished: keep the leftover seconds for the next road.
            seconds -= remaining
            self._finish_crossing(trip)
        # The time ran out exactly on the destination vertex.
        if trip.edge is None and not trip.stopped and trip.vertex == trip.destination:
            self._finish_trip(trip, now)

    def _ensure_trip_route(self, trip):
        """Before entering a new road, recalculate if the planned path is broken."""
        if all(edge.usable_by(trip.medium) for edge in trip.remaining_edges()):
            return True
        path = self.route_preview(trip.vertex, trip.destination, trip.medium)
        if path is None:
            # Stopped soldiers keep their tower reservation while they wait.
            trip.stopped = True
            for sid in trip.soldier_ids:
                self.soldiers[sid].state = STOPPED
                self.soldiers[sid].location = trip.vertex
            self.stats["soldiers_stopped"] += len(trip.soldier_ids)
            self._log("Traslado", f"{trip.id} ({', '.join(trip.soldier_ids)}) queda detenido en "
                                  f"{trip.vertex}: no hay ruta a {trip.destination}. Reintentará "
                                  f"cuando cambie la conectividad.")
            return False
        trip.replace_path(path)
        self.stats["route_recalculations"] += 1
        self._log("Traslado", f"{trip.id} recalcula desde {trip.vertex} porque su ruta usaba un "
                              f"puente destruido: {' → '.join(path.vertices)}")
        return True

    def _finish_crossing(self, trip):
        """The trip reaches the end of its road; a moto wears the bridge here."""
        edge = trip.edge
        trip.vertex = trip.target
        trip.step += 1
        trip.edge = None
        trip.target = None
        # One wear per moto crossing, no matter how many riders. Walking never wears.
        if trip.medium == MOTO and edge.is_bridge:
            self._wear_bridge(edge, trip.id)

    def _finish_trip(self, trip, now):
        """Place every soldier of the trip at the destination."""
        for sid in trip.soldier_ids:
            self._place_soldier(self.soldiers[sid], trip.destination, now)
        del self.trips[trip.id]
        where = "la torre" if trip.destination in self.towers else "la posición"
        self._log("Traslado", f"{', '.join(trip.soldier_ids)} llegan a {where} {trip.destination}.")

    def _retry_stopped_trips(self):
        """After a bridge is rebuilt, stopped trips look for a route again."""
        for trip in list(self.trips.values()):
            if not trip.stopped:
                continue
            path = self.route_preview(trip.vertex, trip.destination, trip.medium)
            if path is None:
                continue
            trip.stopped = False
            trip.replace_path(path)
            for sid in trip.soldier_ids:
                self.soldiers[sid].state = MOVING
                self.soldiers[sid].location = None
            self._log("Traslado", f"{trip.id} reanuda desde {trip.vertex}: "
                                  f"{' → '.join(path.vertices)}")

    # ------------------------------------------------------------------
    # Bridges
    # ------------------------------------------------------------------

    def _wear_bridge(self, bridge, trip_id):
        """Lower resistance by 1; at 0 the bridge is destroyed and a rebuild starts or waits."""
        if bridge.resistance > 0:
            bridge.resistance -= 1
        self._log("Puente", f"Moto de {trip_id} terminó de cruzar {bridge.id}: resistencia "
                            f"{bridge.resistance}/{bridge.max_resistance}")
        if bridge.resistance == 0 and not bridge.destroyed:
            # The edge stays in the graph; filters ignore it while destroyed.
            bridge.destroyed = True
            self.stats["bridges_destroyed"] += 1
            self._log("Puente", f"¡{bridge.id} ({bridge.u}–{bridge.v}) se destruyó! Ya no se pueden "
                                f"iniciar cruces; las búsquedas lo ignoran.")
            if self.engineers_free >= bridge.crew:
                self._start_rebuild(bridge)
            else:
                # Not enough engineers: wait in line (first destroyed, first rebuilt).
                self.waiting_rebuilds.enqueue(bridge.id)
                self._log("Puente", f"{bridge.id} espera {bridge.crew} ingenieros "
                                    f"(libres: {self.engineers_free}).")

    def _start_rebuild(self, bridge):
        """Assign engineers and schedule the end of the rebuild as a timed event."""
        self.engineers_free -= bridge.crew
        bridge.rebuild_ends_at = self.clock.time + bridge.rebuild_time
        self.events.schedule(bridge.rebuild_ends_at, "rebuild", bridge.id)
        self._log("Puente", f"Reconstrucción de {bridge.id} con {bridge.crew} ingenieros; "
                            f"termina en t={bridge.rebuild_ends_at:.1f} s")

    def _finish_rebuild(self, bridge_id):
        """Bridge back to full resistance; free its engineers for waiting bridges."""
        bridge = self.ge.edge(bridge_id)
        bridge.destroyed = False
        bridge.resistance = bridge.max_resistance
        bridge.rebuild_ends_at = None
        self.engineers_free += bridge.crew
        self.stats["bridges_rebuilt"] += 1
        self._log("Puente", f"{bridge.id} reconstruido: resistencia {bridge.resistance} y "
                            f"habilitado otra vez.")
        # Start waiting rebuilds in FIFO order while there are enough engineers.
        while (not self.waiting_rebuilds.is_empty()
               and self.ge.edge(self.waiting_rebuilds.peek()).crew <= self.engineers_free):
            self._start_rebuild(self.ge.edge(self.waiting_rebuilds.dequeue()))
        # Connectivity changed: stopped soldiers must retry.
        self._retry_stopped_trips()

    # ------------------------------------------------------------------
    # Helicopters
    # ------------------------------------------------------------------

    def order_flight(self, heli_id, soldier_ids, destination):
        """Fly 1..4 soldiers that stand on the same position to ``destination``."""
        if self.finished:
            return _fail("La simulación terminó.")
        if not self.towers_locked:
            return _fail("Primero confirmen las torres.")
        heli = self.helicopters.get(heli_id)
        if heli is None:
            return _fail(f"El helicóptero {heli_id} no existe.")
        if heli.busy:
            return _fail(f"El helicóptero {heli_id} está en otra operación.")
        if heli.uses >= heli.max_uses:
            return _fail(f"El helicóptero {heli_id} ya usó sus {heli.max_uses} vuelos.")
        error, pickup = self._check_group(soldier_ids, 1, Helicopter.CAPACITY, "El helicóptero")
        if error:
            return _fail(error)
        if not self.ge.has_vertex(destination):
            return _fail(f"La posición destino {destination} no existe.")
        if destination == pickup:
            return _fail("La recogida y el destino son la misma posición.")
        if not self.budget.can_pay(heli.cost):
            return _fail(f"Presupuesto insuficiente para el vuelo: cuesta {heli.cost} y hay "
                         f"{self.budget.available()} disponibles.")

        # Every check passed: now the state changes.
        self.budget.reserve(heli.cost)   # Charged later, when the operation ends.
        heli.uses += 1                   # One use per operation, counted on authorizing.
        heli.busy = True
        self._flight_counter += 1
        flight = Flight(f"H{self._flight_counter:02d}", heli, list(soldier_ids), pickup,
                        destination, heli.cost)
        for sid in soldier_ids:
            self._leave_tower(self.soldiers[sid])
            self.soldiers[sid].state = FLYING
        # Reserve as many slots as the destination tower has; the rest are surplus.
        tower = self.towers.get(destination)
        if tower is not None:
            self._reserve_in_tower(flight, tower, list(soldier_ids))
        start = self.ge.vertex(heli.location)
        flight.from_xy = (start.x, start.y)
        # If the helicopter is elsewhere, it first flies empty to the pickup.
        if heli.location == pickup:
            self._board(flight)
            self._set_leg(flight, destination, "to_destination")
        else:
            self._set_leg(flight, pickup, "to_pickup")
        self.flights[flight.id] = flight
        self.stats["flights"] += 1
        self._log("Vuelo", f"{heli.id} autorizado: recoge {', '.join(soldier_ids)} en {pickup} y "
                           f"va a {destination}. Costo {heli.cost} reservado; usos "
                           f"{heli.uses}/{heli.max_uses}.")
        return ActionResult(True, f"Vuelo {flight.id} autorizado.", flight.id)

    def _reserve_in_tower(self, flight, tower, candidates):
        """Reserve slots for the first soldiers that fit; return who got one."""
        count = min(tower.free_slots(), len(candidates))
        chosen = candidates[:count]
        for sid in chosen:
            tower.reserve(sid)
        if chosen:
            flight.reservations[tower.id] = chosen
        return chosen

    def _board(self, flight):
        """Soldiers waiting at the pickup get on the helicopter."""
        flight.aboard.extend(flight.waiting)
        for sid in flight.waiting:
            self.soldiers[sid].location = None
        flight.waiting = []

    def _set_leg(self, flight, vertex_id, phase):
        """Start a new leg; flight time = euclidean distance / speed."""
        target = self.ge.vertex(vertex_id)
        flight.phase = phase
        flight.to_vertex = vertex_id
        flight.to_xy = (target.x, target.y)
        flight.elapsed = 0.0
        fx, fy = flight.from_xy
        flight.duration = distance(fx, fy, target.x, target.y) / flight.helicopter.speed

    def _advance_flight(self, flight, seconds, now):
        """Move a flight for `seconds`; it may finish several legs in one step."""
        # The loop ends when the leg is not finished or the flight is removed.
        while flight.id in self.flights:
            remaining = flight.duration - flight.elapsed
            if seconds < remaining - 1e-12:
                flight.elapsed += seconds
                return
            seconds -= remaining
            flight.from_xy = flight.to_xy
            flight.elapsed = 0.0
            flight.duration = 0.0
            self._flight_arrives(flight, flight.to_vertex, now)

    def _flight_arrives(self, flight, vertex_id, now):
        """End of a leg: board, unload, carry surplus to another tower, or go home."""
        if flight.phase == "to_pickup":
            self._board(flight)
            self._set_leg(flight, flight.destination, "to_destination")
            return
        if flight.phase == "returning":
            for sid in list(flight.aboard):
                self._place_soldier(self.soldiers[sid], vertex_id, now)
            self._log("Vuelo", f"{flight.helicopter.id} regresa a la base con "
                               f"{', '.join(flight.aboard)}: no había más cupo.")
            flight.aboard = []
            self._finish_flight(flight, vertex_id)
            return

        # Arriving at the destination or at an extra tower.
        tower = self.towers.get(vertex_id)
        if tower is None:
            unloaded = list(flight.aboard)   # Not a tower: everyone gets off.
        else:
            # A tower: only the soldiers with a reservation there get off.
            flight.visited_towers.append(vertex_id)
            unloaded = flight.reservations.pop(vertex_id, [])
        for sid in unloaded:
            flight.aboard.remove(sid)
            self._place_soldier(self.soldiers[sid], vertex_id, now)
        if unloaded:
            self._log("Vuelo", f"{flight.helicopter.id} desembarca {', '.join(unloaded)} "
                               f"en {vertex_id}.")
        if not flight.aboard:
            self._finish_flight(flight, vertex_id)
            return

        # Surplus soldiers: nearest tower with room, or back to the base.
        next_tower = self._nearest_tower_with_room(flight, vertex_id)
        if next_tower is None:
            self._set_leg(flight, self.base_id, "returning")
            return
        self._reserve_in_tower(flight, next_tower, list(flight.aboard))
        self._log("Vuelo", f"{flight.helicopter.id} lleva el excedente "
                           f"({', '.join(flight.aboard)}) a la torre libre más cercana: "
                           f"{next_tower.id}.")
        self._set_leg(flight, next_tower.id, "distributing")

    def _nearest_tower_with_room(self, flight, current_id):
        """Closest unvisited tower with free slots; ties by id."""
        here = self.ge.vertex(current_id)
        options = [t for t in self.towers.values()
                   if t.id not in flight.visited_towers and t.free_slots() > 0]
        if not options:
            return None
        return min(options, key=lambda t: (distance(here.x, here.y, t.x, t.y), t.id))

    def _finish_flight(self, flight, vertex_id):
        """Free the helicopter where it is and charge the reserved cost."""
        heli = flight.helicopter
        heli.busy = False
        heli.location = vertex_id
        self.budget.commit_reservation(flight.cost)
        del self.flights[flight.id]
        self._log("Vuelo", f"Operación {flight.id} terminada; {heli.id} queda en {vertex_id}. "
                           f"Se cobran {flight.cost}.")

    # ------------------------------------------------------------------
    # Convoy
    # ------------------------------------------------------------------

    def defenders(self):
        """Soldiers inside towers, as seen by the danger estimate."""
        result = []
        beta = self.params["beta"]
        for soldier in self.soldiers.values():
            if soldier.state != IN_TOWER:
                continue
            tower = self.towers[soldier.tower_id]
            reach = effective_range(soldier.base_range, beta, tower.height)
            result.append(Defender(tower.x, tower.y, reach, soldier.damage_rate()))
        return result

    def current_weights(self):
        """w(e) for every corridor with the defenders active right now."""
        return all_weights(self.gm, self.defenders(), self.params["alpha"])

    def convoy_route_preview(self):
        """Route the convoy would choose if it were deciding right now."""
        # Inside a corridor it cannot turn, so the preview starts at its end.
        start = self.convoy.target if self.convoy.corridor else self.convoy.vertex
        previous = self.convoy.vertex if self.convoy.corridor else self.convoy.previous
        return choose_route(self.gm, start, previous, self.scenario.exit_id, self.current_weights())

    def _convoy_decide(self):
        """At a vertex: recompute w(e), choose a route and take only its first corridor."""
        self.last_weights = self.current_weights()
        decision = choose_route(self.gm, self.convoy.vertex, self.convoy.previous,
                                self.scenario.exit_id, self.last_weights)
        corridor = decision.path.first_edge()
        self.convoy.planned_path = decision.path
        self.convoy.start_corridor(corridor, decision.path.next_vertex())
        self.stats["convoy_decisions"] += 1
        if decision.used_alternative:
            self.stats["convoy_alternatives"] += 1
        if decision.backtracked:
            self.stats["convoy_backtracks"] += 1
        self._log("Convoy", f"En {self.convoy.vertex}: {decision.reason}. Ruta "
                            f"{' → '.join(decision.path.vertices)} (w={decision.path.cost:.1f}); "
                            f"toma {corridor.id} hacia {self.convoy.target}.")

    def _advance_convoy(self, seconds):
        """Move the convoy for `seconds`, deciding again at every vertex it reaches."""
        while seconds > 1e-12 and not self.convoy.arrived and not self.convoy.all_destroyed():
            if self.convoy.corridor is None:
                if self.convoy.vertex == self.scenario.exit_id:
                    self.convoy.arrived = True
                    break
                self._convoy_decide()
            leftover = self.convoy.advance(seconds)
            if leftover is None:
                return   # Still inside the corridor.
            seconds = leftover   # Reached a vertex: use the leftover time to keep going.
            if self.convoy.vertex == self.scenario.exit_id:
                self.convoy.arrived = True

    # ------------------------------------------------------------------
    # Combat
    # ------------------------------------------------------------------

    def _combat(self, now):
        """Every soldier in a tower that is ready and in range attacks once."""
        self.last_shots = []
        alive = self.convoy.alive_units()
        if not alive:
            return
        # The whole convoy shares one position.
        cx, cy = self.convoy.position(self.gm)
        beta = self.params["beta"]
        for soldier in sorted(self.soldiers.values(), key=lambda s: s.id):
            # Only soldiers in towers whose reload time has passed.
            if soldier.state != IN_TOWER or now + 1e-9 < soldier.next_attack_at:
                continue
            tower = self.towers[soldier.tower_id]
            reach = effective_range(soldier.base_range, beta, tower.height)
            if distance(tower.x, tower.y, cx, cy) > reach + 1e-9:
                continue
            # Re-read: an earlier soldier in this loop may have killed units.
            alive = self.convoy.alive_units()
            if not alive:
                break
            if soldier.kind == "artillery":
                targets = alive   # Artillery hits every living machine in range.
            else:
                # Infantry and sniper: lowest current HP, ties by id.
                targets = [min(alive, key=lambda u: (u.hp, u.id))]
            for unit in targets:
                dealt = min(soldier.damage, unit.hp)   # Damage beyond 0 HP is not counted.
                died = unit.receive_damage(soldier.damage)
                self.stats["damage_dealt"] += dealt
                # Each destroyed machine pays its reward exactly once.
                if died and not unit.reward_paid:
                    unit.reward_paid = True
                    self.budget.earn(unit.reward)
                    self.stats["kills"] += 1
                    self._log("Combate", f"{soldier.name()} {soldier.id} desde {tower.id} destruye "
                                         f"{unit.name()} {unit.id}: +{unit.reward}")
            self.stats["shots"] += 1
            self.last_shots.append((soldier.id, tower.id))
            # Next attack after 1 / frequency seconds (e.g. 0.2 att/s -> 5 s).
            soldier.next_attack_at = now + 1.0 / soldier.frequency

    # ------------------------------------------------------------------
    # Clock
    # ------------------------------------------------------------------

    def can_run(self):
        """The clock only runs after confirming towers and before the end."""
        return self.towers_locked and not self.finished

    def step(self):
        """Advance the logical clock by one dt."""
        if not self.can_run():
            return False
        start = self.clock.time
        now = self.clock.advance()
        dt = now - start

        # 1) Timed events due by now (bridge rebuilds).
        for _time, kind, data in self.events.pop_due(now):
            if kind == "rebuild":
                self._finish_rebuild(data)

        # 2) Movements. The convoy waits `convoy_delay` seconds at the entrance,
        #    so it only moves the part of this step that is after its departure.
        departure = self.params["convoy_delay"]
        if now > departure:
            self._advance_convoy(now - max(start, departure))
        # list(...) because trips and flights can be removed while looping.
        for trip in list(self.trips.values()):
            self._advance_trip(trip, dt, now)
        for flight in list(self.flights.values()):
            self._advance_flight(flight, dt, now)

        # 3) Attacks, then 4) end conditions.
        self._combat(now)
        self._check_end(now)
        return True

    def run_for(self, seconds):
        """Run several steps in a row (used by tests); stops if the game ends."""
        steps = int(round(seconds / self.clock.dt))
        for _ in range(steps):
            if not self.step():
                break

    def _check_end(self, now):
        """End conditions in the assignment's order: elimination, exit, time limit."""
        if self.convoy.all_destroyed():
            self._finish(VICTORY_ELIMINATION, "todas las máquinas enemigas fueron destruidas")
        elif self.convoy.arrived:
            alive = len(self.convoy.alive_units())
            self._finish(DEFEAT, f"{alive} máquina(s) viva(s) llegaron a la salida")
        elif now >= self.params["time_limit"] - 1e-9:
            self._finish(VICTORY_RESISTANCE, f"se resistió {self.params['time_limit']:.0f} s "
                                             f"sin llegada enemiga")

    def _finish(self, result, reason):
        """Stop the simulation and record the result."""
        self.finished = True
        self.result = result
        self._log("Fin", f"{result}: {reason} (t={self.clock.time:.1f} s).")

    # ------------------------------------------------------------------
    # Queries and indicators
    # ------------------------------------------------------------------

    def soldiers_at(self, vertex_id, only_available=True):
        """Soldiers standing on a vertex, sorted by id (for the UI lists)."""
        result = []
        for soldier in sorted(self.soldiers.values(), key=lambda s: s.id):
            if soldier.location != vertex_id:
                continue
            if only_available and not soldier.is_available():
                continue
            result.append(soldier)
        return result

    def tower_time_matrix(self):
        """Floyd-Warshall walking times between the base and every tower."""
        table = floyd_warshall(self.ge, self._foot_weight, self._foot_filter)
        # Before confirming, use the proposed towers instead of the built ones.
        ids = [self.base_id] + sorted(self.towers or self.plan.tower_ids())
        return ids, {a: {b: table[a][b] for b in ids} for a in ids}

    def indicators(self):
        """Every number the UI shows in the status cards."""
        alive = self.convoy.alive_units()
        states = {}
        for soldier in self.soldiers.values():
            states[soldier.state] = states.get(soldier.state, 0) + 1
        return {
            "time": self.clock.time,
            "budget_available": self.budget.available(),
            "budget_reserved": self.budget.reserved,
            "budget_spent": self.budget.spent,
            "budget_earned": self.budget.earned,
            "enemies_alive": len(alive),
            "enemies_total": len(self.convoy.units),
            "enemy_hp": sum(u.hp for u in alive),
            "soldiers": len(self.soldiers),
            "soldier_states": states,
            "coverage_percent": self.plan.coverage_percent(),
            "engineers_free": self.engineers_free,
            **self.stats,
        }
