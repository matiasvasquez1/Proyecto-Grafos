"""Small scenarios built in code for the tests.

The tests never read JSON files from disk: they build the scenario from the
dict below and pass it through the real loader, so validation is also used.
"""

import copy

from src.persistence.scenario_loader import load_scenario_from_dict
from src.simulation.game import Game

# Small scenario used by most tests.
# GE: base B -> transit A -> candidates T1 (through bridge r2) and T2.
#     r2 has resistance 1, so the first moto crossing destroys it.
# GM: straight maze IN -> MID -> OUT, every corridor takes 20 s.
# alpha = beta = 0 (no danger, no height bonus) and convoy_delay = 1000,
# so the convoy does not move unless a test changes those values.
BASE_DATA = {
    "name": "prueba",
    "params": {"max_towers": 2, "d0": 10, "alpha": 0.0, "beta": 0.0, "budget": 5000,
               "time_limit": 300, "convoy_delay": 1000, "dt": 0.1, "engineers": 2},
    "ge": {
        "vertices": [
            {"id": "B", "x": 10, "y": 10, "type": "base"},
            {"id": "A", "x": 20, "y": 10, "type": "transit"},
            {"id": "T1", "x": 30, "y": 10, "type": "candidate", "watch_radius": 10, "height": 0},
            {"id": "T2", "x": 30, "y": 30, "type": "candidate", "watch_radius": 10, "height": 0},
        ],
        "edges": [
            {"id": "r1", "u": "B", "v": "A", "foot": 5, "moto": 2},
            # Bridge: breaks after 1 moto crossing; rebuild takes 10 s and 2 engineers.
            {"id": "r2", "u": "A", "v": "T1", "foot": 5, "moto": 2,
             "bridge": {"max_resistance": 1, "rebuild_time": 10, "crew": 2}},
            # r3 + r4: longer detour to T1 when the bridge is destroyed.
            {"id": "r3", "u": "A", "v": "T2", "foot": 8, "moto": 3},
            {"id": "r4", "u": "T2", "v": "T1", "foot": 8, "moto": 3},
        ],
    },
    "gm": {
        "entrance": "IN", "exit": "OUT",
        "vertices": [
            {"id": "IN", "x": 30, "y": 0},
            {"id": "MID", "x": 30, "y": 20},
            {"id": "OUT", "x": 30, "y": 40},
        ],
        "edges": [
            {"id": "c1", "u": "IN", "v": "MID", "length": 20, "speed": 1},
            {"id": "c2", "u": "MID", "v": "OUT", "length": 20, "speed": 1},
        ],
    },
    "convoy": {"tank": 0, "truck": 1, "robot": 2},
    "helicopters": [{"id": "HL", "speed": 10, "cost": 100, "max_uses": 2}],
}


def scenario_data(**changes):
    """Deep copy of BASE_DATA with some values of "params" changed.

    Example: scenario_data(alpha=2.0, convoy_delay=0).
    The deep copy keeps BASE_DATA intact, so one test never affects another.
    """
    data = copy.deepcopy(BASE_DATA)
    data["params"].update(changes)
    return data


def make_game(data=None, confirm=True):
    """Load the scenario with the real loader and create a Game.

    Fails the test if the loader reports errors. With confirm=True the
    proposed towers are confirmed, so soldiers can be bought right away.
    """
    scenario, errors = load_scenario_from_dict(data or scenario_data())
    if errors:
        raise AssertionError(errors)
    game = Game(scenario)
    if confirm:
        result = game.confirm_towers()
        assert result.ok, result.message
    return game


def run_until(game, condition, max_seconds=100):
    """Step the game until condition() is True or max_seconds pass.

    Returns whether the condition was reached. Also stops if the game ends.
    """
    for _ in range(int(max_seconds / game.clock.dt)):
        if condition():
            return True
        if not game.step():
            break   # Game over (or not running): no more steps.
    return condition()
