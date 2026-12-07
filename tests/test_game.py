"""Tests for the Game facade, using the small scenario of tests/helpers.py.

Reminder of that scenario:
  GE: B -r1- A -r2(bridge, resistance 1)- T1, and the detour A -r3- T2 -r4- T1.
  GM: IN -c1- MID -c2- OUT, 20 s each. Convoy: 1 truck (100 HP) + 2 robots (50 HP).
  The convoy stays at IN (convoy_delay = 1000) unless a test changes it.
"""

import copy
import unittest

from src.models.units import IDLE, IN_TOWER, STOPPED
from src.simulation.game import DEFEAT, VICTORY_ELIMINATION, VICTORY_RESISTANCE
from tests.helpers import BASE_DATA, make_game, run_until, scenario_data


class PlanningTest(unittest.TestCase):
    """MST, tower selection and locking the towers."""

    def test_towers_and_tree(self):
        game = make_game(confirm=False)
        self.assertEqual(game.plan.tower_ids(), ["T1", "T2"])
        # Kruskal takes r1 (5), r2 (5) and r3 (8); r4 would close a cycle.
        self.assertEqual(sorted(e.id for e in game.tree_edges), ["r1", "r2", "r3"])
        # DT(B, T1) along the tree: r1 + r2 = 5 + 5.
        self.assertEqual(game.tree_distance["T1"], 10)

    def test_actions_need_confirmed_towers_and_cannot_relocate(self):
        game = make_game(confirm=False)
        # Before confirming: no purchases and the clock does not run.
        self.assertFalse(game.buy_soldier("infantry").ok)
        self.assertFalse(game.step())
        self.assertTrue(game.confirm_towers().ok)
        # Confirming twice would mean relocating: not allowed.
        self.assertFalse(game.confirm_towers().ok)


class AtomicActionsTest(unittest.TestCase):
    """Invalid actions return ok=False and leave the state untouched."""

    def test_buying_without_money_changes_nothing(self):
        game = make_game(scenario_data(budget=250))
        self.assertFalse(game.buy_soldier("sniper").ok)   # Sniper costs 300.
        self.assertEqual(game.budget.available(), 250)
        self.assertEqual(game.soldiers, {})

    def test_foot_carries_one_and_moto_two(self):
        game = make_game()
        for _ in range(3):
            game.buy_soldier("infantry")
        self.assertFalse(game.move_soldiers(["S01", "S02"], "T1", "foot").ok)
        self.assertFalse(game.move_soldiers(["S01", "S02", "S03"], "T1", "moto").ok)
        # The failed orders did not move anybody.
        self.assertTrue(all(s.state == IDLE for s in game.soldiers.values()))
        self.assertTrue(game.move_soldiers(["S01", "S02"], "T1", "moto").ok)

    def test_capacity_counts_reservations(self):
        game = make_game()
        for _ in range(4):
            game.buy_soldier("infantry")
        # 3 soldiers on their way to T1: nobody is inside yet, but all 3 slots are reserved.
        self.assertTrue(game.move_soldiers(["S01", "S02"], "T1", "moto").ok)
        self.assertTrue(game.move_soldiers(["S03"], "T1", "foot").ok)
        result = game.move_soldiers(["S04"], "T1", "foot")
        self.assertFalse(result.ok)
        self.assertIn("cupo", result.message)
        self.assertEqual(game.soldiers["S04"].state, IDLE)
        self.assertEqual(game.towers["T1"].used_slots(), 3)


class BridgeTest(unittest.TestCase):
    """Bridge wear, destruction, rerouting, stopped trips and rebuilds."""

    def test_walking_does_not_wear_the_bridge(self):
        game = make_game()
        game.buy_soldier("infantry")
        game.move_soldiers(["S01"], "T1", "foot")
        run_until(game, lambda: game.soldiers["S01"].state == IN_TOWER)
        self.assertEqual(game.ge.edge("r2").resistance, 1)   # Still full.

    def test_moto_destroys_bridge_and_others_recalculate(self):
        game = make_game()
        game.buy_soldier("infantry")
        game.buy_soldier("infantry")
        game.move_soldiers(["S01"], "T1", "moto")      # B-A-T1 by moto: 4 s
        game.move_soldiers(["S02"], "T1", "foot")      # planned B-A-T1, reaches A at 5 s
        # The moto finishes crossing r2 at t=4 and its resistance drops to 0.
        run_until(game, lambda: game.ge.edge("r2").destroyed)
        self.assertEqual(game.stats["bridges_destroyed"], 1)
        # S02 reaches A after the bridge broke, so it must recalculate there.
        run_until(game, lambda: game.soldiers["S02"].state == IN_TOWER)
        self.assertEqual(game.stats["route_recalculations"], 1)
        # A-T2-T1 on foot: 5 + 8 + 8 = 21 s instead of 10 s.
        self.assertAlmostEqual(game.clock.time, 21.0, delta=0.15)

    def test_stopped_soldier_resumes_after_rebuild(self):
        # Without r4 there is no detour: once r2 breaks, A cannot reach T1.
        data = copy.deepcopy(BASE_DATA)
        data["ge"]["edges"] = [e for e in data["ge"]["edges"] if e["id"] != "r4"]
        game = make_game(data)
        game.buy_soldier("infantry")
        game.buy_soldier("infantry")
        game.move_soldiers(["S01"], "T1", "moto")
        game.move_soldiers(["S02"], "T1", "foot")
        run_until(game, lambda: game.soldiers["S02"].state == STOPPED)
        self.assertEqual(game.soldiers["S02"].location, "A")
        # The bridge was destroyed at t=4 and takes 10 s to rebuild.
        run_until(game, lambda: game.soldiers["S02"].state == IN_TOWER)
        self.assertEqual(game.stats["bridges_rebuilt"], 1)
        self.assertGreater(game.clock.time, 14.0)

    def test_second_bridge_waits_for_engineers(self):
        # Turn r4 into a bridge too. Each rebuild needs 2 engineers and there are only 2.
        data = copy.deepcopy(BASE_DATA)
        data["ge"]["edges"][3]["bridge"] = {"max_resistance": 1, "rebuild_time": 10, "crew": 2}
        game = make_game(data)
        # Break both bridges directly (no trips needed for this test).
        game._wear_bridge(game.ge.edge("r2"), "test")
        game._wear_bridge(game.ge.edge("r4"), "test")
        # r2 took every engineer, so r4 waits in the FIFO queue.
        self.assertEqual(game.engineers_free, 0)
        self.assertEqual(game.waiting_rebuilds.to_list(), ["r4"])
        # When r2 is rebuilt, its engineers start r4.
        run_until(game, lambda: not game.ge.edge("r2").destroyed)
        self.assertEqual(game.waiting_rebuilds.to_list(), [])
        self.assertTrue(game.ge.edge("r4").destroyed)
        run_until(game, lambda: not game.ge.edge("r4").destroyed)
        self.assertEqual(game.engineers_free, 2)


class HelicopterTest(unittest.TestCase):
    """Flights: cost, uses, surplus distribution and validation."""

    def fill(self, game, tower, count):
        """Buy `count` infantry soldiers and walk them into `tower`."""
        ids = []
        for _ in range(count):
            ids.append(game.buy_soldier("infantry").details)
        for sid in ids:
            game.move_soldiers([sid], tower, "foot")
        run_until(game, lambda: all(game.soldiers[s].state == IN_TOWER for s in ids))

    def test_excess_goes_to_nearest_tower(self):
        game = make_game()
        self.fill(game, "T1", 2)   # T1 has 1 free slot left.
        group = [game.buy_soldier("infantry").details for _ in range(4)]
        before = game.budget.available()
        self.assertTrue(game.order_flight("HL", group, "T1").ok)
        # Authorizing reserves the cost and counts the use.
        self.assertEqual(game.budget.reserved, 100)
        self.assertEqual(game.helicopters["HL"].uses, 1)
        run_until(game, lambda: not game.flights)
        # 1 soldier gets off at T1, the other 3 are carried to T2.
        self.assertEqual(len(game.towers["T1"].occupants), 3)
        self.assertEqual(len(game.towers["T2"].occupants), 3)
        # The reservation became a real charge, paid only once.
        self.assertEqual(game.budget.reserved, 0)
        self.assertEqual(game.budget.available(), before - 100)
        # Distributing the surplus did not use a second flight.
        self.assertEqual(game.helicopters["HL"].uses, 1)

    def test_returns_to_base_when_no_room(self):
        game = make_game()
        self.fill(game, "T1", 2)   # 1 free slot.
        self.fill(game, "T2", 3)   # Full.
        group = [game.buy_soldier("infantry").details for _ in range(4)]
        game.order_flight("HL", group, "T1")
        run_until(game, lambda: not game.flights)
        # Only 1 fits; the other 3 fly back to the base and stand there.
        placed = [game.soldiers[s] for s in group]
        self.assertEqual(sum(1 for s in placed if s.state == IN_TOWER), 1)
        self.assertTrue(all(s.location == "B" and s.state == IDLE for s in placed[1:]))

    def test_invalid_flights_change_nothing(self):
        game = make_game(scenario_data(budget=150))
        sid = game.buy_soldier("infantry").details     # 50 left, flight costs 100
        self.assertFalse(game.order_flight("HL", [sid], "T1").ok)   # No money.
        self.assertFalse(game.order_flight("XX", [sid], "T1").ok)   # Unknown helicopter.
        self.assertEqual(game.helicopters["HL"].uses, 0)
        self.assertEqual(game.soldiers[sid].state, IDLE)

    def test_max_uses(self):
        game = make_game()
        sid = game.buy_soldier("infantry").details
        # HL has max_uses = 2: fly to A, then back to B.
        for target in ("A", "B"):
            self.assertTrue(game.order_flight("HL", [sid], target).ok)
            run_until(game, lambda: not game.flights)
        # A third flight is rejected.
        result = game.order_flight("HL", [sid], "A")
        self.assertFalse(result.ok)
        self.assertIn("vuelos", result.message)


class CombatTest(unittest.TestCase):
    """Targets, attack timing and rewards. T1 (30,10) is 10 units from IN (30,0)."""

    def test_sniper_hits_weakest_and_waits_one_update(self):
        game = make_game()
        game.buy_soldier("sniper")   # Range 20: reaches the convoy at IN.
        game.move_soldiers(["S01"], "T1", "foot")
        run_until(game, lambda: game.soldiers["S01"].state == IN_TOWER)
        arrival = game.clock.time
        # It does not shoot in the same update it arrives...
        self.assertEqual(game.stats["shots"], 0)
        # ...but it does in the next one.
        game.step()
        self.assertEqual(game.stats["shots"], 1)
        self.assertGreater(game.clock.time, arrival)
        # Convoy: CM01 100 HP, RB01 and RB02 50 HP -> RB01 (lowest HP, then id).
        units = {u.id: u for u in game.convoy.units}
        self.assertFalse(units["RB01"].alive)
        self.assertTrue(units["RB02"].alive)
        self.assertEqual(game.budget.earned, 50)

    def test_artillery_hits_everyone_and_rewards_once(self):
        game = make_game()
        game.buy_soldier("artillery")   # Range 15, damage 100: one shot kills all three.
        game.move_soldiers(["S01"], "T1", "foot")
        run_until(game, lambda: game.stats["shots"] == 1)
        self.assertTrue(game.convoy.all_destroyed())
        # Rewards 100 + 50 + 50, each paid once.
        self.assertEqual(game.budget.earned, 200)
        self.assertEqual(game.result, VICTORY_ELIMINATION)


class EndConditionsTest(unittest.TestCase):
    """Defeat, both victories, tie order and freezing after the end."""

    def test_defeat_when_convoy_reaches_exit(self):
        game = make_game(scenario_data(convoy_delay=0))   # Nobody defends.
        run_until(game, lambda: game.finished, max_seconds=60)
        self.assertEqual(game.result, DEFEAT)
        # IN -> MID -> OUT: 20 + 20 = 40 s.
        self.assertAlmostEqual(game.clock.time, 40.0, delta=0.15)

    def test_victory_by_resistance(self):
        game = make_game(scenario_data(time_limit=5))   # Convoy never leaves IN.
        run_until(game, lambda: game.finished)
        self.assertEqual(game.result, VICTORY_RESISTANCE)

    def test_attacks_are_resolved_before_arrival(self):
        # Same instant: every machine dead AND the convoy at the exit.
        game = make_game()
        game.convoy.arrived = True
        for unit in game.convoy.units:
            unit.alive = False
        game._check_end(10.0)
        # Elimination is checked first, so it wins over defeat.
        self.assertEqual(game.result, VICTORY_ELIMINATION)

    def test_nothing_runs_after_the_end(self):
        game = make_game(scenario_data(time_limit=1))
        run_until(game, lambda: game.finished)
        time = game.clock.time
        # After the end: no steps, no purchases, the clock is frozen.
        self.assertFalse(game.step())
        self.assertFalse(game.buy_soldier("infantry").ok)
        self.assertEqual(game.clock.time, time)


if __name__ == "__main__":
    unittest.main()
