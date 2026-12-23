"""Tests for tool_matrix.py (run: python3 -m unittest test_tool_matrix -v)."""
from __future__ import annotations

import copy
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import tool_matrix as tm

HERE = Path(__file__).resolve().parent
CASE = json.loads((HERE / "matrix_case.json").read_text(encoding="utf-8"))


def edited(edit) -> dict:
    data = copy.deepcopy(CASE)
    edit(data)
    return data


def tool(data: dict, tid: str) -> dict:
    return next(t for t in data["tools"] if t["id"] == tid)


def run_file(data) -> tuple[int, str]:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "case.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = tm.main(["tool_matrix.py", str(path)])
    return code, out.getvalue() + err.getvalue()


class TestFixture(unittest.TestCase):
    def test_findings_and_exit(self) -> None:
        code, out = run_file(CASE)
        self.assertEqual(code, 1)
        self.assertIn("Findings: 8", out)
        self.assertIn("winner: alpha-sast (only eligible tool)", out)
        self.assertIn("winner: bravo-sca (margin 0.05 over charlie-sca)", out)
        self.assertIn("UNSTABLE under 2 of 10 weight shifts:", out)
        self.assertIn("    detection x0.8 -> charlie-sca", out)
        self.assertIn("    false_positives x1.2 -> charlie-sca", out)
        self.assertIn("winner: delta-dast (only eligible tool)", out)
        self.assertIn("winner: none (no tool passes every gate)", out)
        self.assertTrue(all(len(line) <= 80 for line in out.splitlines()))

    def test_scores_and_gate_lines(self) -> None:
        lines, findings = tm.evaluate(copy.deepcopy(CASE))
        self.assertIn("  S2  bravo-sast      4.35  gated", lines)
        self.assertIn("        gate: last release 521 days before 2026-12-23",
                      lines)
        self.assertIn("DAST/D1 alpha-dast: repository archived; repository "
                      "moved to delta-dast; last release 662 days before "
                      "2026-12-23", findings)
        self.assertIn("Secrets: no eligible tool", findings)


class TestGates(unittest.TestCase):
    def test_internal_use_allows_agpl(self) -> None:
        data = edited(lambda d: d["use"].update(distribution="internal"))
        lines, findings = tm.evaluate(data)
        self.assertIn("  winner: bravo-sast (margin 0.45 over alpha-sast)", lines)
        self.assertIn("  winner: alpha-secrets (only eligible tool)", lines)
        self.assertEqual(len(findings), 5)

    def test_offline_not_required(self) -> None:
        data = edited(lambda d: d["use"].update(offline_required=False))
        lines, findings = tm.evaluate(data)
        self.assertIn("  winner: alpha-sca (margin 0.90 over bravo-sca)", lines)
        self.assertIn("  winner: bravo-secrets (only eligible tool)", lines)
        self.assertNotIn("SCA: winner changes", " ".join(findings))
        self.assertEqual(len(findings), 4)

    def test_release_age_is_inclusive(self) -> None:
        data = edited(lambda d: tool(d, "S3").update(latest_release="2025-12-23"))
        self.assertNotIn("SAST/S3", " ".join(tm.evaluate(data)[1]))
        tool(data, "S3")["latest_release"] = "2025-12-22"
        self.assertIn("SAST/S3 charlie-sast: last release 366 days before "
                      "2026-12-23", tm.evaluate(data)[1])

    def test_moved_without_archive_is_gated(self) -> None:
        data = edited(lambda d: tool(d, "D2").update(moved_to="echo-dast"))
        self.assertIn("DAST/D2 delta-dast: repository moved to echo-dast",
                      tm.evaluate(data)[1])


class TestSensitivity(unittest.TestCase):
    def test_smaller_shift_is_stable(self) -> None:
        data = edited(lambda d: d["policy"].update(sensitivity=0.1))
        lines, findings = tm.evaluate(data)
        self.assertIn("  stable under every weight shift", lines)
        self.assertEqual(len(findings), 7)
        self.assertIn("Sensitivity: each weight x0.9 and x1.1, renormalised",
                      lines)

    def test_tie_goes_to_lower_id(self) -> None:
        def edit(d: dict) -> None:
            tool(d, "C3")["scores"] = dict(tool(d, "C2")["scores"])
        lines = tm.evaluate(edited(edit))[0]
        self.assertIn("  winner: bravo-sca (margin 0.00 over charlie-sca)", lines)

    def test_float_noise_is_a_tie(self) -> None:
        weights = {"a": 0.1, "b": 0.3, "c": 0.6}
        z9 = {"id": "Z9", "scores": {"a": 3, "b": 0, "c": 0}}
        a1 = {"id": "A1", "scores": {"a": 0, "b": 1, "c": 0}}
        self.assertNotEqual(0.1 * 3, 0.3 * 1)
        self.assertEqual([t["id"] for t in tm.ranked([z9, a1], weights)],
                         ["A1", "Z9"])

    def test_shifted_weights_renormalise(self) -> None:
        new = tm.shifted({"a": 0.5, "b": 0.5}, "a", 1.5)
        self.assertAlmostEqual(new["a"], 0.6)
        self.assertAlmostEqual(sum(new.values()), 1)


class TestInvalid(unittest.TestCase):
    def test_invalid_inputs_exit_2(self) -> None:
        crit = lambda d: d["criteria"]  # noqa: E731
        cases = [
            lambda d: crit(d).update(docs=0.2),
            lambda d: crit(d).update(docs=0, community=0.2),
            lambda d: crit(d).update(docs=True),
            lambda d: crit(d).clear(),
            lambda d: tool(d, "S1")["scores"].update(docs=6),
            lambda d: tool(d, "S1")["scores"].update(docs=False),
            lambda d: tool(d, "S1")["scores"].pop("docs"),
            lambda d: tool(d, "S1")["scores"].update(speed=3),
            lambda d: tool(d, "S2").update(id="S1"),
            lambda d: tool(d, "S1").update(latest_release="2026-13-01"),
            lambda d: tool(d, "S1").update(latest_release="2026-12-24"),
            lambda d: tool(d, "S1").update(moved_to=""),
            lambda d: tool(d, "S1").update(archived="no"),
            lambda d: tool(d, "S1").update(offline=None),
            lambda d: tool(d, "S1").update(licence=None),
            lambda d: d["use"].update(distribution="saas"),
            lambda d: d["use"].update(offline_required="yes"),
            lambda d: d["policy"].update(sensitivity=0),
            lambda d: d["policy"].update(sensitivity=0.95),
            lambda d: d["policy"].update(max_release_age_days=-1),
            lambda d: d["policy"].update(max_release_age_days=365.0),
            lambda d: d["policy"]["licences_allowed"].pop("service"),
            lambda d: d["policy"]["licences_allowed"]["service"].append(1),
            lambda d: d.update(tools=[]),
            lambda d: d.update(as_of="23/12/2026"),
            lambda d: d.pop("title"),
        ]
        for i, edit in enumerate(cases):
            self.assertEqual(run_file(edited(edit))[0], 2, i)
        code, out = run_file([CASE])
        self.assertEqual(code, 2)
        self.assertIn("top level must be a JSON object", out)
        code, out = run_file(edited(lambda d: d["use"].update(distribution="x")))
        self.assertIn("distribution must be one of internal, embed, service", out)
        code, out = run_file(edited(lambda d: d["criteria"].clear()))
        self.assertIn("criteria must not be empty", out)

    def test_unreadable_files_and_usage(self) -> None:
        err = io.StringIO()
        with redirect_stderr(err):
            self.assertEqual(tm.main(["tool_matrix.py"]), 2)
            self.assertEqual(tm.main(["tool_matrix.py",
                                      str(HERE / "matrix_case.json"), "x"]), 2)
            self.assertEqual(tm.main(["tool_matrix.py", "/nonexistent.json"]), 2)
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.json"
            bad.write_text("{not json", encoding="utf-8")
            with redirect_stderr(err):
                self.assertEqual(tm.main(["tool_matrix.py", str(bad)]), 2)

    def test_clean_file_exits_0(self) -> None:
        def edit(d: dict) -> None:
            d["tools"] = [tool(d, "S1"), tool(d, "D2")]
        code, out = run_file(edited(edit))
        self.assertEqual(code, 0)
        self.assertIn("Findings: 0", out)


if __name__ == "__main__":
    unittest.main()
