"""Greedy tower selection.

S(p) = C(p) / (1 + DT(B, p) / D0)

C(p)     total length of the corridors not yet covered that p watches
DT(B, p) walking time from the base to p following the MST (not Dijkstra)
D0       positive reference time

At every round the candidate with the highest positive score is chosen,
then C(p) is recomputed for everybody. Ties: smaller DT, then smaller id.
It stops after K towers or when no candidate adds new coverage.
"""

from src.algorithms.geometry import distance, edge_points

# Tolerance for comparing floats (avoids errors like 0.1 + 0.2 != 0.3).
EPSILON = 1e-9


class SelectionStep:
    """One round of the greedy selection: which tower was chosen and why."""

    def __init__(self, position_id, score, coverage, tree_distance, new_corridors):
        self.position_id = position_id          # Id of the chosen candidate.
        self.score = score                      # S(p) at the moment of choosing.
        self.coverage = coverage                # C(p) at the moment of choosing.
        self.tree_distance = tree_distance      # DT(B, p).
        self.new_corridors = new_corridors      # Corridor ids newly covered by this tower.

    def __repr__(self):
        # Short debug representation, e.g. "SelectionStep(P3, S=12.50)".
        return f"SelectionStep({self.position_id}, S={self.score:.2f})"


class TowerPlan:
    """Result of the selection: chosen towers, coverage and totals for the UI."""

    def __init__(self, steps, watched, covered, total_length, covered_length):
        self.steps = steps                  # SelectionStep list, in choosing order.
        self.watched = watched              # Candidate id -> set of corridor ids it watches.
        self.covered = covered              # Corridor ids covered by the chosen towers.
        self.total_length = total_length    # Sum of the lengths of all corridors.
        self.covered_length = covered_length  # Sum of the lengths of covered corridors.

    def tower_ids(self):
        """Ids of the chosen towers, in choosing order."""
        return [step.position_id for step in self.steps]

    def coverage_percent(self):
        """Covered length as a percentage of the total maze length."""
        if self.total_length == 0:
            return 0.0   # Avoid dividing by zero on an empty maze.
        return 100.0 * self.covered_length / self.total_length


def watched_corridors(position, maze):
    """Corridor ids whose midpoint is within the watch radius RV of the position."""
    result = set()
    for corridor in maze.edges.values():
        # Only the midpoint matters for coverage; start and end are ignored.
        _start, (mx, my), _end = edge_points(maze, corridor)
        if distance(position.x, position.y, mx, my) <= position.watch_radius + EPSILON:
            result.add(corridor.id)
    return result


def select_towers(candidates, maze, tree_distance, max_towers, d0):
    """Run the greedy selection and return a TowerPlan.

    candidates: Position objects that are already inside the base component.
    maze: GM graph (its edges are the corridors).
    tree_distance: vertex id -> DT(B, p) along the MST.
    max_towers: K, the maximum number of towers.
    d0: D0, the positive reference time.
    Cost: O(K * C * M) where C = candidates and M = corridors.
    """
    # Precompute once what each candidate watches; it never changes.
    watched = {p.id: watched_corridors(p, maze) for p in candidates}
    covered = set()   # Corridor ids already covered by chosen towers.
    chosen = set()    # Ids of the candidates already chosen.
    steps = []        # One SelectionStep per chosen tower.

    while len(steps) < max_towers:
        best = None   # Best option of this round: (score, dt, id, coverage, new_corridors)
        for position in candidates:
            if position.id in chosen:
                continue
            # C(p) only counts corridors that are still uncovered.
            new_corridors = watched[position.id] - covered
            coverage = sum(maze.edge(cid).length for cid in new_corridors)
            dt = tree_distance[position.id]
            score = coverage / (1.0 + dt / d0)   # S(p)
            if score <= EPSILON:
                continue   # Only positive scores can be chosen.
            option = (score, dt, position.id, coverage, new_corridors)
            if best is None or _is_better(option, best):
                best = option
        if best is None:
            break   # Nobody adds new coverage: stop before reaching K.
        score, dt, position_id, coverage, new_corridors = best
        chosen.add(position_id)
        covered |= new_corridors   # Next round C(p) is recomputed without these.
        steps.append(SelectionStep(position_id, score, coverage, dt, sorted(new_corridors)))

    total_length = sum(c.length for c in maze.edges.values())
    covered_length = sum(maze.edge(cid).length for cid in covered)
    return TowerPlan(steps, watched, covered, total_length, covered_length)


def _is_better(option, best):
    """Higher score wins; ties go to smaller DT, then smaller id."""
    score, dt, position_id = option[0], option[1], option[2]
    best_score, best_dt, best_id = best[0], best[1], best[2]
    # 1) Score (compared with EPSILON so tiny float noise is a tie).
    if score > best_score + EPSILON:
        return True
    if score < best_score - EPSILON:
        return False
    # 2) Tie on score: smaller tree distance DT wins.
    if dt < best_dt - EPSILON:
        return True
    if dt > best_dt + EPSILON:
        return False
    # 3) Tie on DT too: smaller id (lexicographic for string ids) wins.
    return position_id < best_id
