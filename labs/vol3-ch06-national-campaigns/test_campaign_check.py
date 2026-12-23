"""Tests for campaign_check.py (Lab 6.1). Standard library only."""
from __future__ import annotations

import contextlib
import copy
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import campaign_check as cc  # noqa: E402

SAMPLE = json.loads((HERE / "campaign.json").read_text(encoding="utf-8"))


def run(data: dict) -> tuple[int, str, str]:
    """Write data to a temp file, run main, return code and streams."""
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "c.json")
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(err):
            code = cc.main(["campaign_check.py", path])
    return code, out.getvalue(), err.getvalue()


def tags(text: str) -> list[str]:
    """Return the finding tags in printed order."""
    return [line.split("]")[0].split("[")[1]
            for line in text.splitlines() if line.startswith("  [")]


def survey(p1: float, p2: float, n: int = 1000,
           higher: bool = True) -> dict:
    """Build a clean one-objective campaign with one survey outcome."""
    return {
        "campaign": "Test", "start": "2029-01-01", "end": "2029-12-31",
        "rules": {"z": 1.96, "design_effect": 1.0, "min_cell": 10},
        "objectives": [{"id": "O1", "name": "One"}],
        "indicators": [{
            "id": "S1", "objective": "O1", "kind": "outcome",
            "source": "survey", "name": "Share", "higher_is_better": higher,
            "baseline": {"date": "2028-12-01", "p": p1, "n": n},
            "latest": {"date": "2029-12-01", "p": p2, "n": n}}]}


class SampleTests(unittest.TestCase):
    def test_sample_findings_and_exit(self) -> None:
        code, out, err = run(SAMPLE)
        self.assertEqual(code, 1)
        self.assertEqual(err, "")
        self.assertEqual(tags(out), [
            "UNPAIRED", "OUTPUT-ONLY", "NOISE", "NO-BASELINE",
            "SMALL-CELL", "SMALL-CELL"])
        self.assertIn("4 objectives, 3 with an outcome indicator; "
                      "6 findings.", out)

    def test_sample_survey_lines(self) -> None:
        _, out, _ = run(SAMPLE)
        self.assertIn("41.0% -> 47.0%, change +6.0 pts, margin 4.9: "
                      "IMPROVED", out)
        self.assertIn("30.0% -> 34.0%, change +4.0 pts, margin 9.1: "
                      "NO CLEAR CHANGE", out)
        self.assertIn("now 25.0%, baseline too late", out)

    def test_output_width(self) -> None:
        _, out, _ = run(SAMPLE)
        for line in out.splitlines():
            self.assertLessEqual(len(line), 78, line)


class MarginTests(unittest.TestCase):
    def test_margin_formula(self) -> None:
        base = {"p": 0.41, "n": 1200}
        last = {"p": 0.47, "n": 1200}
        expected = 1.96 * (1.5 * (0.41 * 0.59 / 1200
                                  + 0.47 * 0.53 / 1200)) ** 0.5
        self.assertAlmostEqual(cc.margin(base, last, 1.96, 1.5),
                               expected, places=12)

    def test_change_equal_to_margin_is_noise(self) -> None:
        code, out, _ = run(survey(0.0, 0.0))
        self.assertIn("margin 0.0: NO CLEAR CHANGE", out)
        self.assertEqual(code, 1)

    def test_lower_is_better(self) -> None:
        _, out, _ = run(survey(0.20, 0.10, higher=False))
        self.assertIn(": IMPROVED", out)
        code, out, _ = run(survey(0.10, 0.20, higher=False))
        self.assertIn(": WORSE", out)
        self.assertEqual(code, 0)

    def test_clean_campaign_exits_zero(self) -> None:
        code, out, _ = run(survey(0.30, 0.40))
        self.assertEqual(code, 0)
        self.assertIn("1 objectives, 1 with an outcome indicator; "
                      "0 findings.", out)


class FindingTests(unittest.TestCase):
    def test_missing_baseline(self) -> None:
        data = survey(0.3, 0.4)
        del data["indicators"][0]["baseline"]
        code, out, _ = run(data)
        self.assertEqual((code, tags(out)), (1, ["NO-BASELINE"]))
        self.assertIn("now 40.0%, no baseline", out)

    def test_baseline_on_start_date_is_late(self) -> None:
        data = survey(0.3, 0.4)
        data["indicators"][0]["baseline"]["date"] = "2029-01-01"
        self.assertEqual(tags(run(data)[1]), ["NO-BASELINE"])
        data["indicators"][0]["baseline"]["date"] = "2028-12-31"
        self.assertEqual(tags(run(data)[1]), [])

    def test_unpaired_only_without_survey(self) -> None:
        data = survey(0.3, 0.4)
        data["indicators"].append({
            "id": "R1", "objective": "O1", "kind": "outcome",
            "source": "reports", "name": "Reports", "value": 5})
        self.assertEqual(tags(run(data)[1]), [])
        del data["indicators"][0]
        self.assertEqual(tags(run(data)[1]), ["UNPAIRED"])

    def test_output_only(self) -> None:
        data = survey(0.3, 0.4)
        data["indicators"][0] = {"id": "A1", "objective": "O1",
                                 "kind": "output", "name": "Reach",
                                 "value": 7}
        self.assertEqual(tags(run(data)[1]), ["OUTPUT-ONLY"])


class PublishTests(unittest.TestCase):
    def table(self, counts: list[int], total: int) -> dict:
        data = survey(0.3, 0.4)
        data["indicators"].append({
            "id": "R1", "objective": "O1", "kind": "outcome",
            "source": "reports", "name": "Reports", "value": total})
        data["published"] = {"indicator": "R1", "cells": [
            {"area": f"A{i}", "count": c} for i, c in enumerate(counts)]}
        return data

    def test_cell_at_minimum_is_shown(self) -> None:
        code, out, _ = run(self.table([10, 20], 30))
        self.assertEqual((code, tags(out)), (0, []))
        self.assertIn("A0                 10", out)

    def test_small_cells_suppressed(self) -> None:
        code, out, _ = run(self.table([9, 3, 20], 32))
        self.assertEqual((code, tags(out)),
                         (1, ["SMALL-CELL", "SMALL-CELL"]))
        self.assertIn("A0                <10", out)
        self.assertNotIn(" 9\n", out)

    def test_single_hidden_cell_is_derivable(self) -> None:
        _, out, _ = run(self.table([9, 20], 29))
        self.assertEqual(tags(out), ["SMALL-CELL", "DERIVABLE"])
        self.assertIn("A0 = total 29 minus the other cells", out)
        _, out, _ = run(self.table([9, 20], 40))
        self.assertEqual(tags(out), ["SMALL-CELL"])


class InputTests(unittest.TestCase):
    def assert_error(self, data: dict) -> None:
        code, out, err = run(data)
        self.assertEqual((code, out), (2, ""))
        self.assertTrue(err.startswith("error: "), err)

    def test_bad_inputs(self) -> None:
        def ind(data: dict) -> dict:
            return data["indicators"][0]

        cases = [
            lambda d: d.pop("rules"),
            lambda d: d.update(end="2029-01-01"),
            lambda d: d.update(start="2029/01/01"),
            lambda d: d["rules"].update(z=0.4),
            lambda d: d["rules"].update(z=True),
            lambda d: d["rules"].update(design_effect=0.9),
            lambda d: d["rules"].update(min_cell=0),
            lambda d: d["rules"].update(min_cell=True),
            lambda d: d.update(objectives=[], indicators=[]),
            lambda d: d["objectives"].append({"id": "O1", "name": "x"}),
            lambda d: ind(d).update(objective="O9"),
            lambda d: ind(d).update(kind="impact", value=5),
            lambda d: ind(d).update(source="poll"),
            lambda d: ind(d).update(name=""),
            lambda d: ind(d).update(higher_is_better="yes"),
            lambda d: ind(d)["latest"].update(p=1.2),
            lambda d: ind(d)["latest"].update(n=0),
            lambda d: ind(d)["baseline"].update(n=True),
            lambda d: ind(d)["baseline"].update(date="2030-01-01"),
            lambda d: d["indicators"].append(copy.deepcopy(ind(d))),
            lambda d: d.update(published={"indicator": "S9",
                                          "cells": [{"area": "A",
                                                     "count": 1}]}),
            lambda d: d.update(published={"indicator": "S1",
                                          "cells": [{"area": "A",
                                                     "count": 1}]}),
        ]
        for number, change in enumerate(cases):
            with self.subTest(case=number):
                data = survey(0.3, 0.4)
                change(data)
                self.assert_error(data)

    def test_bad_published_cells(self) -> None:
        data = PublishTests.table(PublishTests(), [9, 20], 29)
        data["published"]["cells"][0]["count"] = -1
        self.assert_error(data)
        data["published"]["cells"] = []
        self.assert_error(data)
        data["published"]["cells"] = [{"area": "", "count": 2}]
        self.assert_error(data)

    def test_usage_and_unreadable_file(self) -> None:
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(cc.main(["campaign_check.py"]), 2)
            self.assertEqual(cc.main(["x", str(HERE / "missing.json")]),
                             2)
        self.assertIn("usage:", err.getvalue())


if __name__ == "__main__":
    unittest.main()
