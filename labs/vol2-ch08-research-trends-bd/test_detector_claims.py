"""Tests for detector_claims.py (run: python3 -m unittest test_detector_claims -v)."""
from __future__ import annotations

import copy
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import detector_claims as dc

HERE = Path(__file__).resolve().parent
CASE = json.loads((HERE / "studies_case.json").read_text(encoding="utf-8"))
POLICY = dict(CASE["policy"])


def study(tp=90, fp=10, fn=10, tn=890, **kw) -> dict:
    n = tp + fp + fn + tn
    base = {"id": "T", "matrix": {"tp": tp, "fp": fp, "fn": fn, "tn": tn},
            "reported": {"accuracy": (tp + tn) / n,
                         "precision": tp / (tp + fp) if tp + fp else 0.0,
                         "recall": tp / (tp + fn)},
            "split": "temporal", "time_ordered": True, "test_duplicates": 0}
    base.update(kw)
    return base


def run(s: dict, prevalences=(0.1, 0.01), **policy):
    return dc.check(s, {**POLICY, **policy}, list(prevalences))


def run_file(data) -> tuple[int, str]:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "case.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = dc.main(["detector_claims.py", str(path)])
    return code, out.getvalue() + err.getvalue()


class TestFixture(unittest.TestCase):
    def test_findings_per_study_and_exit(self) -> None:
        counts = [len(run(s, CASE["deployment_prevalence"])[1])
                  for s in CASE["studies"]]
        self.assertEqual(counts, [3, 2, 3, 0])
        code, out = run_file(CASE)
        self.assertEqual(code, 1)
        self.assertIn("Summary: 4 studies, 8 findings", out)

    def test_clean_file_exits_0(self) -> None:
        data = copy.deepcopy(CASE)
        data["studies"] = [data["studies"][3]]
        self.assertEqual(run_file(data)[0], 0)


class TestArithmetic(unittest.TestCase):
    def test_ppv_formula(self) -> None:
        self.assertAlmostEqual(dc.ppv(0.97, 0.01, 0.01), 0.0097 / 0.0196, places=12)
        self.assertAlmostEqual(dc.ppv(0.5, 0.5, 0.5), 0.5)

    def test_small_prevalence_is_not_rounded_to_zero(self) -> None:
        self.assertEqual(dc.pct(0.001), "0.1%")
        self.assertEqual(dc.pct(0.1), "10%")
        lines, findings = run(study(), prevalences=(0.001,))
        self.assertIn("at prevalence 0.1%:", lines[-1])
        self.assertIn("at prevalence 0.1% only", findings[-1])

    def test_wilson_interval(self) -> None:
        low, high = dc.wilson(18, 20, 1.96)
        self.assertAlmostEqual(low, 0.6990, places=3)
        self.assertAlmostEqual(high, 0.9721, places=3)
        self.assertEqual(dc.wilson(0, 100, 1.96)[0], 0.0)
        self.assertAlmostEqual(dc.wilson(0, 100, 1.96)[1], 0.0370, places=3)

    def test_reported_mismatch_and_tolerance(self) -> None:
        s = study()
        s["reported"]["accuracy"] += 0.0049
        self.assertFalse(any("reported" in f for f in run(s)[1]))
        s["reported"]["accuracy"] += 0.0002
        self.assertTrue(any("reported accuracy" in f for f in run(s)[1]))
        s = study(tp=1, fp=1, fn=1, tn=1)
        s["reported"]["accuracy"] = 0.5625
        self.assertFalse(any("reported" in f
                             for f in run(s, tolerance=0.0625)[1]))
        s["reported"]["accuracy"] = 0.5626
        self.assertTrue(any("reported accuracy" in f
                            for f in run(s, tolerance=0.0625)[1]))
        s = study()
        s["reported"]["precision"] = 1
        self.assertTrue(any("reported precision" in f for f in run(s)[1]))
        s = study()
        s["reported"]["recall"] = 0.5
        self.assertTrue(any("reported recall" in f for f in run(s)[1]))


class TestChecks(unittest.TestCase):
    def test_size_limit_inclusive(self) -> None:
        self.assertFalse(any("below" in f for f in run(study(tn=190))[1]))
        self.assertTrue(any("below" in f for f in run(study(tn=189))[1]))

    def test_duplicates_and_split(self) -> None:
        self.assertIn("3 test items also appear in the training data",
                      run(study(test_duplicates=3))[1])
        msg = "random split of time-ordered data: untested on future messages"
        self.assertIn(msg, run(study(split="random"))[1])
        self.assertNotIn(msg, run(study(split="random", time_ordered=False))[1])
        self.assertNotIn(msg, run(study(split="by_source"))[1])

    def test_interval_width_limit(self) -> None:
        narrow = run(study(tp=900, fn=100, tn=8900, fp=100))[1]
        self.assertFalse(any("interval" in f for f in narrow))
        wide = run(study(tp=9, fn=1, fp=1, tn=989))[1]
        self.assertTrue(any("interval" in f for f in wide))

    def test_ppv_threshold(self) -> None:
        lines, findings = run(study(tp=97, fn=3, fp=9, tn=891), prevalences=(0.01,))
        self.assertTrue(any("1% only" in f for f in findings))
        self.assertIn("at prevalence 1%:", lines[-1])
        ok = run(study(tp=97, fn=3, fp=9, tn=891), prevalences=(0.01,), min_ppv=0.05)
        self.assertFalse(any("only" in f for f in ok[1]))

    def test_zero_false_positives(self) -> None:
        lines, findings = run(study(tp=50, fn=0, fp=0, tn=950))
        self.assertIn("deployment precision cannot be estimated", findings[-1])
        self.assertFalse(any("at prevalence" in line for line in lines))


class TestInvalid(unittest.TestCase):
    def test_invalid_inputs_exit_2(self) -> None:
        def broken(edit) -> dict:
            data = copy.deepcopy(CASE)
            edit(data)
            return data
        s0 = lambda d: d["studies"][0]  # noqa: E731
        cases = [
            lambda d: s0(d)["matrix"].update(tp=-1),
            lambda d: s0(d)["matrix"].update(tp=0, fn=0),
            lambda d: s0(d)["matrix"].update(fp=0, tn=0),
            lambda d: s0(d)["matrix"].update(tn=1.5),
            lambda d: s0(d)["reported"].update(recall=1.2),
            lambda d: s0(d)["reported"].update(recall=True),
            lambda d: s0(d).update(split="k-fold"),
            lambda d: s0(d).update(test_duplicates=-1),
            lambda d: s0(d).update(time_ordered="yes"),
            lambda d: d["policy"].update(min_ppv=0),
            lambda d: d["policy"].update(z=0),
            lambda d: d["policy"].update(min_test_size=0),
            lambda d: d.update(deployment_prevalence=[]),
            lambda d: d.update(deployment_prevalence=[1.0]),
            lambda d: d.update(studies=[]),
        ]
        for i, edit in enumerate(cases):
            self.assertEqual(run_file(broken(edit))[0], 2, i)
        self.assertEqual(run_file([CASE])[0], 2)

    def test_unreadable_files_and_usage(self) -> None:
        err = io.StringIO()
        with redirect_stderr(err):
            self.assertEqual(dc.main(["detector_claims.py"]), 2)
            self.assertEqual(dc.main(["detector_claims.py", "/nonexistent.json"]), 2)
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.json"
            bad.write_text("{not json", encoding="utf-8")
            with redirect_stderr(err):
                self.assertEqual(dc.main(["detector_claims.py", str(bad)]), 2)


if __name__ == "__main__":
    unittest.main()
