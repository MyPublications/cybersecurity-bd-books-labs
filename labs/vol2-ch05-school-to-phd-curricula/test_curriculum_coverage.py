"""Unit tests for curriculum_coverage.py (standard library only)."""
from __future__ import annotations

import copy
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import curriculum_coverage as cc

HERE = Path(__file__).resolve().parent
CASE = json.loads((HERE / "programme_case.json").read_text(encoding="utf-8"))


def run_main(case: object) -> tuple[int, str, str]:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "case.json"
        path.write_text(json.dumps(case), encoding="utf-8")
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = cc.main(["curriculum_coverage.py", str(path)])
    return code, out.getvalue(), err.getvalue()


class ReferenceDataTests(unittest.TestCase):
    def test_reference_sizes(self) -> None:
        self.assertEqual(len(cc.CSEC_KAS), 8)
        self.assertEqual(len(cc.CONCEPTS), 6)
        self.assertEqual(len(cc.CYBOK_KAS), 21)
        self.assertEqual(len(set(cc.CYBOK_KAS)), 21)
        self.assertEqual(sum(cc.NICE_V220.values()), 42)

    def test_role_known(self) -> None:
        self.assertTrue(cc.role_known("OG-WRL-017"))   # new in v2.2.0
        self.assertTrue(cc.role_known("IN-WRL-002"))
        self.assertFalse(cc.role_known("PD-WRL-008"))  # PD stops at 007
        self.assertFalse(cc.role_known("IN-WRL-003"))
        self.assertFalse(cc.role_known("DD-WRL-000"))
        self.assertFalse(cc.role_known("XX-WRL-001"))  # no such category

    def test_malformed_role_is_invalid_input(self) -> None:
        for bad in ("PD-WRL-8", "pd-wrl-003", "PD-WR-003", ""):
            with self.assertRaises(cc.CaseError):
                cc.role_known(bad)


class AuditTests(unittest.TestCase):
    def setUp(self) -> None:
        self.result = cc.audit(copy.deepcopy(CASE))

    def test_hours_per_knowledge_area(self) -> None:
        self.assertEqual(self.result["hours"], {
            "Data Security": 44, "Software Security": 74,
            "Component Security": 6, "Connection Security": 56,
            "System Security": 72, "Human Security": 4,
            "Organizational Security": 64, "Societal Security": 0,
        })
        self.assertEqual(sum(self.result["hours"].values()), 320)
        self.assertEqual(self.result["credits"], 30)

    def test_concepts_and_cybok(self) -> None:
        self.assertEqual(self.result["concepts"]["Confidentiality"], ["CYS 2101"])
        self.assertEqual(len(self.result["concepts"]["Systems Thinking"]), 4)
        self.assertEqual(len(self.result["cybok"]), 12)
        self.assertNotIn("Law & Regulation", self.result["cybok"])

    def test_findings(self) -> None:
        self.assertEqual(self.result["findings"], [
            "CSEC2017 Component Security: 6 h (THIN)",
            "CSEC2017 Human Security: 4 h (THIN)",
            "CSEC2017 Societal Security: 0 h (MISSING)",
            "Crosscutting concept Confidentiality: 1 course(s) (THIN)",
            "NICE work role PD-WRL-008 is not in Components v2.2.0",
        ])

    def test_threshold_boundary(self) -> None:
        case = copy.deepcopy(CASE)
        case["parameters"]["min_hours_per_ka"] = 44        # Data Security = 44
        result = cc.audit(case)
        self.assertNotIn("CSEC2017 Data Security: 44 h (THIN)", result["findings"])
        case["parameters"]["min_hours_per_ka"] = 44.5
        result = cc.audit(case)
        self.assertIn("CSEC2017 Data Security: 44 h (THIN)", result["findings"])

    def test_concept_threshold_is_a_parameter(self) -> None:
        case = copy.deepcopy(CASE)
        case["parameters"]["min_courses_per_concept"] = 1
        result = cc.audit(case)
        self.assertFalse(any("Confidentiality" in f for f in result["findings"]))

    def test_contact_hour_ceiling(self) -> None:
        case = copy.deepcopy(CASE)
        case["courses"][0]["csec_hours"] = {"Data Security": 42}   # 3 x 14
        cc.audit(case)
        case["courses"][0]["csec_hours"] = {"Data Security": 43}
        with self.assertRaises(cc.CaseError):
            cc.audit(case)


class MainTests(unittest.TestCase):
    def test_fixture_reports_findings(self) -> None:
        code, out, err = run_main(CASE)
        self.assertEqual(code, 1)
        self.assertEqual(err, "")
        self.assertIn("mapped contact hours: 320", out)
        self.assertIn("CyBOK 1.2 knowledge areas touched: 12 of 21", out)
        self.assertIn("  PD-WRL-008  UNKNOWN", out)
        self.assertTrue(out.rstrip().endswith(
            "5. NICE work role PD-WRL-008 is not in Components v2.2.0"))

    def test_remediated_programme_is_clean(self) -> None:
        case = copy.deepcopy(CASE)
        case["courses"].append({
            "code": "CYS 4301", "title": "Cyber Law, Ethics and Privacy", "credits": 3,
            "csec_hours": {"Societal Security": 28, "Human Security": 14},
            "concepts": ["Confidentiality", "Risk"],
            "cybok": ["Law & Regulation", "Privacy & Online Rights", "Human Factors"]})
        case["courses"].append({
            "code": "CYS 3302", "title": "Hardware and Embedded Security", "credits": 2,
            "csec_hours": {"Component Security": 14, "Human Security": 2},
            "concepts": ["Integrity"], "cybok": ["Hardware Security"]})
        case["target_roles"].remove("PD-WRL-008")
        code, out, _ = run_main(case)
        self.assertEqual(code, 0, out)
        self.assertIn("Findings (0)", out)

    def test_invalid_inputs_exit_2(self) -> None:
        bad_cases = []
        for key, value in (
            ("csec_hours", {"Cloud Security": 10}),
            ("concepts", ["Least Privilege"]),
            ("cybok", ["Network Defence"]),
        ):
            case = copy.deepcopy(CASE)
            case["courses"][0][key] = value
            bad_cases.append(case)
        # Each of these would pass the contact-hour ceiling, so only the
        # type or range check can reject it.
        case = copy.deepcopy(CASE)
        case["courses"][0].update(credits=0, csec_hours={"Data Security": 0})
        bad_cases.append(case)
        case = copy.deepcopy(CASE)
        case["parameters"]["min_hours_per_ka"] = True
        bad_cases.append(case)
        case = copy.deepcopy(CASE)
        case["target_roles"] = ["PD-WRL-3"]
        bad_cases.append(case)
        case = copy.deepcopy(CASE)
        del case["parameters"]["contact_hours_per_credit"]
        bad_cases.append(case)
        bad_cases.append([CASE])
        bad_cases.append({**CASE, "courses": []})
        for case in bad_cases:
            code, out, err = run_main(case)
            self.assertEqual(code, 2, err)
            self.assertEqual(out, "")
            self.assertTrue(err.startswith("error: "), err)

    def test_unreadable_files_and_usage(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            broken = Path(tmp) / "broken.json"
            broken.write_text("{not json", encoding="utf-8")
            for argv in (["x", str(broken)], ["x", str(Path(tmp) / "absent.json")], ["x"]):
                with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                    self.assertEqual(cc.main(argv), 2)


if __name__ == "__main__":
    unittest.main()
