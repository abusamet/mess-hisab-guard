# SPDX-License-Identifier: MIT
import json
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mess_hisab_guard import (audit, minimal_transfers, parse_deposits,
                              parse_expenses, parse_meals, parse_members)
from mess_hisab_guard.cli import DEMO, main, render_csv, render_text

MEMBERS = "member,room_share,active_days\nA,1,\nB,1,\n"
MEALS = "member,units,guest_meals\nA,60,0\nB,40,0\n"
EXPENSES = ("date,payer,amount,category,kind,participants,paid_from\n"
            "2026-12-02,A,5000,rice and fish,meal,,fund\n"
            "2026-12-01,A,4000,house rent,fixed,,fund\n")
DEPOSITS = ("date,member,amount,method,trxid\n"
            "2026-12-01,A,5000,bkash,T1\n2026-12-01,B,4000,bkash,T2\n")


def run(members=MEMBERS, meals=MEALS, expenses=EXPENSES, deposits=DEPOSITS,
        **kw):
    return audit(parse_members(members), parse_meals(meals),
                 parse_expenses(expenses), parse_deposits(deposits), **kw)


def codes(report):
    return {f["code"] for f in report["flags"]}


class TestSettlement(unittest.TestCase):
    def test_meal_rate(self):
        self.assertEqual(run()["meal_rate"], 50.0)

    def test_fixed_split_equal_not_by_meals(self):
        r = run()
        self.assertEqual([m["fixed_share"] for m in r["members"]],
                         [2000.0, 2000.0])

    def test_meal_cost_by_units(self):
        r = run()
        self.assertEqual([m["meal_cost"] for m in r["members"]],
                         [3000.0, 2000.0])

    def test_balances_and_verdicts(self):
        r = run()
        self.assertEqual(r["members"][0]["balance"], 0.0)
        self.assertEqual(r["members"][0]["verdict"], "SETTLED")

    def test_guest_meals_charged_to_host(self):
        r = run(meals="member,units,guest_meals\nA,50,10\nB,40,0\n")
        self.assertEqual(r["total_meal_units"], 100.0)
        self.assertEqual(r["members"][0]["meal_cost"], 3000.0)

    def test_slot_weights_half_breakfast(self):
        meals = parse_meals("date,member,breakfast,lunch,dinner\n"
                            "2026-12-01,A,yes,yes,off\n")
        self.assertEqual(meals[0].units, 1.5)

    def test_blank_slot_flagged_not_off(self):
        r = run(meals="date,member,breakfast,lunch,dinner\n"
                      "2026-12-01,A,,yes,yes\n2026-12-01,B,off,yes,yes\n")
        self.assertIn("BLANK_MEAL_SLOT", codes(r))

    def test_room_share_weights_fixed(self):
        r = run(members="member,room_share\nA,2\nB,1\n")
        self.assertAlmostEqual(r["members"][0]["fixed_share"], 2666.67, 2)

    def test_prorated_fixed_for_partial_month(self):
        r = run(members="member,room_share,active_days\nA,1,30\nB,1,15\n")
        self.assertIn("PRORATED_FIXED_SHARE", codes(r))
        self.assertLess(r["members"][1]["fixed_share"],
                        r["members"][0]["fixed_share"])

    def test_no_prorate_option(self):
        r = run(members="member,room_share,active_days\nA,1,30\nB,1,15\n",
                fixed_prorate=False)
        self.assertEqual(r["members"][0]["fixed_share"],
                         r["members"][1]["fixed_share"])

    def test_feast_split_among_participants_only(self):
        exp = EXPENSES + "2026-12-24,A,1000,biryani feast,feast,A,fund\n"
        r = run(expenses=exp)
        self.assertEqual(r["members"][0]["feast_share"], 1000.0)
        self.assertEqual(r["members"][1]["feast_share"], 0.0)

    def test_own_cash_credited_fund_not(self):
        exp = EXPENSES.replace("rice and fish,meal,,fund",
                               "rice and fish,meal,,own")
        r = run(expenses=exp)
        self.assertEqual(r["members"][0]["own_cash_bazaar"], 5000.0)
        self.assertEqual(run()["members"][0]["own_cash_bazaar"], 0.0)


class TestFlags(unittest.TestCase):
    def test_fixed_in_meal_rate(self):
        exp = EXPENSES + "2026-12-03,A,1000,wifi,meal,,fund\n"
        self.assertIn("FIXED_IN_MEAL_RATE", codes(run(expenses=exp)))

    def test_meal_in_fixed(self):
        exp = EXPENSES + "2026-12-03,A,1000,rice,feast,,fund\n".replace(
            "feast", "fixed")
        self.assertIn("MEAL_IN_FIXED", codes(run(expenses=exp)))

    def test_duplicate_trxid_counted_once(self):
        dep = DEPOSITS + "2026-12-02,B,4000,bkash,T2\n"
        r = run(deposits=dep)
        self.assertIn("DUPLICATE_TRXID", codes(r))
        self.assertEqual(r["members"][1]["deposited"], 4000.0)

    def test_missing_trxid_for_bkash(self):
        dep = "date,member,amount,method,trxid\n2026-12-01,A,5000,bkash,\n"
        self.assertIn("MISSING_TRXID", codes(run(deposits=dep)))

    def test_unknown_member_and_payer(self):
        r = run(meals=MEALS + "Z,10,0\n",
                expenses=EXPENSES + "2026-12-03,Z,500,rice,meal,,own\n")
        self.assertIn("UNKNOWN_MEMBER", codes(r))
        self.assertIn("UNKNOWN_PAYER", codes(r))

    def test_duplicate_meal_row(self):
        meals = ("date,member,breakfast,lunch,dinner\n"
                 "2026-12-01,A,off,yes,yes\n2026-12-01,A,off,yes,yes\n"
                 "2026-12-01,B,off,yes,yes\n")
        self.assertIn("DUPLICATE_MEAL_ROW", codes(run(meals=meals)))

    def test_impossible_meal_count(self):
        r = run(meals="member,units\nA,200\nB,40\n")
        self.assertIn("IMPOSSIBLE_MEAL_COUNT", codes(r))

    def test_bazaar_spike(self):
        exp = ("date,payer,amount,category,kind\n"
               "2026-12-01,A,500,rice,meal\n2026-12-02,A,600,fish,meal\n"
               "2026-12-03,B,550,dal,meal\n2026-12-04,B,9000,meat,meal\n")
        self.assertIn("BAZAAR_SPIKE", codes(run(expenses=exp)))

    def test_fund_deficit_and_surplus(self):
        self.assertIn("FUND_SURPLUS", codes(run(
            deposits=DEPOSITS + "2026-12-03,A,500,cash,\n")))
        dep = "date,member,amount,method\n2026-12-01,A,100,cash\n"
        self.assertIn("FUND_DEFICIT", codes(run(deposits=dep)))

    def test_zero_meals_flag(self):
        r = run(meals="member,units\nA,60\nB,0\n")
        self.assertIn("ZERO_MEALS_FULL_FIXED", codes(r))

    def test_minimal_transfers(self):
        t = minimal_transfers({"A": -100.0, "B": 60.0, "C": 40.0})
        self.assertEqual(sum(x["amount"] for x in t), 100.0)
        self.assertEqual(len(t), 2)


class TestCli(unittest.TestCase):
    def test_demo_report(self):
        r = audit(parse_members(DEMO["members"]), parse_meals(DEMO["meals"]),
                  parse_expenses(DEMO["expenses"]),
                  parse_deposits(DEMO["deposits"]))
        self.assertEqual(r["meal_rate"], 66.0793)
        self.assertIn("Meal rate: 66.08", render_text(r))
        self.assertIn("মিল রেট", render_text(r, "bn"))

    def test_csv_render(self):
        self.assertIn("member,meal_units", render_csv(run()))

    def test_strict_exit_code(self):
        self.assertEqual(main(["demo", "--strict"]), 2)
        self.assertEqual(main(["demo"]), 0)

    def test_json_output_via_subprocess(self):
        root = Path(__file__).resolve().parents[1]
        out = subprocess.run(
            [sys.executable, "-m", "mess_hisab_guard", "demo",
             "--format", "json"], cwd=root, capture_output=True, text=True)
        self.assertEqual(out.returncode, 0)
        self.assertEqual(json.loads(out.stdout)["summary"]["members"], 4)


if __name__ == "__main__":
    unittest.main()
