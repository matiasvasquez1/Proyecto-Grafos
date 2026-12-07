"""Unit tests for the scenario loader in src/persistence.

Valid scenarios must load with no errors. Every invalid scenario must be
rejected (scenario is None) with a message that explains the problem.
"""

import copy
import json
import os
import tempfile
import unittest

from src.persistence.scenario_loader import load_scenario, load_scenario_from_dict
from tests.helpers import BASE_DATA


class ValidScenariosTest(unittest.TestCase):
    def test_both_delivered_scenarios_load(self):
        # The two JSON files we hand in must load cleanly and have a base.
        for path in ("data/escenario_simple.json", "data/escenario_complejo.json"):
            scenario, errors = load_scenario(path)
            self.assertEqual(errors, [], path)   # path is shown if it fails.
            self.assertIsNotNone(scenario.base_id)

    def test_defaults_fill_missing_params(self):
        # deepcopy so BASE_DATA is not changed for the other tests.
        data = copy.deepcopy(BASE_DATA)
        del data["params"]["time_limit"]
        scenario, errors = load_scenario_from_dict(data)
        # A missing param is not an error: DEFAULT_PARAMS gives 300 s.
        self.assertEqual(errors, [])
        self.assertEqual(scenario.params["time_limit"], 300.0)


class InvalidScenariosTest(unittest.TestCase):
    def assert_rejected(self, data, fragment):
        """Check that nothing loads and that some error message contains fragment."""
        scenario, errors = load_scenario_from_dict(data)
        self.assertIsNone(scenario)   # All-or-nothing: no partial scenario.
        self.assertTrue(any(fragment in e for e in errors), errors)

    def test_two_bases(self):
        # Turn a second GE vertex into a base: there must be exactly one.
        data = copy.deepcopy(BASE_DATA)
        data["ge"]["vertices"][1]["type"] = "base"
        self.assert_rejected(data, "exactamente una base")

    def test_negative_coordinates(self):
        # GE coordinates must be positive.
        data = copy.deepcopy(BASE_DATA)
        data["ge"]["vertices"][0]["x"] = -1
        self.assert_rejected(data, "positivas")

    def test_entrance_equals_exit(self):
        # The exit is set to the entrance id ("IN"): they must be different.
        data = copy.deepcopy(BASE_DATA)
        data["gm"]["exit"] = "IN"
        self.assert_rejected(data, "diferentes")

    def test_no_path_in_maze(self):
        # Keep only the first corridor, so the exit can no longer be reached.
        data = copy.deepcopy(BASE_DATA)
        data["gm"]["edges"] = data["gm"]["edges"][:1]
        self.assert_rejected(data, "no existe camino")

    def test_bad_bridge_and_crew(self):
        # The bridge asks for 9 people, more than the whole engineers pool,
        # so it could never be rebuilt.
        data = copy.deepcopy(BASE_DATA)
        data["ge"]["edges"][1]["bridge"]["crew"] = 9
        self.assert_rejected(data, "ingenieros")

    def test_edge_to_missing_vertex(self):
        # Road from the base to "ZZ", a vertex that does not exist in GE.
        data = copy.deepcopy(BASE_DATA)
        data["ge"]["edges"].append({"id": "rx", "u": "B", "v": "ZZ", "foot": 1})
        self.assert_rejected(data, "no existe")

    def test_unknown_param(self):
        # Only the keys of DEFAULT_PARAMS are accepted inside "params".
        data = copy.deepcopy(BASE_DATA)
        data["params"]["speed_hack"] = 3
        self.assert_rejected(data, "desconocido")

    def test_broken_file(self):
        # Write a temporary file with broken JSON. delete=False so it can be
        # opened again by the loader (needed on Windows).
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
            handle.write("{ not json")
            path = handle.name
        try:
            scenario, errors = load_scenario(path)
            self.assertIsNone(scenario)
            self.assertIn("No se pudo leer", errors[0])
        finally:
            os.remove(path)   # Always clean up, even if an assert fails.

    def test_round_trip_through_disk(self):
        # Save BASE_DATA to a real file and load it back with load_scenario.
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False,
                                         encoding="utf-8") as handle:
            json.dump(BASE_DATA, handle)
            path = handle.name
        try:
            scenario, errors = load_scenario(path)
            self.assertEqual(errors, [])
            self.assertEqual(scenario.ge.vertex_count(), 4)   # Same vertices as BASE_DATA.
        finally:
            os.remove(path)


if __name__ == "__main__":
    unittest.main()
