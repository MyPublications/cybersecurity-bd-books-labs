"""Tests for syllabus_check.py (run: python3 -m unittest test_syllabus_check -v)."""
from __future__ import annotations

import copy
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import syllabus_check as sc

HERE = Path(__file__).resolve().parent
CASE = json.loads((HERE / "syllabi_case.json").read_text(encoding="utf-8"))


def course(**kw) -> dict:
    base = {"code": "T-1", "title": "Test", "framework": "BNQF",
            "semester_weeks": 14, "lecture_credits": 1, "lab_credits": 0,
            "offensive": False, "isolated_range": False,
            "rules_of_engagement": False,
            "clos": [{"id": "CLO1", "po": "h", "text": "t"}],
            "schedule": [{"weeks": [1, 14], "lecture_hours": 1, "lab_hours": 0,
                          "clos": ["CLO1"]}],
            "assessments": [{"name": "A", "weight": 100, "clos": ["CLO1"]}]}
    base.update(kw)
    return base


def check(c: dict) -> tuple[list[str], list[str]]:
    return sc.check_course(c, CASE)


def run_file(data) -> tuple[int, str]:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "case.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = sc.main(["syllabus_check.py", str(path)])
    return code, out.getvalue() + err.getvalue()


class TestFixture(unittest.TestCase):
    def test_findings_per_course_and_exit(self) -> None:
        counts = [len(check(c)[1]) for c in CASE["courses"]]
        self.assertEqual(counts, [2, 4, 0])
        code, out = run_file(CASE)
        self.assertEqual(code, 1)
        self.assertIn("Summary: 3 courses, 6 findings", out)

    def test_clean_file_exits_0(self) -> None:
        data = copy.deepcopy(CASE)
        data["courses"] = [data["courses"][2]]
        code, out = run_file(data)
        self.assertEqual(code, 0)
        self.assertIn("Summary: 1 course, 0 findings", out)
        data["courses"][0]["assessments"][0]["weight"] = 39
        code, out = run_file(data)
        self.assertEqual(code, 1)
        self.assertIn("Summary: 1 course, 1 finding\n", out)


class TestHours(unittest.TestCase):
    def test_bnqf_lecture_hours_inclusive(self) -> None:
        self.assertEqual(check(course())[1], [])
        short = course(schedule=[{"weeks": [1, 13], "lecture_hours": 1,
                                  "lab_hours": 0, "clos": ["CLO1"]}])
        self.assertIn("lecture hours 13 are below the 14 required by BNQF",
                      check(short)[1])

    def test_baete_lab_rate(self) -> None:
        c = course(framework="BAETE", lecture_credits=0, lab_credits=1,
                   schedule=[{"weeks": [1, 10], "lecture_hours": 0,
                              "lab_hours": 2.5, "clos": ["CLO1"]}])
        self.assertEqual(check(c)[1], [])
        c["lab_credits"] = 1.5
        self.assertIn("lab hours 25 are below the 37.5 required by BAETE",
                      check(c)[1])

    def test_lines_report_hours(self) -> None:
        lines = check(course())[0]
        self.assertEqual(lines[0], "lecture   14.0 h scheduled,  14.0 h required")


class TestWeeks(unittest.TestCase):
    def test_overlap_and_outside(self) -> None:
        c = course(schedule=[{"weeks": [1, 14], "lecture_hours": 1,
                              "lab_hours": 0, "clos": ["CLO1"]},
                             {"weeks": [14, 15], "lecture_hours": 0,
                              "lab_hours": 0, "clos": []}])
        got = check(c)[1]
        self.assertIn("week 14 is scheduled twice", got)
        self.assertIn("week 15 is outside the 14-week semester", got)
        c["schedule"][1]["weeks"] = [0, 0]
        self.assertIn("week 0 is outside the 14-week semester", check(c)[1])


class TestOutcomes(unittest.TestCase):
    def test_weights_must_total_100(self) -> None:
        c = course(assessments=[{"name": "A", "weight": 99, "clos": ["CLO1"]}])
        self.assertIn("assessment weights total 99, not 100", check(c)[1])
        c["assessments"][0]["weight"] = 110
        self.assertIn("assessment weights total 110, not 100", check(c)[1])

    def test_untaught_and_unassessed(self) -> None:
        c = course(clos=[{"id": "CLO1", "po": "h", "text": "t"},
                         {"id": "CLO2", "po": "a", "text": "u"}])
        got = check(c)[1]
        self.assertIn("CLO2 is never taught", got)
        self.assertIn("CLO2 is never assessed", got)
        self.assertNotIn("CLO1 is never taught", got)

    def test_unknown_lab(self) -> None:
        c = course()
        c["schedule"][0]["lab"] = "vol2-ch08-research-trends-bd"
        self.assertEqual(check(c)[1], [])
        c["schedule"][0]["lab"] = "vol9-nowhere"
        self.assertIn("lab 'vol9-nowhere' is not in the known lab list",
                      check(c)[1])


class TestOffensive(unittest.TestCase):
    def test_safeguards(self) -> None:
        ok = course(offensive=True, isolated_range=True, rules_of_engagement=True)
        self.assertEqual(check(ok)[1], [])
        bad = course(offensive=True, clos=[{"id": "CLO1", "po": "e", "text": "t"}])
        got = check(bad)[1]
        self.assertIn("offensive course without an isolated range", got)
        self.assertIn("offensive course without written rules of engagement", got)
        self.assertIn("offensive course has no CLO mapped to PO (h)", got)
        self.assertEqual(check(course(clos=[{"id": "CLO1", "po": "e",
                                             "text": "t"}]))[1], [])


class TestInvalid(unittest.TestCase):
    def test_invalid_inputs_exit_2(self) -> None:
        def broken(edit) -> dict:
            data = copy.deepcopy(CASE)
            edit(data)
            return data
        c0 = lambda d: d["courses"][0]  # noqa: E731
        cases = [
            lambda d: c0(d).update(framework="ABET"),
            lambda d: c0(d)["clos"][0].update(po="z"),
            lambda d: c0(d)["schedule"][0].update(weeks=[3, 2]),
            lambda d: c0(d)["schedule"][0].update(weeks=[1]),
            lambda d: c0(d)["schedule"][0].update(weeks=[1, True]),
            lambda d: c0(d)["schedule"][0].update(clos=["CLO9"]),
            lambda d: c0(d)["schedule"][0].update(lecture_hours=-1),
            lambda d: c0(d)["assessments"][0].update(clos=["CLO9"]),
            lambda d: c0(d).update(lab_credits="1.5"),
            lambda d: c0(d).update(lab_credits=True),
            lambda d: c0(d).update(offensive="no"),
            lambda d: c0(d).update(semester_weeks=14.0),
            lambda d: d.update(courses=[]),
        ]
        for i, edit in enumerate(cases):
            self.assertEqual(run_file(broken(edit))[0], 2, i)
        code, out = run_file([CASE])
        self.assertEqual(code, 2)
        self.assertIn("top level must be a JSON object", out)

    def test_unreadable_files_and_usage(self) -> None:
        err = io.StringIO()
        with redirect_stderr(err):
            self.assertEqual(sc.main(["syllabus_check.py"]), 2)
            self.assertEqual(sc.main(["syllabus_check.py",
                                      str(HERE / "syllabi_case.json"), "x"]), 2)
            self.assertEqual(sc.main(["syllabus_check.py", "/nonexistent.json"]), 2)
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.json"
            bad.write_text("{not json", encoding="utf-8")
            with redirect_stderr(err):
                self.assertEqual(sc.main(["syllabus_check.py", str(bad)]), 2)


if __name__ == "__main__":
    unittest.main()
