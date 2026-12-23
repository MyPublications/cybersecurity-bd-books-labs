"""Tests for recognition_check.py (standard library unittest)."""
from __future__ import annotations

import copy
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import recognition_check as rc

HERE = Path(__file__).resolve().parent
SAMPLE = json.loads((HERE / "evidence.json").read_text(encoding="utf-8"))

POLICY = {"as_of": "2026-12-23", "cc_authorising_schemes": ["CC-A"],
          "ilac_testing_signatories": ["AB-A"], "max_report_age_days": 365}
CC = {"id": "X1", "product": "P", "kind": "cc_certificate", "scheme": "CC-A",
      "basis": "cpp", "valid_until": "2027-01-01"}
REPORT = {"id": "X2", "product": "Q", "kind": "test_report",
          "standard": "STD-1", "lab_accreditor": "AB-A",
          "scope_covers_standard": True, "issued": "2026-06-01"}


def doc(*items: dict, **policy_changes) -> dict:
    policy = dict(POLICY, **policy_changes)
    return {"policy": policy,
            "evidence": [copy.deepcopy(i) for i in items] or [CC]}


def item(base: dict, **changes) -> dict:
    out = copy.deepcopy(base)
    out.update(changes)
    return out


def tags(evidence: dict, **policy_changes) -> list[str]:
    _, products = rc.evaluate(doc(evidence, **policy_changes))
    rows = next(iter(products.values()))
    return [tag for tag, _ in rows[0]["findings"]]


def run(data) -> tuple[int, str, str]:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "in.json"
        raw = data if isinstance(data, str) else json.dumps(data)
        path.write_text(raw, encoding="utf-8")
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = rc.main(["recognition_check.py", str(path)])
    return code, out.getvalue(), err.getvalue()


class SampleTests(unittest.TestCase):
    def test_sample_exit_and_summary(self):
        code, out, _ = run(SAMPLE)
        self.assertEqual(code, 1)
        self.assertIn("6 products; 2 recognised, 4 not recognised.",
                      " ".join(out.split()))

    def test_sample_verdicts_and_tags(self):
        _, products = rc.evaluate(copy.deepcopy(SAMPLE))
        got = {r["id"]: [t for t, _ in r["findings"]]
               for rows in products.values() for r in rows}
        self.assertEqual(got, {
            "E1": [], "E2": ["BEYOND_CCRA"], "E3": ["ACCREDITATION"],
            "E4": [], "E5": ["SCOPE", "AGE"], "E6": ["NOT_THIRD_PARTY"],
            "E7": ["NOT_PRODUCT"], "E8": ["SCHEME"], "E9": ["EXPIRED"]})
        _, out, _ = run(SAMPLE)
        self.assertIn("IP camera CAM-3: RECOGNISED", out)
        self.assertIn("Firewall FW-9: NOT RECOGNISED", out)

    def test_sample_lines_fit_width(self):
        _, out, _ = run(SAMPLE)
        self.assertTrue(all(len(line) <= 78 for line in out.splitlines()))


class CertificateTests(unittest.TestCase):
    def test_clean_file_exits_zero(self):
        code, out, _ = run(doc(CC, REPORT))
        self.assertEqual(code, 0)
        self.assertIn("2 recognised, 0 not recognised", out)

    def test_ccra_scope(self):
        self.assertEqual(tags(item(CC, basis="eal", eal=1)), [])
        self.assertEqual(tags(item(CC, basis="eal", eal=2)), [])
        self.assertEqual(tags(item(CC, basis="eal", eal=3)),
                         ["BEYOND_CCRA"])
        self.assertEqual(tags(item(CC, basis="cpp", eal=7)), [])

    def test_scheme_and_expiry(self):
        self.assertEqual(tags(item(CC, scheme="CC-B")), ["SCHEME"])
        self.assertEqual(tags(item(CC, valid_until="2026-12-23")), [])
        self.assertEqual(tags(item(CC, valid_until="2026-12-22")),
                         ["EXPIRED"])


class ReportTests(unittest.TestCase):
    def test_accreditation_and_scope(self):
        self.assertEqual(tags(item(REPORT, lab_accreditor="AB-B")),
                         ["ACCREDITATION"])
        self.assertEqual(tags(item(REPORT, scope_covers_standard=False)),
                         ["SCOPE"])

    def test_age_boundary(self):
        self.assertEqual(tags(item(REPORT, issued="2025-12-23")), [])
        self.assertEqual(tags(item(REPORT, issued="2025-12-22")), ["AGE"])
        self.assertEqual(tags(item(REPORT, issued="2026-12-23"),
                              max_report_age_days=0), [])

    def test_other_kinds(self):
        self.assertEqual(tags({"id": "S", "product": "P",
                               "kind": "self_declaration"}),
                         ["NOT_THIRD_PARTY"])
        self.assertEqual(tags({"id": "I", "product": "P",
                               "kind": "isms_certificate"}),
                         ["NOT_PRODUCT"])

    def test_one_good_item_is_enough(self):
        bad = item(REPORT, id="X3", product="P", lab_accreditor="AB-B")
        code, out, _ = run(doc(CC, bad))
        self.assertEqual(code, 0)
        self.assertIn("P: RECOGNISED", out)


class InvalidInputTests(unittest.TestCase):
    def assertInvalid(self, data):
        code, out, err = run(data)
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertTrue(err.startswith("error:"))

    def test_bad_json_and_arguments(self):
        self.assertInvalid("{")
        err = io.StringIO()
        with redirect_stdout(io.StringIO()), redirect_stderr(err):
            self.assertEqual(rc.main(["recognition_check.py"]), 2)
            self.assertEqual(rc.main(["x", "/no/such/file.json"]), 2)
        self.assertIn("usage:", err.getvalue())

    def test_policy_errors(self):
        for changes in ({"as_of": "23/12/2026"},
                        {"max_report_age_days": -1},
                        {"max_report_age_days": True},
                        {"cc_authorising_schemes": [""]},
                        {"ilac_testing_signatories": "AB-A"}):
            with self.subTest(changes=changes):
                self.assertInvalid(doc(CC, **changes))

    def test_item_errors(self):
        bad = [
            item(CC, kind="patent"),
            item(CC, basis="itsec"),
            item(CC, basis="eal"),
            item(CC, basis="eal", eal=0),
            item(CC, basis="eal", eal=8),
            item(CC, valid_until="soon"),
            item(CC, scheme=" "),
            item(REPORT, scope_covers_standard="yes"),
            item(REPORT, issued="2026-12-24"),
            item(REPORT, standard=""),
        ]
        for evidence in bad:
            with self.subTest(evidence=evidence):
                self.assertInvalid(doc(evidence))
        self.assertInvalid(doc(CC, CC))
        empty = doc(CC)
        empty["evidence"] = []
        self.assertInvalid(empty)


if __name__ == "__main__":
    unittest.main()
