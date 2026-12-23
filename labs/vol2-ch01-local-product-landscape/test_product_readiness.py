"""Unit tests for product_readiness.py (standard library only)."""
from __future__ import annotations

import copy
import json
import unittest
from pathlib import Path

import product_readiness as pr

HERE = Path(__file__).resolve().parent
CASE = json.loads((HERE / "product_case.json").read_text(encoding="utf-8"))


class DiscountTests(unittest.TestCase):
    def test_first_payment_is_undiscounted(self) -> None:
        self.assertEqual(pr.discount_factors(3, 0.10)[0], 1.0)

    def test_five_year_annuity_due_at_ten_percent(self) -> None:
        self.assertAlmostEqual(sum(pr.discount_factors(5, 0.10)), 4.169865, places=6)

    def test_zero_rate_counts_years(self) -> None:
        self.assertEqual(sum(pr.discount_factors(4, 0.0)), 4.0)

    def test_invalid_rate_rejected(self) -> None:
        with self.assertRaises(pr.CaseError):
            pr.discount_factors(5, 1.5)


class TcoTests(unittest.TestCase):
    def setUp(self) -> None:
        self.factors = pr.discount_factors(5, 0.10)
        self.options = {o["id"]: pr.parse_option(o) for o in CASE["options"]}

    def test_open_source_has_no_licence_cost_but_largest_staff_cost(self) -> None:
        results = {k: pr.tco(o, 1000, self.factors) for k, o in self.options.items()}
        self.assertEqual(results["B"]["licence"], 0.0)
        self.assertEqual(max(results, key=lambda k: results[k]["staff"]), "B")

    def test_fixture_totals(self) -> None:
        totals = {k: round(pr.tco(o, 1000, self.factors)["total"])
                  for k, o in self.options.items()}
        self.assertEqual(totals, {"A": 18088, "B": 15912, "C": 13318})

    def test_break_even_multiplier_reproduces_reference_total(self) -> None:
        a = pr.tco(self.options["A"], 1000, self.factors)
        b = pr.tco(self.options["B"], 1000, self.factors)
        m = pr.break_even_multiplier(a["total"], b)
        self.assertAlmostEqual(b["licence"] + b["other"] + m * b["staff"], a["total"])
        self.assertAlmostEqual(m, 1.2088, places=3)

    def test_no_staff_cost_gives_no_break_even(self) -> None:
        self.assertIsNone(pr.break_even_multiplier(
            100.0, {"licence": 1.0, "staff": 0.0, "other": 1.0, "total": 2.0}))

    def test_negative_cost_rejected(self) -> None:
        bad = copy.deepcopy(CASE["options"][0])
        bad["annual"]["hosting"] = -1
        with self.assertRaises(pr.CaseError):
            pr.parse_option(bad)


class SsdfTests(unittest.TestCase):
    def test_nineteen_active_practices_and_pw3_absent(self) -> None:
        self.assertEqual(len(pr.SSDF_PRACTICES), 19)
        self.assertNotIn("PW.3", pr.SSDF_PRACTICES)

    def test_fixture_coverage(self) -> None:
        groups, overall, gaps = pr.ssdf_coverage(CASE["product"]["ssdf"])
        self.assertAlmostEqual(groups["PO"], 0.6)
        self.assertAlmostEqual(groups["RV"], 1 / 3)
        self.assertAlmostEqual(overall, 9.5 / 19)
        self.assertEqual(gaps, ["PO.4", "PS.2", "PW.2", "PW.6", "RV.3"])

    def test_missing_practice_rejected(self) -> None:
        evidence = dict(CASE["product"]["ssdf"])
        del evidence["RV.1"]
        with self.assertRaises(pr.CaseError):
            pr.ssdf_coverage(evidence)

    def test_unknown_status_rejected(self) -> None:
        evidence = dict(CASE["product"]["ssdf"])
        evidence["PO.1"] = "maybe"
        with self.assertRaises(pr.CaseError):
            pr.ssdf_coverage(evidence)


class BuyerCheckTests(unittest.TestCase):
    def test_fixture_buyer_gaps(self) -> None:
        self.assertEqual(pr.buyer_gaps(CASE["product"]["buyer_checks"]),
                         ["3.1.6.3", "3.1.6.4"])

    def test_missing_clause_rejected(self) -> None:
        with self.assertRaises(pr.CaseError):
            pr.buyer_gaps({"4.1.4.9": True})


class EndToEndTests(unittest.TestCase):
    def test_fixture_reports_gaps(self) -> None:
        lines, has_gaps = pr.run(CASE)
        self.assertTrue(has_gaps)
        self.assertEqual(lines[-1], "Result: GAPS REPORTED")

    def test_clean_case_reports_no_gaps(self) -> None:
        case = copy.deepcopy(CASE)
        case["product"]["ssdf"] = {pid: "documented" for pid in pr.SSDF_PRACTICES}
        case["product"]["buyer_checks"] = {c: True for c in pr.BUYER_CLAUSES}
        lines, has_gaps = pr.run(case)
        self.assertFalse(has_gaps)
        self.assertEqual(lines[-1], "Result: NO GAPS")


if __name__ == "__main__":
    unittest.main()
