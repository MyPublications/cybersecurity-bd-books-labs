"""Unit tests for security_gate.py (standard library only)."""
from __future__ import annotations

import copy
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import security_gate as sg

HERE = Path(__file__).resolve().parent
RELEASE = json.loads((HERE / "release_candidate.json").read_text(encoding="utf-8"))


class CvssTests(unittest.TestCase):
    def test_known_base_scores(self) -> None:
        cases = {
            "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H": 9.8,
            "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:C/C:H/I:H/A:H": 10.0,
            "CVSS:3.1/AV:N/AC:L/PR:N/UI:R/S:C/C:L/I:L/A:N": 6.1,
            "CVSS:3.1/AV:L/AC:L/PR:L/UI:N/S:U/C:H/I:H/A:H": 7.8,
            # Example vector from the specification, Section 6.
            "CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:L/I:L/A:N": 3.8,
            "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:N/I:N/A:N": 0.0,
        }
        for vector, expected in cases.items():
            with self.subTest(vector=vector):
                self.assertEqual(sg.base_score(vector), expected)

    def test_scope_changed_raises_privilege_weight(self) -> None:
        unchanged = sg.base_score("CVSS:3.1/AV:N/AC:L/PR:L/UI:N/S:U/C:L/I:N/A:N")
        changed = sg.base_score("CVSS:3.1/AV:N/AC:L/PR:L/UI:N/S:C/C:L/I:N/A:N")
        self.assertEqual((unchanged, changed), (4.3, 5.0))

    def test_metric_order_and_temporal_metrics_ignored(self) -> None:
        reordered = "CVSS:3.1/S:U/AV:N/A:H/AC:L/I:H/PR:N/C:H/UI:N/E:F/RL:O"
        self.assertEqual(sg.base_score(reordered), 9.8)

    def test_roundup_appendix_a(self) -> None:
        self.assertEqual(sg.roundup(4.02), 4.1)
        self.assertEqual(sg.roundup(4.0), 4.0)
        self.assertEqual(sg.roundup(4.000001), 4.0)  # below 1e-5 precision

    def test_severity_bands(self) -> None:
        bands = {0.0: "None", 0.1: "Low", 3.9: "Low", 4.0: "Medium", 6.9: "Medium",
                 7.0: "High", 8.9: "High", 9.0: "Critical", 10.0: "Critical"}
        for score, label in bands.items():
            with self.subTest(score=score):
                self.assertEqual(sg.severity(score), label)

    def test_bad_vectors_rejected(self) -> None:
        bad = [
            "CVSS:3.0/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H",
            "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H",
            "CVSS:3.1/AV:X/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H",
            "CVSS:3.1/AV:N/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H",
            "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:X/C:H/I:H/A:H",
            "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H/ZZ:1",
        ]
        for vector in bad:
            with self.subTest(vector=vector), self.assertRaises(sg.GateError):
                sg.base_score(vector)


class SbomAndSlsaTests(unittest.TestCase):
    def test_fixture_sbom_gaps(self) -> None:
        gaps, unknowns = sg.sbom_gaps(RELEASE["sbom"])
        self.assertEqual(gaps, ["htmlsafe: missing supplier", "tlswrap: missing unique_id"])
        self.assertEqual(unknowns, ["htmlsafe"])

    def test_missing_author_and_dangling_dependency(self) -> None:
        sbom = copy.deepcopy(RELEASE["sbom"])
        del sbom["author"]
        sbom["components"][1]["depends_on"] = ["zlibx"]
        gaps, _ = sg.sbom_gaps(sbom)
        self.assertIn("SBOM author missing", gaps)
        self.assertIn("imgparse: depends_on 'zlibx' not listed in SBOM", gaps)

    def test_slsa_levels(self) -> None:
        self.assertEqual(sg.slsa_build_level({}), 0)
        self.assertEqual(sg.slsa_build_level({"provenance": "unsigned"}), 1)
        self.assertEqual(sg.slsa_build_level({"provenance": "signed"}), 1)
        self.assertEqual(sg.slsa_build_level(RELEASE["build"]), 2)
        hardened = dict(RELEASE["build"], isolated_runs=True, signing_key_isolated=True)
        self.assertEqual(sg.slsa_build_level(hardened), 3)


class GateTests(unittest.TestCase):
    def decisions(self, raw: dict) -> dict[str, str]:
        policy, findings, exceptions, as_of = sg.load(raw)
        kev = {e["cveID"] for e in raw["kev_catalog"]}
        return {f["id"]: sg.decide(f, policy, kev, exceptions.get(f["id"]), as_of)[0]
                for f in findings}

    def test_fixture_decisions(self) -> None:
        self.assertEqual(self.decisions(RELEASE), {
            "F1": "WAIVED", "F2": "BLOCK", "F3": "WARN", "F4": "BLOCK",
            "F5": "TRACK", "F6": "BLOCK", "F7": "TRACK", "F8": "BLOCK"})

    def test_kev_overrides_low_score_and_exception(self) -> None:
        raw = copy.deepcopy(RELEASE)
        raw["exceptions"].append({"finding": "F2", "expires": "2027-06-30",
                                  "approver": "CISO"})
        self.assertEqual(self.decisions(raw)["F2"], "BLOCK")

    def test_exception_expires(self) -> None:
        raw = copy.deepcopy(RELEASE)
        raw["as_of"] = "2027-02-01"
        self.assertEqual(self.decisions(raw)["F1"], "BLOCK")

    def test_fixture_fails_with_exit_1(self) -> None:
        out = io.StringIO()
        with redirect_stdout(out):
            code = sg.main(["security_gate.py", str(HERE / "release_candidate.json")])
        self.assertEqual(code, 1)
        self.assertIn("Gate: FAIL", out.getvalue())
        self.assertIn("4 blocking finding(s): F2, F4, F6, F8", out.getvalue())

    def test_clean_release_passes(self) -> None:
        raw = copy.deepcopy(RELEASE)
        raw["findings"] = [f for f in raw["findings"] if f["id"] in ("F3", "F5", "F7")]
        raw["exceptions"] = []
        raw["sbom"]["components"][2]["supplier"] = "Safe HTML Project"
        raw["sbom"]["components"][3]["unique_id"] = "pkg:pypi/tlswrap@0.9.4"
        lines, failed = sg.run(raw)
        self.assertFalse(failed)
        self.assertEqual(lines[-1], "Gate: PASS")

    def test_slsa_below_policy_fails(self) -> None:
        raw = copy.deepcopy(RELEASE)
        raw["build"]["provenance"] = "unsigned"
        lines, failed = sg.run(raw)
        self.assertTrue(failed)
        self.assertIn("  - SLSA Build L1 below required L2", lines)


class InputErrorTests(unittest.TestCase):
    def run_main(self, raw: object) -> int:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.json"
            path.write_text(json.dumps(raw), encoding="utf-8")
            with redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO()):
                return sg.main(["security_gate.py", str(path)])

    def test_invalid_inputs_exit_2(self) -> None:
        cases = []
        for key in ("as_of", "policy"):
            raw = copy.deepcopy(RELEASE)
            del raw[key]
            cases.append(raw)
        raw = copy.deepcopy(RELEASE)
        raw["as_of"] = "23/12/2026"
        cases.append(raw)
        raw = copy.deepcopy(RELEASE)
        raw["findings"][1]["id"] = "F1"
        cases.append(raw)
        raw = copy.deepcopy(RELEASE)
        raw["findings"][0]["tool"] = "fuzzer"
        cases.append(raw)
        raw = copy.deepcopy(RELEASE)
        raw["exceptions"].append({"finding": "F99", "expires": "2027-01-01",
                                  "approver": "CISO"})
        cases.append(raw)
        raw = copy.deepcopy(RELEASE)
        raw["findings"][2]["cvss"] = "CVSS:3.1/AV:N"
        cases.append(raw)
        raw = copy.deepcopy(RELEASE)
        del raw["findings"][4]["cvss"]
        cases.append(raw)
        cases.append([1, 2, 3])
        for raw in cases:
            with self.subTest(case=str(raw)[:60]):
                self.assertEqual(self.run_main(raw), 2)

    def test_usage_and_missing_file_exit_2(self) -> None:
        with redirect_stderr(io.StringIO()):
            self.assertEqual(sg.main(["security_gate.py"]), 2)
            self.assertEqual(sg.main(["security_gate.py", str(HERE / "nope.json")]), 2)


if __name__ == "__main__":
    unittest.main()
