"""Unit tests for soc_sourcing.py (standard library only)."""
from __future__ import annotations

import copy
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import soc_sourcing as ss

HERE = Path(__file__).resolve().parent
CASE = json.loads((HERE / "consortium_case.json").read_text(encoding="utf-8"))


class StaffingTests(unittest.TestCase):
    def test_fte_floor_matches_volume_1(self) -> None:
        self.assertEqual(ss.fte_floor(1, 40, 0.15), 5)   # ceil(168 / 34)
        self.assertEqual(ss.fte_floor(2, 40, 0.15), 10)  # ceil(336 / 34)
        self.assertEqual(ss.fte_floor(1, 42, 0.0), 4)    # exact division
        self.assertEqual(ss.fte_floor(1, 48, 0.0), 4)    # ceil(3.5)
        self.assertEqual(ss.fte_floor(1, 40, 0.0), 5)    # ceil(4.2), not round


class SocCostTests(unittest.TestCase):
    def setUp(self) -> None:
        self.costs, self.facts = ss.soc_costs(CASE)

    def test_in_house(self) -> None:
        self.assertEqual(self.facts["ih_fte"], 6)
        self.assertEqual(self.costs["FinCo-A"]["in_house"], 6600)

    def test_mssp(self) -> None:
        self.assertEqual(self.costs["FinCo-A"]["mssp"], 300 * 3 + 600 / 3 + 500)
        self.assertEqual(self.costs["FinCo-E"]["mssp"], 4450)

    def test_shared_split_by_endpoints(self) -> None:
        self.assertEqual(self.facts["sh_total"], 13000)
        self.assertAlmostEqual(self.costs["FinCo-A"]["shared"], 300 / 3500 * 13000 + 250)
        total = sum(c["shared"] for c in self.costs.values())
        self.assertAlmostEqual(total, 13000 + 5 * 250)

    def test_equal_split(self) -> None:
        case = copy.deepcopy(CASE)
        case["options"]["shared_soc"]["split"] = "equal"
        costs, _ = ss.soc_costs(case)
        self.assertEqual({round(c["shared"]) for c in costs.values()}, {2850})

    def test_large_members_prefer_mssp(self) -> None:
        best = {n: min(c, key=c.get) for n, c in self.costs.items()}
        self.assertEqual(best, {"FinCo-A": "shared", "FinCo-B": "shared",
                                "FinCo-C": "shared", "FinCo-D": "mssp",
                                "FinCo-E": "mssp"})


class LogAndDfirTests(unittest.TestCase):
    def test_tiered_storage(self) -> None:
        lc = ss.log_costs(CASE["members"][0], CASE["log_policy"])
        self.assertAlmostEqual(lc["tiered"], 12 * (2 * 90 * 0.10 + 2 * 640 / 5 * 0.01))
        self.assertAlmostEqual(lc["all_hot"], 12 * 2 * 730 * 0.10)
        self.assertAlmostEqual(lc["saving"], 1 - 246.72 / 1752)

    def test_no_compression_no_cold_price_difference(self) -> None:
        policy = dict(CASE["log_policy"], cold_compression_ratio=1,
                      cold_price_per_gb_month=0.10)
        lc = ss.log_costs(CASE["members"][0], policy)
        self.assertAlmostEqual(lc["saving"], 0.0)

    def test_dfir_break_even(self) -> None:
        in_house, fee, per_incident, break_even = ss.dfir(CASE)
        self.assertEqual((in_house, fee, per_incident), (1600, 300, 400))
        self.assertAlmostEqual(break_even, 3.25)


class RunTests(unittest.TestCase):
    def test_fixture_findings(self) -> None:
        lines, findings = ss.run(CASE)
        self.assertTrue(findings)
        self.assertIn("  - FinCo-E: log retention 365 days is below the required 730 days",
                      lines)
        self.assertEqual(lines[-1], "Result: FINDINGS REPORTED")

    def test_compliant_case_has_no_findings(self) -> None:
        case = copy.deepcopy(CASE)
        del case["members"][4]["log_policy_override"]
        lines, findings = ss.run(case)
        self.assertFalse(findings)
        self.assertEqual(lines[-1], "Result: NO FINDINGS")

    def test_missing_oversight_is_a_finding(self) -> None:
        case = copy.deepcopy(CASE)
        case["options"]["mssp"]["liaison_fte"] = 0
        lines, _ = ss.run(case)
        self.assertIn("  - MSSP: no internal FTE retained to oversee the provider", lines)

    def test_dfir_choice_per_member(self) -> None:
        lines, _ = ss.run(CASE)
        rows = {ln.split()[0]: ln.split()[-1] for ln in lines
                if ln.startswith("FinCo-") and ln.split()[-1] in ("RETAINER", "IN-HOUSE")}
        self.assertEqual(rows, {"FinCo-A": "RETAINER", "FinCo-B": "RETAINER",
                                "FinCo-C": "RETAINER", "FinCo-D": "RETAINER",
                                "FinCo-E": "IN-HOUSE"})

    def test_main_exit_code_1(self) -> None:
        with redirect_stdout(io.StringIO()) as out:
            code = ss.main(["soc_sourcing.py", str(HERE / "consortium_case.json")])
        self.assertEqual(code, 1)
        self.assertIn("break-even 3.25 incidents/year", out.getvalue())


class InputErrorTests(unittest.TestCase):
    def run_main(self, raw: object) -> int:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.json"
            path.write_text(json.dumps(raw), encoding="utf-8")
            with redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO()):
                return ss.main(["soc_sourcing.py", str(path)])

    def test_invalid_inputs_exit_2(self) -> None:
        def mutate(fn):
            case = copy.deepcopy(CASE)
            fn(case)
            return case
        cases = [
            mutate(lambda c: c.pop("dfir")),
            mutate(lambda c: c["members"].pop() and c["members"].clear()),
            mutate(lambda c: c["members"][1].update(name="FinCo-A")),
            mutate(lambda c: c["members"][0].update(endpoints=0)),
            mutate(lambda c: c["members"][0].update(endpoints="300")),
            mutate(lambda c: c["staffing"].update(leave_fraction=1.0)),
            mutate(lambda c: c["options"]["shared_soc"].update(split="usage")),
            mutate(lambda c: c["options"]["mssp"].update(contract_years=0)),
            mutate(lambda c: c["log_policy"].update(cold_compression_ratio=0.5)),
            mutate(lambda c: c["options"]["in_house"].pop("seats")),
            [1, 2, 3],
        ]
        for raw in cases:
            with self.subTest(case=str(raw)[:50]):
                self.assertEqual(self.run_main(raw), 2)

    def test_usage_and_missing_file_exit_2(self) -> None:
        with redirect_stderr(io.StringIO()):
            self.assertEqual(ss.main(["soc_sourcing.py"]), 2)
            self.assertEqual(ss.main(["soc_sourcing.py", str(HERE / "nope.json")]), 2)


if __name__ == "__main__":
    unittest.main()
