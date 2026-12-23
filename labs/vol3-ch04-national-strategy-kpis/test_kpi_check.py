"""Tests for kpi_check.py (Lab 4.1). Run: python3 -m unittest -v"""
from __future__ import annotations

import copy
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import kpi_check  # noqa: E402

GOOD = {
    "id": "G1", "name": "Good indicator", "kind": "outcome",
    "owner": "Agency", "source": "Survey",
    "baseline": {"value": 0, "date": "2027-01-01"},
    "target": {"value": 100, "date": "2031-01-01"},
    "latest": {"value": 50, "date": "2029-01-01"},
}
BASE = {
    "strategy": "Test strategy (fictional)", "start": "2027-01-01",
    "end": "2031-12-31", "as_of": "2029-06-30", "tolerance": 0.10,
    "max_age_days": 400, "indicators": [GOOD],
}


def run(register: dict) -> tuple[int, str, str]:
    """Write a register to a temp file and run main() on it."""
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "r.json")
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(register, handle)
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = kpi_check.main(["kpi_check.py", path])
    return code, out.getvalue(), err.getvalue()


def with_ind(**changes: object) -> dict:
    """Return BASE with one indicator changed."""
    reg = copy.deepcopy(BASE)
    ind = reg["indicators"][0]
    for key, value in changes.items():
        if value is None:
            ind.pop(key, None)
        else:
            ind[key] = value
    return reg


class SampleTests(unittest.TestCase):
    def test_sample_run(self) -> None:
        proc = subprocess.run(
            [sys.executable, "-B", str(HERE / "kpi_check.py"),
             str(HERE / "indicators.json")],
            capture_output=True, text=True, check=False)
        self.assertEqual(proc.returncode, 1)
        text = " ".join(proc.stdout.split())
        self.assertIn("Summary: 8 indicators; 4 well formed, 4 with "
                      "findings.", text)
        self.assertIn("Status: 1 achieved, 4 on track, 2 behind, 1 not "
                      "trackable.", text)
        self.assertIn("K4 Position in a global cybersecurity index: "
                      "BEHIND", text)
        self.assertIn("-75% of the way to target", text)

    def test_output_width(self) -> None:
        code, out, _ = run(json.loads(
            (HERE / "indicators.json").read_text(encoding="utf-8")))
        self.assertEqual(code, 1)
        self.assertTrue(all(len(line) <= 78 for line in out.splitlines()))


class FindingTests(unittest.TestCase):
    def test_clean_register_exits_zero(self) -> None:
        code, out, _ = run(copy.deepcopy(BASE))
        self.assertEqual(code, 0)
        self.assertIn("G1 Good indicator: ON TRACK", out)
        self.assertNotIn("[", out)

    def test_rank_is_flagged(self) -> None:
        code, out, _ = run(with_ind(kind="rank"))
        self.assertEqual(code, 1)
        self.assertIn("[RANK]", out)

    def test_unpaired_output_flagged_paired_not(self) -> None:
        code, out, _ = run(with_ind(kind="output"))
        self.assertEqual(code, 1)
        self.assertIn("[OUTPUT]", out)
        reg = with_ind(kind="output", pairs_with="G2")
        second = dict(copy.deepcopy(GOOD), id="G2")
        reg["indicators"].append(second)
        code, out, _ = run(reg)
        self.assertEqual(code, 0)
        self.assertNotIn("[OUTPUT]", out)

    def test_missing_owner_source_baseline(self) -> None:
        code, out, _ = run(with_ind(owner="", source=None, baseline=None))
        self.assertEqual(code, 1)
        for tag in ("[OWNER]", "[SOURCE]", "[BASELINE]"):
            self.assertIn(tag, out)
        self.assertIn("NOT TRACKABLE", out)

    def test_baseline_without_date_is_missing(self) -> None:
        code, out, _ = run(with_ind(baseline={"value": 0}))
        self.assertIn("[BASELINE]", out)
        self.assertIn("NOT TRACKABLE", out)

    def test_missing_target(self) -> None:
        code, out, _ = run(with_ind(target=None))
        self.assertEqual(code, 1)
        self.assertIn("[TARGET]", out)
        self.assertNotIn("[DEADLINE]", out)

    def test_deadline_after_end(self) -> None:
        code, out, _ = run(with_ind(
            target={"value": 100, "date": "2032-01-01"}))
        self.assertEqual(code, 1)
        self.assertIn("[DEADLINE] target date 2032-01-01", out)
        code, out, _ = run(with_ind(
            target={"value": 100, "date": "2031-12-31"}))
        self.assertNotIn("[DEADLINE]", out)

    def test_stale_boundary(self) -> None:
        # as_of 2029-06-30 minus 400 days is 2028-05-26.
        code, out, _ = run(with_ind(
            latest={"value": 50, "date": "2028-05-26"}))
        self.assertNotIn("[STALE]", out)
        code, out, _ = run(with_ind(
            latest={"value": 50, "date": "2028-05-25"}))
        self.assertIn("[STALE] latest value is 401 days old", out)
        self.assertEqual(code, 1)


class ProgressTests(unittest.TestCase):
    def test_tolerance_boundary(self) -> None:
        # Halfway in time (2029-01-01 of 2027-01-01..2031-01-01 is
        # 731/1461 days); 40 of 100 done is within 10 points of 50%.
        state = kpi_check.status((0.40, 0.50, None), 0.10)
        self.assertEqual(state, "ON TRACK")
        state = kpi_check.status((0.399, 0.50, None), 0.10)
        self.assertEqual(state, "BEHIND")

    def test_behind_without_findings_exits_one(self) -> None:
        code, out, _ = run(with_ind(
            latest={"value": 10, "date": "2029-01-01"}))
        self.assertEqual(code, 1)
        self.assertIn("G1 Good indicator: BEHIND", out)
        self.assertNotIn("[", out)

    def test_not_yet_measured_exits_one(self) -> None:
        code, out, _ = run(with_ind(latest=None))
        self.assertEqual(code, 1)
        self.assertIn("G1 Good indicator: NOT TRACKABLE", out)
        self.assertNotIn("[", out)

    def test_achieved_at_exactly_one(self) -> None:
        self.assertEqual(kpi_check.status((1.0, 0.5, None), 0.1),
                         "ACHIEVED")
        code, out, _ = run(with_ind(
            latest={"value": 100, "date": "2029-01-01"}))
        self.assertEqual(code, 0)
        self.assertIn("ACHIEVED", out)

    def test_falling_target(self) -> None:
        code, out, _ = run(with_ind(
            baseline={"value": 60, "date": "2027-01-01"},
            target={"value": 20, "date": "2031-01-01"},
            latest={"value": 40, "date": "2029-01-01"}))
        self.assertEqual(code, 0)
        self.assertIn("50% of the way to target", out)

    def test_expected_capped_at_one(self) -> None:
        reg = with_ind(latest={"value": 50, "date": "2031-06-01"})
        reg["as_of"] = "2031-06-30"
        code, out, _ = run(reg)
        self.assertIn("100% expected", out)
        self.assertIn("BEHIND", out)


class InputErrorTests(unittest.TestCase):
    def assert_error(self, register: dict, text: str) -> None:
        code, out, err = run(register)
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertIn(text, err)

    def test_input_errors(self) -> None:
        reg = copy.deepcopy(BASE)
        del reg["as_of"]
        self.assert_error(reg, "missing top-level key: as_of")
        reg = copy.deepcopy(BASE)
        reg["start"] = "2027-13-01"
        self.assert_error(reg, "start: not an ISO date")
        reg = copy.deepcopy(BASE)
        reg["indicators"].append(copy.deepcopy(GOOD))
        self.assert_error(reg, "duplicate indicator id: G1")
        self.assert_error(with_ind(kind="input"), "kind must be one of")
        self.assert_error(with_ind(pairs_with="G9"), "unknown indicator")
        self.assert_error(with_ind(
            target={"value": 0, "date": "2031-01-01"}),
            "target equals baseline")
        self.assert_error(with_ind(
            latest={"value": 5, "date": "2026-12-31"}),
            "latest date precedes baseline")
        self.assert_error(with_ind(
            latest={"value": True, "date": "2029-01-01"}),
            "value must be a number")
        reg = copy.deepcopy(BASE)
        reg["tolerance"] = 1.5
        self.assert_error(reg, "tolerance must be")

    def test_usage_and_unreadable_file(self) -> None:
        err = io.StringIO()
        with redirect_stderr(err):
            self.assertEqual(kpi_check.main(["kpi_check.py"]), 2)
        self.assertIn("usage:", err.getvalue())
        err = io.StringIO()
        with redirect_stderr(err):
            code = kpi_check.main(["kpi_check.py", "/nonexistent.json"])
        self.assertEqual(code, 2)
        self.assertIn("cannot read", err.getvalue())


if __name__ == "__main__":
    unittest.main()
