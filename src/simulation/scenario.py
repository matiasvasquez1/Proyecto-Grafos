"""Everything read from a scenario JSON, already validated.

The loader (src/persistence) builds a Scenario only when the JSON has no
errors. A Scenario is plain data: the simulation reads it to start a game.
"""


class Scenario:
    """Initial data of one scenario: both graphs, special vertices and settings."""

    def __init__(self, name, params, ge, gm, base_id, entrance_id, exit_id,
                 convoy_counts, helicopter_specs):
        self.name = name                        # Scenario name, shown in the UI.
        self.params = params                    # Dict of numeric parameters (K, D0, alpha, beta...).
        self.ge = ge                            # GE: Graph of Position / Road (elevated network).
        self.gm = gm                            # GM: Graph of MazeVertex / Corridor (maze).
        self.base_id = base_id                  # Id of the single base in GE.
        self.entrance_id = entrance_id          # Id of the convoy entrance in GM.
        self.exit_id = exit_id                  # Id of the convoy exit in GM (different from entrance).
        self.convoy_counts = convoy_counts      # Machines per type: {"tank": n, "truck": n, "robot": n}.
        self.helicopter_specs = helicopter_specs  # Data to create each Helicopter (speed, cost, uses...).
