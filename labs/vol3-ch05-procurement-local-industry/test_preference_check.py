"""Tests for preference_check.py (Lab 5.1). Run: python3 -m unittest -v"""
from __future__ import annotations

import copy
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import preference_check  # noqa: E402

CLEAN = {
    "sbom": True, "support_years": 5, "vuln_policy": True,
    "test_report_date": "2028-06-01", "log_export": True,
    "patch_days": 30,
}
BASE = {
    "tender": {"id": "T-1", "title": "Test tender (fictional)",
               "bid_date": "2029-03-01"},
    "rules": {"preference_margin": 0.10, "local_content_min": 0.30,
              "local_share_min": 0.50, "min_support_years": 5,
              "max_test_age_days": 730, "patch_days_max": 30},
    "bids": [
        {"id": "L1", "bidder": "Local A (fictional)", "origin": "local",
         "local_share": 1.0, "local_content": 0.40, "price": 1050,
         "evidence": dict(CLEAN)},
        {"id": "F1", "bidder": "Foreign B (fictional)", "origin": "foreign",
         "local_share": 0.0, "local_content": 0.0, "price": 1000,
         "evidence": dict(CLEAN)},
    ],
}


def run(tender: dict) -> tuple[int, str, str]:
    """Write a tender to a temp file and run main() on it."""
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "t.json")
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(tender, handle)
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = preference_check.main(["preference_check.py", path])
    return code, out.getvalue(), err.getvalue()


def variant(**evidence: object) -> dict:
    """Return BASE with the local bid's evidence changed."""
    tender = copy.deepcopy(BASE)
    tender["bids"][0]["evidence"].update(evidence)
    return tender


class SampleTests(unittest.TestCase):
    def test_sample_awards_and_cost(self) -> None:
        code, out, _ = run(json.loads(
            (HERE / "tender.json").read_text(encoding="utf-8")))
        self.assertEqual(code, 1)
        self.assertIn("Award with preference:    B3 at 1,120,000", out)
        self.assertIn("Award without preference: B4 at 1,060,000", out)
        self.assertIn("Cost of preference: 60,000 (5.7% above", out)
        self.assertIn("Summary: 6 bids; 4 cleared the floor, 2 failed it.",
                      out)

    def test_sample_output_width(self) -> None:
        _, out, _ = run(json.loads(
            (HERE / "tender.json").read_text(encoding="utf-8")))
        self.assertLessEqual(max(len(x) for x in out.splitlines()), 78)


class FloorTests(unittest.TestCase):
    def test_clean_tender_exits_zero(self) -> None:
        code, out, _ = run(BASE)
        self.assertEqual(code, 0)
        self.assertIn("2 cleared the floor, 0 failed it.", out)

    def test_each_missing_item_is_a_finding(self) -> None:
        cases = [
            ("[SBOM]", {"sbom": False}),
            ("[SBOM]", {"sbom": "yes"}),
            ("[SUPPORT] no stated", {"support_years": None}),
            ("[SUPPORT] no stated", {"support_years": True}),
            ("[VULN-POLICY]", {"vuln_policy": "yes"}),
            ("[TEST] no independent", {"test_report_date": ""}),
            ("[LOG-EXPORT]", {"log_export": 1}),
            ("[PATCH] no critical", {"patch_days": True}),
        ]
        for tag, change in cases:
            with self.subTest(tag=tag, change=change):
                code, out, _ = run(variant(**change))
                self.assertEqual(code, 1)
                self.assertIn(tag, out)

    def test_support_boundary(self) -> None:
        self.assertNotIn("[SUPPORT]", run(variant(support_years=5))[1])
        out = run(variant(support_years=4.5))[1]
        self.assertIn("[SUPPORT] 4.5 years of security updates, 5", out)

    def test_test_age_boundary(self) -> None:
        ok = run(variant(test_report_date="2027-03-02"))[1]
        self.assertNotIn("[TEST-AGE]", ok)
        late = run(variant(test_report_date="2027-03-01"))[1]
        self.assertIn("[TEST-AGE] test report 731 days old, limit 730",
                      late)

    def test_patch_boundary(self) -> None:
        self.assertNotIn("[PATCH]", run(variant(patch_days=30))[1])
        self.assertIn("[PATCH] critical patches in 31 days, limit 30",
                      run(variant(patch_days=31))[1])

    def test_failed_bid_not_compared_even_if_cheapest(self) -> None:
        tender = variant(sbom=False)
        tender["bids"][0]["price"] = 10
        code, out, _ = run(tender)
        self.assertEqual(code, 1)
        self.assertIn("Award with preference:    F1 at 1,000", out)
        self.assertIn("not compared (failed the floor)", out)

    def test_no_responsive_bid(self) -> None:
        tender = copy.deepcopy(BASE)
        for bid in tender["bids"]:
            bid["evidence"]["sbom"] = False
        code, out, _ = run(tender)
        self.assertEqual(code, 1)
        self.assertIn("Award: none; no bid cleared the assurance floor.",
                      out)


class PreferenceTests(unittest.TestCase):
    def test_preference_changes_award(self) -> None:
        out = run(BASE)[1]
        self.assertIn("evaluated: 1,100", out)
        self.assertIn("Award with preference:    L1 at 1,050", out)
        self.assertIn("Award without preference: F1 at 1,000", out)
        self.assertIn("Cost of preference: 50 (5.0% above", out)

    def test_zero_margin_costs_nothing(self) -> None:
        tender = copy.deepcopy(BASE)
        tender["rules"]["preference_margin"] = 0
        out = run(tender)[1]
        self.assertIn("Award with preference:    F1 at 1,000", out)
        self.assertIn("Cost of preference: 0 (0.0% above", out)

    def test_share_and_content_boundaries(self) -> None:
        rules = BASE["rules"]
        bid = dict(BASE["bids"][0], origin="jv")
        self.assertEqual(preference_check.eligibility(
            dict(bid, local_share=0.50), rules), [])
        self.assertEqual(preference_check.eligibility(
            dict(bid, local_share=0.49), rules),
            ["local share 49% below 50%"])
        self.assertEqual(preference_check.eligibility(
            dict(bid, local_content=0.30), rules),
            ["local content 30% not above 30%"])
        self.assertEqual(preference_check.eligibility(
            dict(bid, origin="foreign"), rules), ["foreign bidder"])

    def test_adjusted_rounds_half_up(self) -> None:
        self.assertEqual(preference_check.adjusted(1000005, 0.1), 1100006)
        self.assertEqual(preference_check.adjusted(1000, 0.15), 1150)

    def test_tie_breaks_on_price_then_id(self) -> None:
        tender = copy.deepcopy(BASE)
        tender["bids"][0].update(id="A1", price=1100)
        out = run(tender)[1]
        self.assertIn("Award with preference:    F1 at 1,000", out)
        tender["bids"][1]["price"] = 1100
        tender["rules"]["preference_margin"] = 0
        tender["bids"][0]["id"] = "Z9"
        out = run(tender)[1]
        self.assertIn("Award with preference:    F1 at 1,100", out)


class InputTests(unittest.TestCase):
    def test_bad_inputs_exit_two(self) -> None:
        def with_bid(**change: object) -> dict:
            tender = copy.deepcopy(BASE)
            tender["bids"][0].update(change)
            return tender

        def with_rule(**change: object) -> dict:
            tender = copy.deepcopy(BASE)
            tender["rules"].update(change)
            return tender

        dup = copy.deepcopy(BASE)
        dup["bids"][1]["id"] = "L1"
        cases = {
            "duplicate": dup,
            "origin": with_bid(origin="domestic"),
            "bool price": with_bid(price=True),
            "zero price": with_bid(price=0),
            "share > 1": with_bid(local_share=1.5),
            "evidence": with_bid(evidence=[]),
            "margin > 1": with_rule(preference_margin=1.5),
            "missing rule": with_rule(patch_days_max=None),
            "no bids": dict(BASE, bids=[]),
            "bad date": variant(test_report_date="March 2028"),
            "after bid": variant(test_report_date="2029-03-02"),
        }
        for name, tender in cases.items():
            with self.subTest(case=name):
                code, out, err = run(tender)
                self.assertEqual(code, 2)
                self.assertTrue(err.startswith("error: "))
                self.assertEqual(out, "")

    def test_usage_and_unreadable(self) -> None:
        err = io.StringIO()
        with redirect_stderr(err):
            self.assertEqual(preference_check.main(["x"]), 2)
            self.assertEqual(preference_check.main(
                ["x", str(HERE / "missing.json")]), 2)
        self.assertIn("usage:", err.getvalue())


if __name__ == "__main__":
    unittest.main()
