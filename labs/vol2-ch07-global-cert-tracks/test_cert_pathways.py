"""Tests for cert_pathways.py (run: python3 -m unittest test_cert_pathways -v)."""
from __future__ import annotations

import copy
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import date
from pathlib import Path

import cert_pathways as cp

HERE = Path(__file__).resolve().parent
CASE = json.loads((HERE / "people_case.json").read_text(encoding="utf-8"))
AS_OF = date(2027, 1, 15)


def person(**overrides) -> dict:
    base = {"id": "T", "holds": [], "experience_months": 0, "degree": False,
            "plan": [], "budget_usd": 10000}
    base.update(overrides)
    return base


def run(p: dict, window: int = 180):
    return cp.assess(p, CASE["catalogue"], CASE["isc2_amf_usd"], AS_OF, window)


def run_file(data) -> tuple[int, str]:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "case.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = cp.main(["cert_pathways.py", str(path)])
    return code, out.getvalue() + err.getvalue()


class TestFixture(unittest.TestCase):
    def test_findings_per_person_and_exit(self) -> None:
        counts = [len(run(p)[3]) for p in CASE["people"]]
        self.assertEqual(counts, [4, 2, 4, 0])
        code, out = run_file(CASE)
        self.assertEqual(code, 1)
        self.assertIn("Summary: 4 people, 10 findings", out)

    def test_clean_plan_exits_0(self) -> None:
        data = copy.deepcopy(CASE)
        data["people"] = [data["people"][3]]
        self.assertEqual(run_file(data)[0], 0)


class TestCurrency(unittest.TestCase):
    def test_leap_day_expiry(self) -> None:
        self.assertEqual(cp.add_years(date(2024, 2, 29), 3), date(2027, 2, 28))

    def test_status_boundaries(self) -> None:
        cases = {"2025-01-15": "EXPIRING", "2025-01-14": "EXPIRED",
                 "2025-07-14": "EXPIRING", "2025-07-15": "ACTIVE"}
        for earned, state in cases.items():
            held = run(person(holds=[{"cert": "CKA", "earned": earned}]))[0]
            self.assertTrue(held[0].endswith(state), (earned, held))

    def test_lifetime_never_expires(self) -> None:
        held, _, _, findings = run(person(holds=[{"cert": "OSWE",
                                                  "earned": "2010-01-01"}]))
        self.assertIn("LIFETIME", held[0])
        self.assertEqual(findings, [])

    def test_retired_holding(self) -> None:
        live = run(person(holds=[{"cert": "AZ-500", "earned": "2026-06-01"}]))[3]
        self.assertTrue(any("cannot be renewed" in f for f in live))
        dead = run(person(holds=[{"cert": "AZ-500", "earned": "2025-06-01"}]))[3]
        self.assertEqual(dead, ["AZ-500 expired on 2026-06-01"])

    def test_cpe_only_checked_when_expiring(self) -> None:
        def findings(earned: str, cpe: int) -> list[str]:
            hold = {"cert": "SSCP", "earned": earned, "cpe": cpe}
            return run(person(holds=[hold]))[3]
        self.assertIn("SSCP has 59 of 60 CPE credits", findings("2024-05-01", 59))
        self.assertEqual(len(findings("2024-05-01", 60)), 1)
        self.assertEqual(findings("2025-05-01", 0), [])


class TestPlan(unittest.TestCase):
    def test_retired_plan_item_is_skipped(self) -> None:
        _, lines, cost, findings = run(person(plan=["AZ-500"]))
        self.assertEqual(cost, 0)
        self.assertEqual(lines, ["AZ-500    retired 2026-08-31"])
        self.assertEqual(len(findings), 1)
        self.assertIn("successor: SC-500", findings[0])

    def test_prerequisites(self) -> None:
        self.assertEqual(run(person(plan=["CKA", "CKS"]))[2], 890)
        blocked = run(person(plan=["CKS", "CKA"]))
        self.assertEqual(blocked[2], 445)
        self.assertIn("CKS requires CKA first", blocked[3])
        lapsed = person(holds=[{"cert": "CKA", "earned": "2020-01-01"}], plan=["CKS"])
        self.assertEqual(run(lapsed)[2], 445)

    def test_experience_and_waivers(self) -> None:
        def outcome(**kw) -> str:
            return run(person(plan=["CISSP"], **kw))[1][0]
        self.assertTrue(outcome(experience_months=60).endswith("-> CISSP"))
        self.assertTrue(outcome(experience_months=59).endswith("Associate of ISC2"))
        self.assertTrue(outcome(experience_months=48, degree=True).endswith("CISSP"))
        live = [{"cert": "SSCP", "earned": "2025-06-01"}]
        lapsed = [{"cert": "AWS-SCS", "earned": "2023-01-01"}]
        self.assertTrue(outcome(experience_months=48, holds=live).endswith("CISSP"))
        self.assertTrue(outcome(experience_months=48, holds=lapsed)
                        .endswith("Associate of ISC2"))
        self.assertTrue(outcome(experience_months=47, degree=True, holds=live)
                        .endswith("Associate of ISC2"))

    def test_isc2_fee_once(self) -> None:
        self.assertEqual(run(person(experience_months=60, plan=["CISSP"]))[2], 884)
        self.assertEqual(run(person(plan=["CISSP"]))[2], 799)
        both = run(person(experience_months=60, plan=["SSCP", "CISSP"]))
        self.assertEqual(both[2], 249 + 135 + 749)
        held = person(experience_months=60, plan=["CISSP"],
                      holds=[{"cert": "SSCP", "earned": "2025-06-01"}])
        self.assertEqual(run(held)[2], 749)

    def test_unknown_fee_and_budget(self) -> None:
        _, _, cost, findings = run(person(plan=["SC-500"]))
        self.assertEqual(cost, 0)
        self.assertEqual(len(findings), 1)
        self.assertEqual(run(person(plan=["CKA"], budget_usd=445))[3], [])
        self.assertEqual(len(run(person(plan=["CKA"], budget_usd=444))[3]), 1)


class TestInvalid(unittest.TestCase):
    def test_invalid_inputs_exit_2(self) -> None:
        def broken(edit) -> dict:
            data = copy.deepcopy(CASE)
            edit(data)
            return data
        p0 = lambda d: d["people"][0]  # noqa: E731
        cases = [
            lambda d: p0(d)["holds"].append({"cert": "XYZ", "earned": "2026-01-01"}),
            lambda d: p0(d)["plan"].append("XYZ"),
            lambda d: p0(d)["holds"].append({"cert": "CKA", "earned": "2026-13-01"}),
            lambda d: p0(d)["holds"].append({"cert": "CKA", "earned": "2027-02-01"}),
            lambda d: p0(d)["holds"].append({"cert": "OSCP+", "earned": "2024-06-01"}),
            lambda d: d["catalogue"]["CKA"].update(exam_usd=-1),
            lambda d: d["catalogue"]["CKA"].update(exam_usd=True),
            lambda d: d["catalogue"]["CKA"].update(valid_years=0),
            lambda d: d["catalogue"]["CKS"].update(requires=["CKX"]),
            lambda d: p0(d).pop("budget_usd"),
            lambda d: p0(d).update(degree="yes"),
            lambda d: d.update(warning_days=-1),
            lambda d: d.update(people=[]),
            lambda d: d.update(as_of="15/01/2027"),
        ]
        for i, edit in enumerate(cases):
            self.assertEqual(run_file(broken(edit))[0], 2, i)
        self.assertEqual(run_file([CASE])[0], 2)

    def test_unreadable_files_and_usage(self) -> None:
        err = io.StringIO()
        with redirect_stderr(err):
            self.assertEqual(cp.main(["cert_pathways.py"]), 2)
            self.assertEqual(cp.main(["cert_pathways.py", "/nonexistent.json"]), 2)
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.json"
            bad.write_text("{not json", encoding="utf-8")
            with redirect_stderr(err):
                self.assertEqual(cp.main(["cert_pathways.py", str(bad)]), 2)


if __name__ == "__main__":
    unittest.main()
