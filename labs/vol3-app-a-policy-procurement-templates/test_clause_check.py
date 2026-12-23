"""Tests for clause_check.py (Lab A.1). Standard library only."""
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

import clause_check as cc  # noqa: E402

LIBRARY = json.loads((HERE / "templates.json").read_text(encoding="utf-8"))
TENDER = json.loads((HERE / "tender.json").read_text(encoding="utf-8"))

CLEAN = {
    "document": "Clean policy draft (fictional)",
    "kind": "policy-draft",
    "profiles": ["test-engagement", "reporting-rule", "strategy-annex"],
    "clauses": [
        {"template": "L-AUTH", "params": {
            "signatory": "The CISO of Heron Bank (fictional)",
            "authority": "owner of the bank's internet banking systems",
            "targets": ["ib.heron.example"],
            "assets": ["ib.heron.example", "api.heron.example"],
            "exclusions": ["the payment switch"],
            "window_start": "2030-04-01T09:00+06:00",
            "window_end": "2030-04-05T18:00+06:00",
            "allowed": ["web application testing"],
            "prohibited": ["denial of service", "social engineering"],
            "data_rules": "no customer data leaves the bank",
            "owner_permission": "not needed: every target is the bank's"}},
        {"template": "L-REPORT", "params": {
            "recipient": "the National CERT", "hours": 6,
            "follow_up_days": 14, "zone": "+06:00"}},
        {"template": "L-INDICATOR", "params": {
            "name": "CII audits completed", "definition": "share of "
            "declared CII that completed an external audit in the year",
            "baseline": "0%", "baseline_month": "2027-06",
            "target": "100%", "target_month": "2029-06",
            "source": "audit reports", "owner": "the agency",
            "monitor": "an independent evaluator"}},
        {"template": "L-PACKAGE", "params": {
            "name": "lab recognition scheme", "owner": "the agency",
            "funding": "revenue budget", "months": 12,
            "waits_for": ["the rules"], "deadline": "2029-03"}},
    ],
}


def run(library: object, document: object) -> tuple[int, str, str]:
    """Write both files, run main, return code and streams."""
    with tempfile.TemporaryDirectory() as tmp:
        paths = []
        for name, data in (("t.json", library), ("d.json", document)):
            path = os.path.join(tmp, name)
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(data, handle)
            paths.append(path)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(err):
            code = cc.main(["clause_check.py", *paths])
    return code, out.getvalue(), err.getvalue()


def tags(text: str) -> list[str]:
    """Return the finding tags in printed order."""
    found = []
    for line in text.splitlines():
        word = line[2:16].strip()
        if line.startswith("  ") and word in cc.FINDING_TAGS:
            found.append(word)
    return found


def flat(text: str) -> str:
    """Return the text with all runs of whitespace collapsed."""
    return " ".join(text.split())


def clause(doc: dict, tid: str) -> dict:
    """Return the params of the first clause using a template."""
    for item in doc["clauses"]:
        if item["template"] == tid:
            return item["params"]
    raise KeyError(tid)


def template(lib: dict, tid: str) -> dict:
    """Return one template from a library dict."""
    for item in lib["templates"]:
        if item["id"] == tid:
            return item
    raise KeyError(tid)


class SampleTests(unittest.TestCase):
    """The sample tender gives the appendix's printed result."""

    def setUp(self) -> None:
        self.code, self.out, self.err = run(LIBRARY, TENDER)

    def test_findings_and_exit(self) -> None:
        self.assertEqual(self.code, 1)
        self.assertEqual(self.err, "")
        self.assertEqual(tags(self.out), [
            "ABSENT", "NOT-IN-FORCE", "MISSING", "EXTRA", "UNFILLED",
            "RANGE", "RANGE", "CHOICE", "ALONE"])
        self.assertIn("Summary: 7 clauses, 6 with findings; 9 findings.",
                      self.out)

    def test_messages(self) -> None:
        text = flat(self.out)
        for words in (
                "P-ESCROW (Source-code escrow) is required by the profiles",
                "[6] P-PREFERENCE margin = 20; allowed 0 to 15 for goods",
                "[5] P-OVERSIGHT notify_hours still reads '[N]'",
                "[3] P-CONFORMITY accepted offers only supplier "
                "declaration (risk high)",
                "[1] P-SUPPORT years = 0; allowed 1 to 10"):
            self.assertIn(words, text)

    def test_rendering_keeps_holes_visible(self) -> None:
        text = flat(self.out)
        self.assertIn("on {notice_days} days' notice", text)
        self.assertIn("not less than 0 years", text)
        self.assertIn("accepts the following evidence: supplier "
                      "declaration.", text)

    def test_output_width(self) -> None:
        for line in self.out.splitlines():
            self.assertLessEqual(len(line), 78, line)


class RuleTests(unittest.TestCase):
    """Each rule fires on its own condition and not otherwise."""

    def test_clean_policy_draft(self) -> None:
        code, out, _ = run(LIBRARY, CLEAN)
        self.assertEqual(code, 0, out)
        self.assertIn("Findings: none", out)
        self.assertIn("Summary: 4 clauses, 0 with findings; 0 findings.",
                      out)
        self.assertIn("within 6 hours of detecting it", flat(out))
        self.assertIn("read at UTC+06:00", flat(out))
        self.assertIn("denial of service and social engineering",
                      flat(out))

    def test_works_cap_is_seven_and_a_half(self) -> None:
        doc = copy.deepcopy(TENDER)
        clause(doc, "P-PREFERENCE").update(category="works", margin=7.5)
        _, out, _ = run(LIBRARY, doc)
        self.assertNotIn("P-PREFERENCE margin", flat(out))
        self.assertIn("margin of 7.5 percent for works", flat(out))
        clause(doc, "P-PREFERENCE")["margin"] = 8
        _, out, _ = run(LIBRARY, doc)
        self.assertIn("margin = 8; allowed 0 to 7.5 for works", flat(out))
        clause(doc, "P-PREFERENCE")["category"] = "goods"
        clause(doc, "P-PREFERENCE")["margin"] = 15.0
        _, out, _ = run(LIBRARY, doc)
        self.assertIn("margin of 15 percent for goods", flat(out))
        self.assertNotIn("P-PREFERENCE margin", flat(out))

    def test_alone_only_when_high_and_alone(self) -> None:
        doc = copy.deepcopy(TENDER)
        clause(doc, "P-CONFORMITY")["risk"] = "standard"
        self.assertNotIn("ALONE", tags(run(LIBRARY, doc)[1]))
        doc = copy.deepcopy(TENDER)
        clause(doc, "P-CONFORMITY")["accepted"] = [
            "supplier declaration", "accredited test report"]
        self.assertNotIn("ALONE", tags(run(LIBRARY, doc)[1]))
        clause(doc, "P-CONFORMITY")["accepted"] = ["vendor letter"]
        _, out, _ = run(LIBRARY, doc)
        self.assertIn("accepted includes 'vendor letter'", flat(out))

    def test_proposal_allowed_in_policy_draft(self) -> None:
        doc = copy.deepcopy(TENDER)
        doc["kind"] = "policy-draft"
        self.assertNotIn("NOT-IN-FORCE", tags(run(LIBRARY, doc)[1]))

    def test_repeated_and_absent(self) -> None:
        doc = copy.deepcopy(CLEAN)
        doc["clauses"].append(copy.deepcopy(doc["clauses"][1]))
        _, out, _ = run(LIBRARY, doc)
        self.assertIn("[5] L-REPORT is already used above", flat(out))
        doc = copy.deepcopy(CLEAN)
        doc["clauses"].pop(0)
        _, out, _ = run(LIBRARY, doc)
        self.assertEqual(tags(out), ["ABSENT"])

    def test_order_rules(self) -> None:
        doc = copy.deepcopy(CLEAN)
        clause(doc, "L-AUTH")["window_end"] = "2030-04-01T08:59+05:00"
        _, out, _ = run(LIBRARY, doc)
        self.assertNotIn("ORDER", tags(out))
        clause(doc, "L-AUTH")["window_end"] = "2030-04-01T09:00+06:00"
        _, out, _ = run(LIBRARY, doc)
        self.assertIn("[1] L-AUTH window_end is not after window_start",
                      flat(out))
        doc = copy.deepcopy(CLEAN)
        clause(doc, "L-INDICATOR")["target_month"] = "2027-06"
        self.assertIn("ORDER", tags(run(LIBRARY, doc)[1]))

    def test_time_month_offset_values(self) -> None:
        doc = copy.deepcopy(CLEAN)
        clause(doc, "L-AUTH")["window_start"] = "2030-04-01T09:00"
        clause(doc, "L-INDICATOR")["baseline_month"] = "2027-6"
        clause(doc, "L-REPORT")["zone"] = "+15:00"
        _, out, _ = run(LIBRARY, doc)
        self.assertEqual(tags(out), ["INVALID", "INVALID", "INVALID"])
        self.assertIn("must be an ISO 8601 time with a UTC offset",
                      flat(out))
        clause(doc, "L-REPORT")["zone"] = "+05:60"
        self.assertIn("must be an offset", flat(run(LIBRARY, doc)[1]))

    def test_types_and_lengths(self) -> None:
        doc = copy.deepcopy(CLEAN)
        clause(doc, "L-REPORT")["hours"] = True
        clause(doc, "L-PACKAGE")["waits_for"] = []
        clause(doc, "L-INDICATOR")["name"] = "x" * 61
        clause(doc, "L-AUTH")["targets"] = ["y" * 61]
        _, out, _ = run(LIBRARY, doc)
        text = flat(out)
        self.assertIn("hours must be a whole number", text)
        self.assertIn("waits_for must be a non-empty list of text", text)
        self.assertIn("name is longer than 60 characters", text)
        self.assertIn("targets has an item longer than 60", text)

    def test_placeholders(self) -> None:
        for bad in ("TBD", "{buyer}", "XXX days", ["ok", "[target]"]):
            doc = copy.deepcopy(CLEAN)
            clause(doc, "L-AUTH")["exclusions"] = (
                bad if isinstance(bad, list) else [bad])
            self.assertEqual(tags(run(LIBRARY, doc)[1]), ["UNFILLED"], bad)

    def test_percent_type(self) -> None:
        doc = copy.deepcopy(TENDER)
        clause(doc, "P-PREFERENCE")["margin"] = "10"
        self.assertIn("margin must be a number", flat(run(LIBRARY, doc)[1]))


class InputTests(unittest.TestCase):
    """Malformed files exit with code 2 and a message."""

    def assert_rejected(self, lib: object, doc: object, words: str) -> None:
        code, out, err = run(lib, doc)
        self.assertEqual(code, 2, err)
        self.assertEqual(out, "")
        self.assertIn(words, err)

    def test_library_text_and_params_agree(self) -> None:
        lib = copy.deepcopy(LIBRARY)
        template(lib, "P-SUPPORT")["text"] += " {spare}"
        self.assert_rejected(lib, TENDER, "undeclared {spare}")
        lib = copy.deepcopy(LIBRARY)
        template(lib, "P-EVIDENCE")["params"] = {
            "x": {"type": "int", "min": 1, "max": 2}}
        self.assert_rejected(lib, TENDER, "parameter x not in text")

    def test_library_fields(self) -> None:
        cases = (
            ("basis", [], "basis must list citation keys"),
            ("status", "draft", "status must be usable or proposal"),
            ("id", "P-support", "bad id"),
        )
        for key, value, words in cases:
            lib = copy.deepcopy(LIBRARY)
            template(lib, "P-SUPPORT")[key] = value
            self.assert_rejected(lib, TENDER, words)
        lib = copy.deepcopy(LIBRARY)
        lib["templates"].append(copy.deepcopy(lib["templates"][0]))
        self.assert_rejected(lib, TENDER, "duplicate id")
        lib = copy.deepcopy(LIBRARY)
        lib["profiles"]["product"].append("P-NOPE")
        self.assert_rejected(lib, TENDER, "lists an unknown template")

    def test_library_rules(self) -> None:
        lib = copy.deepcopy(LIBRARY)
        template(lib, "P-SUPPORT")["params"]["years"] = {"type": "number"}
        self.assert_rejected(lib, TENDER, "needs a known type")
        lib = copy.deepcopy(LIBRARY)
        template(lib, "P-SUPPORT")["params"]["years"]["min"] = 11
        self.assert_rejected(lib, TENDER, "min above max")
        lib = copy.deepcopy(LIBRARY)
        template(lib, "P-VULN")["params"]["severity"]["choices"] = []
        self.assert_rejected(lib, TENDER, "needs a list of choices")
        lib = copy.deepcopy(LIBRARY)
        template(lib, "L-AUTH")["after"] = [["window_start", "nope"]]
        self.assert_rejected(lib, TENDER, "bad 'after' pair")

    def test_document_fields(self) -> None:
        cases = (
            ("kind", "contract", "kind must be tender or policy-draft"),
            ("profiles", ["catering"], "unknown profile 'catering'"),
            ("clauses", [], "clauses must be a non-empty list"),
            ("document", "z" * 61, "longer than 60"),
            ("document", "   ", "document must be a non-empty string"),
        )
        for key, value, words in cases:
            doc = copy.deepcopy(TENDER)
            doc[key] = value
            self.assert_rejected(LIBRARY, doc, words)
        doc = copy.deepcopy(TENDER)
        doc["clauses"][0]["template"] = "P-NOPE"
        self.assert_rejected(LIBRARY, doc, "unknown template 'P-NOPE'")

    def test_files_and_usage(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "t.json")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("[oops")
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                self.assertEqual(cc.main(["x", path, path]), 2)
                self.assertEqual(cc.main(["x", path + ".none", path]), 2)
                self.assertEqual(cc.main(["x", path]), 2)
        text = err.getvalue()
        self.assertIn("bad JSON", text)
        self.assertIn("cannot read", text)
        self.assertIn("usage", text)


if __name__ == "__main__":
    unittest.main()
