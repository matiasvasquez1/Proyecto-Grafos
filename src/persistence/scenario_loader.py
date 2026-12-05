"""Read and validate a scenario JSON.

Loading is all-or-nothing: every problem found is collected and, if there
is at least one, no Scenario is returned. The interface then keeps the
scenario that was loaded before.
"""

import json
import math

from src.algorithms.traversal import has_path
from src.models.connections import Corridor, Road
from src.models.positions import BASE, CANDIDATE, POSITION_KINDS, MazeVertex, Position
from src.simulation.scenario import Scenario
from src.structures.graph import Graph

# Values used when the JSON does not give a parameter.
# Only these keys are accepted inside "params"; any other key is an error.
DEFAULT_PARAMS = {
    "max_towers": 3,        # K
    "d0": 10.0,             # D0
    "alpha": 1.0,           # danger -> time
    "beta": 0.05,           # range bonus per unit of height
    "budget": 1500,
    "time_limit": 300.0,
    "convoy_delay": 30.0,   # seconds before the convoy leaves the entrance
    "dt": 0.1,              # logical step in seconds
    "engineers": 4,         # people available to rebuild bridges
}


def load_scenario(path):
    """Read a JSON file. Return (scenario, errors)."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as error:
        # Missing file, no permission or broken JSON: nothing else can be checked.
        return None, [f"No se pudo leer el archivo: {error}"]
    return load_scenario_from_dict(data, name=path)


def load_scenario_from_dict(data, name="escenario"):
    """Validate an already parsed JSON dict. Return (scenario, errors).

    Every section is read even if an earlier one failed, so the user sees
    all the problems at once. If there is any error the scenario is None.
    """
    errors = []   # Every _read_* helper appends its messages here.
    if not isinstance(data, dict):
        return None, ["El JSON debe ser un objeto con las llaves params, ge, gm, convoy."]

    params = _read_params(data.get("params", {}), errors)
    ge, base_id = _read_ge(data.get("ge"), errors)
    gm, entrance_id, exit_id = _read_gm(data.get("gm"), errors)
    convoy = _read_convoy(data.get("convoy"), errors)
    helicopters = _read_helicopters(data.get("helicopters", []), ge, errors)

    # Cross check between sections: a bridge that needs more people than the
    # whole engineers pool could never be rebuilt.
    if ge is not None and params is not None:
        for road in ge.edges.values():
            if road.is_bridge and road.crew > params["engineers"]:
                errors.append(f"El puente {road.id} necesita {road.crew} ingenieros y solo hay "
                              f"{params['engineers']}.")

    # All-or-nothing: with a single error nothing is loaded.
    if errors:
        return None, errors
    scenario = Scenario(data.get("name", name), params, ge, gm, base_id, entrance_id, exit_id,
                        convoy, helicopters)
    return scenario, []




def _is_number(value):
    """True for a finite int or float. bool is rejected (True is an int in Python)."""
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _positive(value):
    """True for a finite number greater than 0."""
    return _is_number(value) and value > 0


def _positive_int(value):
    """True for an int (not bool) greater than 0."""
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def _read_params(raw, errors):
    """Merge the JSON params over DEFAULT_PARAMS and check each value."""
    if not isinstance(raw, dict):
        errors.append("params debe ser un objeto.")
        return None
    params = dict(DEFAULT_PARAMS)   # Copy, so the defaults are never modified.
    for key, value in raw.items():
        if key not in DEFAULT_PARAMS:
            errors.append(f"Parámetro desconocido: {key}")
            continue
        params[key] = value
    # K must be a whole number of towers.
    if not _positive_int(params["max_towers"]):
        errors.append("max_towers (K) debe ser un entero positivo.")
    # These are divided by or used as time steps, so 0 is not allowed.
    for key in ("d0", "time_limit", "dt"):
        if not _positive(params[key]):
            errors.append(f"{key} debe ser un número positivo.")
    # These may be 0 (no danger effect, no bonus, no delay, no money).
    for key in ("alpha", "beta", "convoy_delay", "budget"):
        if not _is_number(params[key]) or params[key] < 0:
            errors.append(f"{key} debe ser un número mayor o igual a 0.")
    if not isinstance(params["engineers"], int) or params["engineers"] < 0:
        errors.append("engineers debe ser un entero mayor o igual a 0.")
    return params


def _read_ge(raw, errors):
    """Build the elevated graph GE. Return (graph, base_id).

    base_id is None unless there is exactly one base.
    """
    if not isinstance(raw, dict):
        errors.append("Falta el grafo elevado 'ge'.")
        return None, None
    graph = Graph("GE")
    bases = []   # Ids of the vertices of type BASE; must end with exactly one.

    # --- Vertices (positions) ---
    for item in raw.get("vertices", []):
        vid = item.get("id")
        x, y, kind = item.get("x"), item.get("y"), item.get("type")
        if not isinstance(vid, str) or not vid:
            errors.append(f"GE: vértice sin identificador válido: {item}")
            continue
        if not (_positive(x) and _positive(y)):
            errors.append(f"GE: {vid} debe tener coordenadas finitas y positivas.")
            continue
        if kind not in POSITION_KINDS:
            errors.append(f"GE: {vid} tiene tipo inválido '{kind}' (use {', '.join(POSITION_KINDS)}).")
            continue
        watch = item.get("watch_radius", 0)   # RV; only required for candidates.
        height = item.get("height", 0)
        if kind == CANDIDATE and not _positive(watch):
            errors.append(f"GE: el candidato {vid} necesita watch_radius (RV) positivo.")
            continue
        if not _is_number(height) or height < 0:
            errors.append(f"GE: {vid} tiene altura inválida.")
            continue
        try:
            graph.add_vertex(Position(vid, x, y, kind, watch, height))
        except ValueError as error:
            # The graph rejects repeated ids; keep its message.
            errors.append(str(error))
            continue
        if kind == BASE:
            bases.append(vid)
    if len(bases) != 1:
        errors.append(f"GE debe tener exactamente una base (tiene {len(bases)}).")

    # --- Edges (roads and bridges) ---
    # Vertices are added first so add_edge can check that both endpoints exist.
    for item in raw.get("edges", []):
        road = _read_road(item, errors)
        if road is None:
            continue   # _read_road already reported the problem.
        try:
            graph.add_edge(road)
        except ValueError as error:
            # Repeated id or an endpoint that does not exist.
            errors.append(f"GE: {error}")
    return graph, (bases[0] if len(bases) == 1 else None)


def _read_road(item, errors):
    """Check one GE edge and return a Road, or None if it is invalid."""
    eid = item.get("id")
    if not isinstance(eid, str) or not eid:
        errors.append(f"GE: arista sin identificador: {item}")
        return None
    # None means that medium cannot use the road; at least one must be allowed.
    foot, moto = item.get("foot"), item.get("moto")
    if foot is None and moto is None:
        errors.append(f"GE: {eid} no permite ningún medio (foot y moto vacíos).")
        return None
    for label, value in (("foot", foot), ("moto", moto)):
        if value is not None and not _positive(value):
            errors.append(f"GE: el tiempo {label} de {eid} debe ser positivo.")
            return None
    # A road with a "bridge" object is a bridge; without it, a plain path.
    bridge = item.get("bridge")
    if bridge is not None:
        ok = (isinstance(bridge, dict) and _positive_int(bridge.get("max_resistance"))
              and _positive(bridge.get("rebuild_time"))
              and isinstance(bridge.get("crew"), int) and bridge.get("crew") >= 0)
        if not ok:
            errors.append(f"GE: el puente {eid} necesita max_resistance entero positivo, "
                          f"rebuild_time positivo y crew entero >= 0.")
            return None
    return Road(eid, item.get("u"), item.get("v"), foot, moto, bridge)


def _read_gm(raw, errors):
    """Build the maze graph GM. Return (graph, entrance_id, exit_id)."""
    if not isinstance(raw, dict):
        errors.append("Falta el laberinto 'gm'.")
        return None, None, None
    graph = Graph("GM")

    # --- Vertices (maze points; any finite coordinates are fine) ---
    for item in raw.get("vertices", []):
        vid, x, y = item.get("id"), item.get("x"), item.get("y")
        if not isinstance(vid, str) or not vid or not (_is_number(x) and _is_number(y)):
            errors.append(f"GM: vértice inválido {item}")
            continue
        try:
            graph.add_vertex(MazeVertex(vid, x, y))
        except ValueError as error:
            errors.append(str(error))

    # --- Edges (corridors) ---
    for item in raw.get("edges", []):
        eid, length, speed = item.get("id"), item.get("length"), item.get("speed")
        # Both must be positive: travel time is length / speed.
        if not isinstance(eid, str) or not (_positive(length) and _positive(speed)):
            errors.append(f"GM: el corredor {eid} necesita length y speed positivos.")
            continue
        try:
            graph.add_edge(Corridor(eid, item.get("u"), item.get("v"), length, speed))
        except ValueError as error:
            errors.append(f"GM: {error}")

    # --- Entrance and exit ---
    entrance, exit_id = raw.get("entrance"), raw.get("exit")
    if entrance not in graph.vertices or exit_id not in graph.vertices:
        errors.append("GM: la entrada y la salida deben ser vértices existentes.")
        return graph, None, None
    if entrance == exit_id:
        errors.append("GM: la entrada y la salida deben ser diferentes.")
    elif not has_path(graph, entrance, exit_id):
        # BFS check: the convoy must be able to reach the exit at all.
        errors.append("GM: no existe camino entre la entrada y la salida.")
    return graph, entrance, exit_id


def _read_convoy(raw, errors):
    """Read how many machines of each kind the convoy has. Return a dict."""
    if not isinstance(raw, dict):
        errors.append("Falta la composición del convoy.")
        return None
    counts = {}   # Machine kind -> how many.
    for kind in ("tank", "truck", "robot"):
        value = raw.get(kind, 0)   # A missing kind means 0 machines.
        if not isinstance(value, int) or value < 0:
            errors.append(f"convoy.{kind} debe ser un entero mayor o igual a 0.")
            value = 0   # Keep going so the other checks can still run.
        counts[kind] = value
    for key in raw:
        if key not in counts:
            errors.append(f"convoy: tipo desconocido '{key}'.")
    if sum(counts.values()) == 0:
        errors.append("El convoy debe tener al menos una máquina.")
    return counts


def _read_helicopters(raw, ge, errors):
    """Check the helicopter list. Return the valid JSON items (Scenario builds them)."""
    specs = []    # Valid helicopter dicts, in JSON order.
    seen = set()  # Ids already read, to reject repeated ones.
    for item in raw:
        hid = item.get("id")
        if not isinstance(hid, str) or hid in seen:
            errors.append(f"Helicóptero con id inválido o repetido: {item}")
            continue
        seen.add(hid)
        if not (_positive(item.get("speed")) and _is_number(item.get("cost"))
                and item.get("cost") >= 0 and _positive_int(item.get("max_uses"))):
            errors.append(f"Helicóptero {hid}: speed positiva, cost >= 0 y max_uses entero positivo.")
            continue
        # "home" is optional; if given, it must be a position of GE.
        home = item.get("home")
        if home is not None and (ge is None or home not in ge.vertices):
            errors.append(f"Helicóptero {hid}: la posición home '{home}' no existe en GE.")
            continue
        specs.append(item)
    return specs
