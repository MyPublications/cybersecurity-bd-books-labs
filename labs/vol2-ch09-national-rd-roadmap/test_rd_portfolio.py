"""Tests for rd_portfolio.py (run: python3 -m unittest test_rd_portfolio -v)."""
from __future__ import annotations

import copy
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import rd_portfolio as rp

HERE = Path(__file__).resolve().parent
CASE = json.loads((HERE / "round_case.json").read_text(encoding="utf-8"))


def kpi(**kw) -> dict:
    base = {"name": "k", "baseline": 0, "target": 1, "source": "s"}
    base.update(kw)
    return base


def project(pid="X", cost=100, score=80, **kw) -> dict:
    base = {"id": pid, "title": pid, "priority": "A", "type": "applied",
            "trl_start": 2, "trl_end": 4, "cost": cost, "score": score,
            "institution": f"Inst {pid}", "partner": None, "kpis": [kpi()]}
    base.update(kw)
    return base


def round_of(projects, **policy) -> dict:
    pol = {"budget": 1000, "min_score": 60, "max_institution_share": 1.0,
           "partner_from_trl": 7,
           "type_mix": {"basic": [0, 1], "applied": [0, 1],
                        "experimental": [0, 1]}}
    pol.update(policy)
    return {"round": "t", "policy": pol,
            "priorities": [{"id": "A", "min_share": 0}], "projects": projects}


def findings(data) -> list[str]:
    return rp.check(*rp.load(data))[1]


def run_file(data) -> tuple[int, str]:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "case.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = rp.main(["rd_portfolio.py", str(path)])
    return code, out.getvalue() + err.getvalue()


class TestFixture(unittest.TestCase):
    def test_selection_and_findings(self) -> None:
        rules, projects = rp.load(copy.deepcopy(CASE))
        funded, unfunded, below = rp.select(rules, projects)
        self.assertEqual([p["id"] for p in funded], ["R1", "R2", "R4", "R5", "R3"])
        self.assertEqual([(p["id"], left) for p, left in unfunded],
                         [("R8", 130), ("R6", 130)])
        self.assertEqual([p["id"] for p in below], ["R7"])
        self.assertEqual(len(findings(copy.deepcopy(CASE))), 5)
        code, out = run_file(CASE)
        self.assertEqual(code, 1)
        self.assertIn("findings: 5", out)

    def test_clean_round_exits_0(self) -> None:
        self.assertEqual(run_file(round_of([project()]))[0], 0)


class TestSelection(unittest.TestCase):
    def test_ties_break_on_cost_then_id(self) -> None:
        data = round_of([project("B", 300), project("A", 300), project("C", 200)])
        funded = rp.select(*rp.load(data))[0]
        self.assertEqual([p["id"] for p in funded], ["C", "A", "B"])

    def test_remaining_is_recorded_when_skipped(self) -> None:
        data = round_of([project("BIG", 900, 90), project("MID", 500, 80),
                         project("SMALL", 50, 70)])
        rules, projects = rp.load(data)
        funded, unfunded, _ = rp.select(rules, projects)
        self.assertEqual([p["id"] for p in funded], ["BIG", "SMALL"])
        self.assertEqual([(p["id"], left) for p, left in unfunded], [("MID", 100)])
        lines = rp.check(rules, projects)[0]
        self.assertIn("  MID   80   500  did not fit (remaining 100)", lines)

    def test_exact_fit_is_funded(self) -> None:
        data = round_of([project("P", 900, 90), project("Q", 100, 80)])
        funded = rp.select(*rp.load(data))[0]
        self.assertEqual([p["id"] for p in funded], ["P", "Q"])

    def test_min_score_is_inclusive(self) -> None:
        data = round_of([project("EDGE", score=60), project("LOW", score=59)])
        rules, projects = rp.load(data)
        funded, _, below = rp.select(rules, projects)
        self.assertEqual([p["id"] for p in funded], ["EDGE"])
        self.assertEqual([p["id"] for p in below], ["LOW"])


class TestPortfolioRules(unittest.TestCase):
    def test_priority_minimum_inclusive(self) -> None:
        data = round_of([project(cost=200)])
        data["priorities"][0]["min_share"] = 0.2
        self.assertEqual(findings(data), [])
        data["priorities"][0]["min_share"] = 0.21
        self.assertIn("priority A gets 20.0% of the budget, below its minimum "
                      "of 21%", findings(data))

    def test_type_mix_bounds_inclusive(self) -> None:
        data = round_of([project("P", 300), project("Q", 100, type="basic")],
                        type_mix={"basic": [0.25, 0.4], "applied": [0, 0.75],
                                  "experimental": [0, 1]})
        self.assertEqual(findings(data), [])
        data["policy"]["type_mix"]["basic"] = [0.26, 0.4]
        self.assertIn("basic share 25.0% is outside 26%-40%", findings(data))
        data["policy"]["type_mix"]["basic"] = [0, 0.4]
        data["policy"]["type_mix"]["applied"] = [0, 0.74]
        self.assertIn("applied share 75.0% is outside 0%-74%", findings(data))

    def test_institution_cap(self) -> None:
        data = round_of([project("P", 200, institution="U"),
                         project("Q", 200, institution="V")],
                        max_institution_share=0.5)
        self.assertEqual(findings(data), [])
        data["policy"]["max_institution_share"] = 0.49
        self.assertEqual(len([f for f in findings(data) if "holds" in f]), 2)

    def test_partner_rule(self) -> None:
        self.assertEqual(findings(round_of([project(trl_end=6)])), [])
        msg = "X ends at TRL 7 but names no deployment partner"
        self.assertIn(msg, findings(round_of([project(trl_end=7)])))
        self.assertEqual(findings(round_of([project(trl_end=7, partner="P")])), [])
        self.assertIn("X ends at TRL 6 but names no deployment partner",
                      findings(round_of([project(trl_end=6)], partner_from_trl=6)))

    def test_indicator_fields(self) -> None:
        bad = [kpi(name="a", baseline=None), kpi(name="b", source=""),
               kpi(name="c", target=None, source=None), kpi(name="d")]
        got = findings(round_of([project(kpis=bad)]))
        self.assertEqual(got, ["X indicator 'a' has no baseline",
                               "X indicator 'b' has no source",
                               "X indicator 'c' has no target or source"])

    def test_nothing_funded_does_not_crash(self) -> None:
        data = round_of([project(score=10)],
                        type_mix={"basic": [0.1, 1], "applied": [0, 1],
                                  "experimental": [0, 1]})
        self.assertIn("basic share 0.0% is outside 10%-100%", findings(data))


class TestInvalid(unittest.TestCase):
    def test_invalid_inputs_exit_2(self) -> None:
        def broken(edit) -> dict:
            data = copy.deepcopy(CASE)
            edit(data)
            return data
        p0 = lambda d: d["projects"][0]  # noqa: E731
        cases = [
            lambda d: d["policy"].update(budget=0),
            lambda d: d["policy"].update(max_institution_share=1.5),
            lambda d: d["policy"]["type_mix"].update(basic=[0.5, 0.1]),
            lambda d: d["policy"]["type_mix"].update(basic=[0.1]),
            lambda d: d["policy"]["type_mix"].update(basic=[True, 0.4]),
            lambda d: p0(d).update(priority="NOPE"),
            lambda d: p0(d).update(type="development"),
            lambda d: p0(d).update(trl_start=5, trl_end=4),
            lambda d: p0(d).update(trl_end=10),
            lambda d: p0(d).update(cost=0),
            lambda d: p0(d).update(score=True),
            lambda d: p0(d).update(partner=7),
            lambda d: p0(d).update(kpis=[{"baseline": 0}]),
            lambda d: d["projects"].append(copy.deepcopy(d["projects"][0])),
            lambda d: d.update(projects=[]),
            lambda d: d.update(priorities=[]),
        ]
        for i, edit in enumerate(cases):
            self.assertEqual(run_file(broken(edit))[0], 2, i)
        self.assertEqual(run_file([CASE])[0], 2)

    def test_unreadable_files_and_usage(self) -> None:
        err = io.StringIO()
        with redirect_stderr(err):
            self.assertEqual(rp.main(["rd_portfolio.py"]), 2)
            self.assertEqual(rp.main(["rd_portfolio.py", "/nonexistent.json"]), 2)
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.json"
            bad.write_text("{not json", encoding="utf-8")
            with redirect_stderr(err):
                self.assertEqual(rp.main(["rd_portfolio.py", str(bad)]), 2)


if __name__ == "__main__":
    unittest.main()
