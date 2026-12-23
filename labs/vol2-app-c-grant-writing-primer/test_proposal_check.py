"""Tests for proposal_check.py (run: python3 -m unittest test_proposal_check -v)."""
from __future__ import annotations

import copy
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import proposal_check as pc

HERE = Path(__file__).resolve().parent
CASE = json.loads((HERE / "proposals_case.json").read_text(encoding="utf-8"))


def prop(data: dict, pid: str) -> dict:
    return next(p for p in data["proposals"] if p["id"] == pid)


def line(p: dict, category: str) -> dict:
    return next(x for x in p["budget"]["lines"] if x["category"] == category)


def edited(edit) -> dict:
    data = copy.deepcopy(CASE)
    edit(data)
    return data


def run_file(data) -> tuple[int, str]:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "case.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = pc.main(["proposal_check.py", str(path)])
    return code, out.getvalue() + err.getvalue()


def findings(data: dict, pid: str = "P3") -> list[str]:
    call, p = data["call"], prop(data, pid)
    found = (pc.check_budget(call, p) + pc.check_timeline(call, p)
             + pc.check_team(call, p) + pc.check_integrity(p))
    return found + pc.self_score(call, p)[3]


def move(p: dict, src: str, dst: str, amount: int) -> None:
    line(p, src)["tk"] -= amount
    line(p, dst)["tk"] += amount


class TestFixture(unittest.TestCase):
    def test_findings_and_exit(self) -> None:
        code, out = run_file(CASE)
        self.assertEqual(code, 1)
        self.assertIn("Summary: 3 proposals, 8 findings", out)
        self.assertEqual([len(findings(CASE, p)) for p in ("P1", "P2", "P3")],
                         [3, 5, 0])
        self.assertIn("self-score 76.5/100 (A 49/60, B 27.5/40)", out)
        self.assertIn("largest gaps: B1 8, A2 1, A4 1", out)
        self.assertTrue(all(len(x) <= 78 for x in out.splitlines()))

    def test_clean_fixture_exits_zero_and_pluralises(self) -> None:
        clean = edited(lambda d: d.update(proposals=[prop(d, "P3")]))
        code, out = run_file(clean)
        self.assertEqual(code, 0)
        self.assertIn("Summary: 1 proposal, 0 findings", out)
        one = edited(lambda d: d.update(proposals=[prop(d, "P1")]))
        prop(one, "P1")["research"]["data_plan"]["licence"] = "CC BY 4.0"
        prop(one, "P1")["indicators"][2]["baseline"] = 0.6
        out = run_file(one)[1]
        self.assertIn("1 finding:", out)
        self.assertIn("travel_abroad Tk 1,800,000 exceeds the cap of Tk 1,550,000", out)


class TestBudget(unittest.TestCase):
    def test_caps_are_inclusive_and_take_the_lower_limit(self) -> None:
        self.assertEqual(findings(CASE), [])  # P3 sits exactly on two caps
        over = edited(lambda d: move(prop(d, "P3"), "operations", "consultants", 1))
        self.assertIn("consultants Tk 2,400,001 exceeds the cap of Tk 2,400,000",
                      findings(over)[0])
        big = edited(lambda d: None)
        p = prop(big, "P2")
        move(p, "operations", "travel_abroad", 1)  # 5% would allow 2,250,000
        self.assertTrue(any("cap of Tk 2,000,000" in f for f in findings(big, "P2")))

    def test_totals_range_and_ineligible_lines(self) -> None:
        data = edited(lambda d: None)
        p = prop(data, "P3")
        p["budget"]["total_tk"] += 5
        self.assertIn("lines add to Tk 24,000,000, not the stated Tk 24,000,005",
                      findings(data)[0])
        low = edited(lambda d: None)
        p = prop(low, "P3")
        p["budget"]["total_tk"] = 19999999
        p["budget"]["lines"][-1]["tk"] -= 24000000 - 19999999
        self.assertTrue(any("outside Tk 20,000,000" in f for f in findings(low)))
        high = edited(lambda d: None)
        p = prop(high, "P3")
        p["budget"]["total_tk"] = 100000001
        p["budget"]["lines"][-1]["tk"] += 100000001 - 24000000
        self.assertTrue(any("to Tk 100,000,000" in f for f in findings(high)))
        car = edited(lambda d: prop(d, "P3")["budget"]["lines"].append(
            {"item": "Field jeep", "category": "motor_vehicle", "tk": 0}))
        self.assertEqual(findings(car),
                         ["[ATFOM 2.7.7(e)] line 'Field jeep' is ineligible "
                          "(motor_vehicle)"])
        bad = edited(lambda d: line(prop(d, "P3"), "works").update(category="wrks"))
        self.assertEqual(run_file(bad)[0], 2)

    def test_student_limits_and_allowance_match(self) -> None:
        data = edited(lambda d: None)
        p = prop(data, "P3")
        p["students"].append({"level": "phd", "count": 4, "months": 37,
                              "monthly_tk": 50001})
        found = findings(data)
        self.assertTrue(any("for 37 months; the maximum is 36" in f for f in found))
        self.assertTrue(any("rate Tk 50,001 a month" in f for f in found))
        self.assertTrue(any("5 phd students; the maximum is 4" in f for f in found))
        self.assertTrue(any("differ from the student plan" in f for f in found))
        ok = edited(lambda d: prop(d, "P3")["students"][1].update(count=4, months=18))
        move(prop(ok, "P3"), "operations", "student_allowance", 1080000)
        self.assertEqual(findings(ok), [])


class TestTimeline(unittest.TestCase):
    def test_duration_work_packages_and_milestones(self) -> None:
        data = edited(lambda d: prop(d, "P3").update(months=37))
        self.assertIn("37 months exceeds the 36-month maximum", findings(data)[0])
        wp = edited(lambda d: prop(d, "P3")["work_packages"][0].update(start=9))
        self.assertIn("WP1 runs from month 9 to 8", findings(wp)[0])
        ms = edited(lambda d: prop(d, "P3")["milestones"][2].update(
            objective="O4", verification="  ", month=25))
        found = findings(ms)
        self.assertEqual(len(found), 4)
        self.assertTrue(any("cites unknown objective O4" in f for f in found))
        self.assertTrue(any("month 25, outside" in f for f in found))
        self.assertTrue(any("no verification method" in f for f in found))
        self.assertTrue(any("objective O3 has no milestone" in f for f in found))

    def test_indicators_need_fields_but_not_full_coverage(self) -> None:
        self.assertEqual(findings(edited(lambda d: prop(d, "P3")["indicators"].pop())),
                         [])  # Annex 1b: not every objective needs an indicator
        data = edited(lambda d: prop(d, "P3")["indicators"][0].update(
            target=None, calculation=""))
        self.assertEqual(findings(data),
                         ["[ATFOM Annex 1b] indicator I1 has no target or "
                          "calculation"])
        self.assertEqual(prop(CASE, "P3")["indicators"][0]["baseline"], 0)


class TestTeam(unittest.TestCase):
    def test_composition_and_industry_member(self) -> None:
        data = edited(lambda d: prop(d, "P3")["team"][1].update(
            industry=False, service_years=5, other_projects_tk=0))
        self.assertIn("no industry-partner representative", findings(data)[0])
        spm = edited(lambda d: prop(d, "P3")["team"][0].update(industry=True))
        prop(spm, "P3")["team"][1]["industry"] = False
        prop(spm, "P3")["team"][1].update(service_years=9, other_projects_tk=0)
        self.assertTrue(any("representative" in f for f in findings(spm)))
        many = edited(lambda d: prop(d, "P3")["team"].extend(
            [{"id": "T4", "role": "ASPM", "industry": False, "service_years": 9,
              "other_projects_tk": 0}] * 2 + [{"id": "T5", "role": "SPM",
                                               "industry": True}]))
        found = findings(many)
        self.assertTrue(any("2 SPM(s); the call wants 1" in f for f in found))
        self.assertTrue(any("3 ASPM(s); the call wants 1 to 2" in f for f in found))

    def test_service_and_other_projects_boundaries(self) -> None:
        self.assertEqual(findings(CASE), [])  # SPM on 4 years, member on 99 lakh
        data = edited(lambda d: prop(d, "P3")["team"][0].update(service_years=3.5))
        self.assertIn("T1 (SPM) has 3.5 years of service ahead; 4 required",
                      findings(data)[0])
        member = edited(lambda d: prop(d, "P3")["team"][2].update(service_years=1))
        self.assertEqual(findings(member), [])
        rich = edited(lambda d: prop(d, "P3")["team"][2].update(
            other_projects_tk=10000000))
        self.assertIn("T3 already runs projects of Tk 10,000,000", findings(rich)[0])


class TestIntegrity(unittest.TestCase):
    def test_ethics_disclosure_and_fair_plan(self) -> None:
        data = edited(lambda d: prop(d, "P3")["research"].update(
            ethics_plan=" ", vulnerability_research=True,
            data_plan={"identifier": "", "licence": "CC0", "access": ""}))
        self.assertEqual(findings(data), [
            "[BOOK; Menlo] people's data is used but there is no ethics plan",
            "[BOOK; CERT CVD] vulnerability research but no disclosure plan",
            "[BOOK; FAIR F1] data plan names no persistent identifier",
            "[BOOK; FAIR A1.2] data plan names no access conditions"])
        quiet = edited(lambda d: prop(d, "P3")["research"].update(
            human_data=False, ethics_plan=""))
        self.assertEqual(findings(quiet), [])


class TestSelfScore(unittest.TestCase):
    def test_target_boundary_and_unscored(self) -> None:
        data = edited(lambda d: d["call"].update(self_score_target=84.5))
        self.assertEqual(findings(data), [])
        data["call"]["self_score_target"] = 84.6
        self.assertEqual(findings(data),
                         ["[BOOK] self-score 84.5 is below the team's target "
                          "of 84.6"])
        gone = edited(lambda d: [prop(d, "P3")["self_scores"].pop(k)
                                 for k in ("A3", "B7")])
        self.assertEqual(findings(gone), ["[BOOK] not self-scored: A3, B7"])
        self.assertEqual(pc.self_score(gone["call"], prop(gone, "P3"))[0], 81.5)

    def test_invalid_input_exits_two_with_a_reason(self) -> None:
        cases = (
            (lambda d: prop(d, "P3")["self_scores"].update(A5=1.5), "A5 must be"),
            (lambda d: prop(d, "P3")["self_scores"].update(Z9=1),
             "unknown rubric id 'Z9'"),
            (lambda d: prop(d, "P3")["self_scores"].update(A5=True), "A5 must be"),
            (lambda d: d["call"]["rubric"][0].update(max=3.5), "totals 100.5"),
            (lambda d: d["call"]["rubric"][1].update(id="A1"), "must be unique"),
            (lambda d: prop(d, "P3").update(months=True), "'months' has the wrong"),
            (lambda d: d["call"]["grant_tk"].update(min=100000001), "min is above"),
            (lambda d: d["proposals"].append(prop(d, "P3")), "ids must be unique"))
        for edit, reason in cases:
            code, out = run_file(edited(edit))
            self.assertEqual(code, 2, out)
            self.assertTrue(out.startswith("error: "), out)
            self.assertIn(reason, out)


class TestMerit(unittest.TestCase):
    def test_window_three_and_twenty_mark_rule(self) -> None:
        self.assertEqual(pc.merit(CASE["evaluations"][0]),
                         "Window 3: AEP mean 71 + panel mean 7 = 78 (out of 110)")
        self.assertIn("score 80", pc.merit({"id": "x", "window3": False,
                                            "aep": [70, 90]}))
        self.assertIn("EE) is needed", pc.merit({"id": "x", "window3": False,
                                                 "aep": [70, 90.5]}))

    def test_closer_pair_and_tie(self) -> None:
        ev = {"id": "x", "window3": False}
        self.assertTrue(pc.merit(dict(ev, aep=[62, 85, 71])).endswith(
            "closer pair 62 and 71, score 66.5"))
        self.assertIn("equally close", pc.merit(dict(ev, aep=[60, 82, 71])))
        self.assertIn("equally close", pc.merit(dict(ev, aep=[60, 85, 35])))
        self.assertIn("closer pair 85 and 99", pc.merit(dict(ev, aep=[60, 85, 99])))
        self.assertIn("closer pair 72 and 82, score 77",
                      pc.merit(dict(ev, aep=[60, 82, 72])))

    def test_invalid_marks_raise(self) -> None:
        bad = ({"id": "x", "window3": False, "aep": [70, 80, 75]},
               {"id": "x", "window3": False, "aep": [70]},
               {"id": "x", "window3": False, "aep": [70, True]},
               {"id": "x", "window3": True, "aep": [70, 80, 75], "panel": [11]},
               {"id": "x", "window3": True, "aep": [70, 80], "panel": [5]},
               {"id": "x", "window3": True, "aep": [70, 80, 75], "panel": []},
               {"id": "x", "window3": True, "aep": [70, 80, 75], "panel": [5] * 7})
        for ev in bad:
            with self.assertRaises(pc.ProposalError):
                pc.merit(ev)


class TestCli(unittest.TestCase):
    def test_usage_missing_file_and_bad_json(self) -> None:
        def call(*args: str) -> tuple[int, str]:
            err = io.StringIO()
            with redirect_stderr(err):
                code = pc.main(["proposal_check.py", *args])
            return code, err.getvalue()

        for args in ((), ("a.json", "b.json")):
            code, err = call(*args)
            self.assertEqual(code, 2)
            self.assertTrue(err.startswith("usage: "))
        self.assertEqual(call("/no/such.json")[0], 2)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.json"
            path.write_text("{", encoding="utf-8")
            self.assertEqual(call(str(path))[0], 2)
        self.assertEqual(run_file({"call": {}})[0], 2)


if __name__ == "__main__":
    unittest.main()
