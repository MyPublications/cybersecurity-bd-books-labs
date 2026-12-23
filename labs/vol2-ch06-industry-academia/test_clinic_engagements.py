"""Unit tests for clinic_engagements.py (standard library only)."""
from __future__ import annotations

import copy
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import clinic_engagements as ce

HERE = Path(__file__).resolve().parent
PLAN = json.loads((HERE / "clinic_plan.json").read_text(encoding="utf-8"))


def reasons(plan: dict) -> dict[str, list[str]]:
    results, _, _ = ce.evaluate(plan)
    return {r["id"]: r["reasons"] for r in results}


def run_main(plan: object) -> tuple[int, str, str]:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "plan.json"
        path.write_text(json.dumps(plan), encoding="utf-8")
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = ce.main(["clinic_engagements.py", str(path)])
    return code, out.getvalue(), err.getvalue()


class FixtureTests(unittest.TestCase):
    def test_verdicts(self) -> None:
        got = reasons(copy.deepcopy(PLAN))
        self.assertEqual(got["E1"], [])
        self.assertEqual(got["E4"], [])
        self.assertEqual(got["E2"], [
            "student ST-04 has no pseudonym for a high-risk client",
            "supervisor SUP-2 would oversee 5 students (limit 4)"])
        self.assertEqual(got["E3"], [
            "authorisation 2027-01-15..2027-02-28 does not cover 2027-02-14..2027-03-31",
            "report due 45 days after start (limit 30)"])
        self.assertEqual(got["E5"], [
            "no signed MoU with the client",
            "student ST-06 has 12 of 24 training hours",
            "supervisor SUP-2 would oversee 5 students (limit 4)",
            "findings would not be kept in approved storage"])

    def test_supervisor_load_counts_unique_students(self) -> None:
        _, load, limit = ce.evaluate(copy.deepcopy(PLAN))
        self.assertEqual(load, {"SUP-1": 3, "SUP-2": 5})  # ST-01, ST-02 counted once
        self.assertEqual(limit, 4)


class RuleTests(unittest.TestCase):
    def setUp(self) -> None:
        self.plan = copy.deepcopy(PLAN)
        self.e1 = self.plan["engagements"][0]

    def test_testing_needs_signed_authorisation(self) -> None:
        del self.e1["authorisation"]
        self.assertIn("technical testing without signed authorisation",
                      reasons(self.plan)["E1"])
        self.e1["authorisation"] = {"signed": False}
        self.assertIn("technical testing without signed authorisation",
                      reasons(self.plan)["E1"])

    def test_awareness_needs_no_authorisation(self) -> None:
        self.assertNotIn("authorisation", self.plan["engagements"][3])
        self.assertEqual(reasons(self.plan)["E4"], [])

    def test_empty_scope_is_held(self) -> None:
        self.e1["authorisation"]["scope"] = []
        self.assertIn("authorisation names no targets", reasons(self.plan)["E1"])

    def test_authorisation_window_boundaries(self) -> None:
        auth = self.e1["authorisation"]
        auth["valid_from"], auth["valid_to"] = "2027-02-07", "2027-03-04"  # exact fit
        self.assertEqual(reasons(self.plan)["E1"], [])
        auth["valid_from"] = "2027-02-08"                                  # starts a day late
        self.assertEqual(len(reasons(self.plan)["E1"]), 1)
        auth["valid_from"], auth["valid_to"] = "2027-02-07", "2027-03-03"  # ends a day early
        self.assertEqual(len(reasons(self.plan)["E1"]), 1)

    def test_training_and_report_limits_are_inclusive(self) -> None:
        self.plan["policy"]["min_training_hours"] = 26       # ST-02 has exactly 26
        self.assertEqual(reasons(self.plan)["E4"], [])
        self.plan["policy"]["max_report_days"] = 25          # E1 spans 25 days
        self.assertNotIn("report due", " ".join(reasons(self.plan)["E1"]))
        self.plan["policy"]["max_report_days"] = 24
        self.assertIn("report due 25 days after start (limit 24)", reasons(self.plan)["E1"])

    def test_supervisor_limit_is_inclusive(self) -> None:
        self.plan["policy"]["max_students_per_supervisor"] = 5
        self.assertFalse(any("supervisor" in r for r in reasons(self.plan)["E2"]))


class MainTests(unittest.TestCase):
    def test_fixture_exit_and_summary(self) -> None:
        code, out, err = run_main(PLAN)
        self.assertEqual((code, err), (1, ""))
        self.assertIn("Supervisor load: SUP-1 3/4, SUP-2 5/4", out)
        self.assertTrue(out.rstrip().endswith("Summary: 2 GO, 3 HOLD"))

    def test_all_go_exits_0(self) -> None:
        plan = copy.deepcopy(PLAN)
        plan["engagements"] = [plan["engagements"][0], plan["engagements"][3]]
        code, out, _ = run_main(plan)
        self.assertEqual(code, 0, out)
        self.assertIn("Summary: 2 GO, 0 HOLD", out)

    def test_invalid_plans_exit_2(self) -> None:
        def variant(change) -> dict:
            plan = copy.deepcopy(PLAN)
            change(plan)
            return plan
        e = lambda plan, i=0: plan["engagements"][i]  # noqa: E731
        bad = [
            variant(lambda p: e(p).update(activities=["phishing_simulation"])),
            variant(lambda p: e(p).update(activities=[])),
            variant(lambda p: e(p).update(risk="medium")),
            variant(lambda p: e(p).update(supervisor="SUP-9")),
            variant(lambda p: e(p).update(start="7 Feb 2027")),
            variant(lambda p: e(p).update(report_due="2027-02-01")),
            variant(lambda p: e(p).update(mou_signed="yes")),
            variant(lambda p: e(p)["authorisation"].update(scope=["not-an-ip"])),
            variant(lambda p: e(p)["authorisation"].update(scope=[3232235521])),
            variant(lambda p: e(p)["students"][0].update(training_hours=True)),
            variant(lambda p: p.update(supervisors=["SUP-1", "SUP-1"])),
            variant(lambda p: p["policy"].update(max_report_days=0)),
            variant(lambda p: p.update(engagements=[])),
            [PLAN],
        ]
        for plan in bad:
            code, out, err = run_main(plan)
            self.assertEqual(code, 2, err)
            self.assertEqual(out, "")
            self.assertTrue(err.startswith("error: "), err)

    def test_unreadable_files_and_usage(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            broken = Path(tmp) / "broken.json"
            broken.write_text("{", encoding="utf-8")
            for argv in (["x", str(broken)], ["x", str(Path(tmp) / "absent.json")], ["x"]):
                with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                    self.assertEqual(ce.main(argv), 2)


if __name__ == "__main__":
    unittest.main()
