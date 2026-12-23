"""Tests for restriction_screen.py (standard library unittest)."""
from __future__ import annotations

import copy
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import restriction_screen as rs

HERE = Path(__file__).resolve().parent
SAMPLE = json.loads((HERE / "draft_rules.json").read_text(encoding="utf-8"))

CLEAN_POWER = {
    "id": "C1", "title": "Court-ordered removal", "kind": "power",
    "right": "expression", "aims": ["public_order"], "undefined_terms": [],
    "discretion": "bounded", "scope": "content", "decided_by": "court",
    "review_days": None, "public_reporting": True,
}
CLEAN_OFFENCE = {
    "id": "C2", "title": "Incitement", "kind": "offence",
    "right": "expression", "aims": ["public_order"], "undefined_terms": [],
    "discretion": "bounded", "category": "incitement",
    "imprisonment_max_years": 5, "requires_incitement": True,
}


def doc(*provisions: dict, max_days: int = 7) -> dict:
    return {"instrument": "Test", "policy": {"max_review_days": max_days},
            "provisions": [copy.deepcopy(p) for p in provisions]}


def tags(provision: dict, max_days: int = 7) -> list[str]:
    _, results = rs.evaluate(doc(provision, max_days=max_days))
    return [tag for tag, _, _ in results[0]["findings"]]


def run(data) -> tuple[int, str, str]:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "in.json"
        raw = data if isinstance(data, str) else json.dumps(data)
        path.write_text(raw, encoding="utf-8")
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = rs.main(["restriction_screen.py", str(path)])
    return code, out.getvalue(), err.getvalue()


def changed(base: dict, **fields) -> dict:
    p = copy.deepcopy(base)
    p.update(fields)
    return p


class SampleTests(unittest.TestCase):
    def test_sample_exit_and_summary(self):
        code, out, _ = run(SAMPLE)
        self.assertEqual(code, 1)
        self.assertIn("6 provisions; 5 screened, 1 not screened; "
                      "4 with findings; 12 findings.", " ".join(out.split()))

    def test_sample_p1_findings(self):
        _, results = rs.evaluate(copy.deepcopy(SAMPLE))
        p1 = [t for t, _, _ in results[0]["findings"]]
        self.assertEqual(p1, ["LAW", "LAW", "AIM", "OVERSIGHT",
                              "TRANSPARENCY"])

    def test_sample_lines_fit_width(self):
        _, out, _ = run(SAMPLE)
        self.assertTrue(all(len(line) <= 78 for line in out.splitlines()))

    def test_privacy_not_screened(self):
        _, results = rs.evaluate(copy.deepcopy(SAMPLE))
        self.assertIsNone(results[5]["findings"])
        self.assertEqual(results[4]["findings"], [])


class ScreenTests(unittest.TestCase):
    def test_clean_file_exits_zero(self):
        code, out, _ = run(doc(CLEAN_POWER, CLEAN_OFFENCE))
        self.assertEqual(code, 0)
        self.assertIn("0 with findings; 0 findings.", " ".join(out.split()))

    def test_law_screen(self):
        self.assertEqual(tags(changed(CLEAN_OFFENCE,
                                      undefined_terms=["false"])), ["LAW"])
        self.assertEqual(tags(changed(CLEAN_OFFENCE,
                                      discretion="unfettered")), ["LAW"])

    def test_aim_screen(self):
        self.assertEqual(tags(changed(CLEAN_OFFENCE, aims=[])), ["AIM"])
        self.assertEqual(tags(changed(CLEAN_OFFENCE,
                                      aims=["image_of_the_state"])), ["AIM"])
        every = list(rs.PERMITTED_AIMS)
        self.assertEqual(tags(changed(CLEAN_OFFENCE, aims=every)), [])

    def test_scope_screen(self):
        for scope in ("site", "service", "network"):
            self.assertEqual(tags(changed(CLEAN_POWER, scope=scope)),
                             ["SCOPE"])

    def test_oversight_screen(self):
        executive = changed(CLEAN_POWER, decided_by="executive")
        self.assertEqual(tags(executive), ["OVERSIGHT"])
        self.assertEqual(tags(changed(executive, review_days=7)), [])
        self.assertEqual(tags(changed(executive, review_days=8)),
                         ["OVERSIGHT"])
        self.assertEqual(tags(changed(executive, review_days=0),
                              max_days=0), [])
        body = changed(CLEAN_POWER, decided_by="independent_body")
        self.assertEqual(tags(body), [])

    def test_transparency_screen(self):
        self.assertEqual(tags(changed(CLEAN_POWER, public_reporting=False)),
                         ["TRANSPARENCY"])

    def test_defamation_screen(self):
        libel = changed(CLEAN_OFFENCE, category="defamation",
                        requires_incitement=False)
        self.assertEqual(tags(changed(libel, imprisonment_max_years=0)), [])
        self.assertEqual(tags(changed(libel, imprisonment_max_years=0.5)),
                         ["DEFAMATION"])

    def test_blasphemy_screen(self):
        insult = changed(CLEAN_OFFENCE, category="religious_insult")
        self.assertEqual(tags(insult), [])
        self.assertEqual(tags(changed(insult, requires_incitement=False)),
                         ["BLASPHEMY"])


class InvalidInputTests(unittest.TestCase):
    def assertInvalid(self, data):
        code, out, err = run(data)
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertTrue(err.startswith("error:"))

    def test_bad_json_and_missing_file(self):
        self.assertInvalid("{not json")
        err = io.StringIO()
        with redirect_stdout(io.StringIO()), redirect_stderr(err):
            self.assertEqual(rs.main(["x", "/no/such/file.json"]), 2)

    def test_structure_errors(self):
        self.assertInvalid(doc())
        self.assertInvalid(doc(CLEAN_POWER, CLEAN_POWER))
        self.assertInvalid(doc(CLEAN_POWER, max_days=-1))
        blank = doc(CLEAN_POWER)
        blank["instrument"] = " "
        self.assertInvalid(blank)

    def test_field_errors(self):
        bad = [
            changed(CLEAN_POWER, kind="rule"),
            changed(CLEAN_POWER, right="speech"),
            changed(CLEAN_POWER, scope="page"),
            changed(CLEAN_POWER, decided_by="minister"),
            changed(CLEAN_POWER, review_days=True),
            changed(CLEAN_POWER, review_days=-1),
            changed(CLEAN_POWER, review_days=1.5),
            changed(CLEAN_POWER, public_reporting="no"),
            changed(CLEAN_POWER, undefined_terms=[" "]),
            changed(CLEAN_POWER, aims="public_order"),
            changed(CLEAN_OFFENCE, category="sedition"),
            changed(CLEAN_OFFENCE, imprisonment_max_years=True),
            changed(CLEAN_OFFENCE, imprisonment_max_years=-1),
            changed(CLEAN_OFFENCE, requires_incitement=None),
        ]
        for provision in bad:
            with self.subTest(provision=provision):
                self.assertInvalid(doc(provision))

    def test_wrong_argument_count(self):
        err = io.StringIO()
        with redirect_stdout(io.StringIO()), redirect_stderr(err):
            self.assertEqual(rs.main(["restriction_screen.py"]), 2)
        self.assertIn("usage:", err.getvalue())


if __name__ == "__main__":
    unittest.main()
