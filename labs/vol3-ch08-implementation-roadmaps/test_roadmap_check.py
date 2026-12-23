"""Tests for roadmap_check.py (Lab 8.1). Standard library only."""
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

import roadmap_check as rc  # noqa: E402

SAMPLE = json.loads((HERE / "roadmap.json").read_text(encoding="utf-8"))


def run(data: object) -> tuple[int, str, str]:
    """Write data to a temp file, run main, return code and streams."""
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "r.json")
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(err):
            code = rc.main(["roadmap_check.py", path])
    return code, out.getvalue(), err.getvalue()


def tags(text: str) -> list[str]:
    """Return the finding tags in printed order."""
    found = []
    for line in text.splitlines():
        word = line[2:17].strip()
        if line.startswith("  ") and word in rc.FINDING_TAGS:
            found.append(word)
    return found


def flat(text: str) -> str:
    """Return the text with all runs of whitespace collapsed."""
    return " ".join(text.split())


def row(text: str, pid: str) -> list[str]:
    """Return the fields of one schedule row (the one with a float)."""
    for line in text.splitlines():
        fields = line.split()
        if len(fields) >= 7 and fields[0] == pid:
            return fields
    raise AssertionError(f"no row for {pid}")


def package(data: dict, pid: str) -> dict:
    """Return the package with this id from a roadmap dict."""
    for item in data["packages"]:
        if item["id"] == pid:
            return item
    raise KeyError(pid)


class SampleTests(unittest.TestCase):
    """The sample roadmap gives the chapter's printed result."""

    def setUp(self) -> None:
        self.code, self.out, self.err = run(SAMPLE)

    def test_findings_and_exit(self) -> None:
        self.assertEqual(self.code, 1)
        self.assertEqual(self.err, "")
        self.assertEqual(tags(self.out), [
            "NO-OWNER", "UNFUNDED", "HIDDEN-PREREQ", "LATE", "LATE",
            "LATE"])
        self.assertIn("Summary: 10 packages, span 36 months, 5 critical; "
                      "6 findings.", self.out)

    def test_schedule_rows(self) -> None:
        expected = {
            "rules": ("2027-07", "2028-03", "0"),
            "hours": ("2028-04", "2028-09", "12"),
            "labs": ("2028-04", "2029-03", "0"),
            "audit": ("2029-04", "2029-09", "0"),
            "guide": ("2027-07", "2028-02", "28"),
            "pilot": ("2027-07", "2028-06", "24"),
            "module": ("2027-07", "2027-12", "15"),
            "baseline": ("2028-01", "2028-06", "15"),
            "review": ("2029-10", "2029-12", "0"),
            "followup": ("2030-01", "2030-06", "0"),
        }
        for pid, (start, finish, slack) in expected.items():
            fields = row(self.out, pid)
            self.assertEqual(tuple(fields[4:7]), (start, finish, slack),
                             pid)

    def test_critical_path(self) -> None:
        self.assertIn("Critical (float 0), in order: rules > labs > "
                      "audit > review > followup", self.out)
        self.assertIn("Span: 36 months, 2027-07 to 2030-06", self.out)
        self.assertNotIn("Green Book", self.out)

    def test_messages(self) -> None:
        text = flat(self.out)
        self.assertIn("pilot needs pilot-guide from guide but does not "
                      "wait for it: pilot starts 2027-07, guide finishes "
                      "2028-02", text)
        self.assertIn("review finishes 2029-12, 12 months after its "
                      "deadline 2028-12", text)
        self.assertIn("module has no owner", text)
        self.assertIn("pilot has no funding source", text)

    def test_output_width(self) -> None:
        for line in self.out.splitlines():
            self.assertLessEqual(len(line), 78, line)


class ScheduleTests(unittest.TestCase):
    """Changes to the sample move the schedule as the method says."""

    def test_linking_hidden_prereq(self) -> None:
        data = copy.deepcopy(SAMPLE)
        package(data, "pilot")["after"] = ["guide"]
        code, out, _ = run(data)
        self.assertEqual(code, 1)
        self.assertNotIn("HIDDEN-PREREQ", tags(out))
        self.assertEqual(row(out, "pilot")[4:7],
                         ["2028-03", "2029-02", "16"])

    def test_indirect_ancestor_counts(self) -> None:
        # followup needs survey-module and waits for it through
        # review > baseline > module, so nothing is hidden.
        _, out, _ = run(SAMPLE)
        self.assertNotIn("followup needs", flat(out))

    def test_unsourced(self) -> None:
        data = copy.deepcopy(SAMPLE)
        package(data, "review")["needs"] = ["crisis-plan"]
        _, out, _ = run(data)
        self.assertIn("UNSOURCED", tags(out))
        self.assertIn("review needs crisis-plan, which no package "
                      "provides", flat(out))

    def test_slip_over_horizon_and_note(self) -> None:
        data = copy.deepcopy(SAMPLE)
        package(data, "rules")["months"] = 15
        code, out, _ = run(data)
        self.assertEqual(code, 1)
        self.assertIn("followup finishes 2030-12, 6 months after the "
                      "horizon 2030-06", flat(out))
        self.assertIn("Span: 42 months", out)
        self.assertIn("Green Book para 1.1.12", flat(out))
        self.assertIn("review finishes 2030-06, 18 months after its "
                      "deadline", flat(out))

    def test_deadline_boundary(self) -> None:
        data = copy.deepcopy(SAMPLE)
        package(data, "hours")["deadline"] = "2028-09"
        _, out, _ = run(data)
        self.assertNotIn("hours finishes", flat(out))
        package(data, "hours")["deadline"] = "2028-08"
        _, out, _ = run(data)
        self.assertIn("hours finishes 2028-09, 1 month after its "
                      "deadline 2028-08", flat(out))

    def test_horizon_boundary(self) -> None:
        data = copy.deepcopy(SAMPLE)
        data["horizon"] = "2030-05"
        _, out, _ = run(data)
        self.assertIn("followup finishes 2030-06, 1 month after the "
                      "horizon 2030-05", flat(out))
        self.assertIn("horizon 2030-05 (35 months)", out)

    def test_replanned_roadmap_is_clean(self) -> None:
        data = copy.deepcopy(SAMPLE)
        package(data, "rules")["months"] = 6
        package(data, "labs")["months"] = 9
        package(data, "pilot")["after"] = ["guide"]
        package(data, "pilot")["funding"] = "revenue"
        package(data, "module")["owner"] = "statistics"
        package(data, "review")["deadline"] = "2029-06"
        code, out, _ = run(data)
        self.assertEqual(code, 0)
        self.assertIn("Findings: none", out)
        self.assertIn("Summary: 10 packages, span 30 months", out)

    def test_review_without_audit(self) -> None:
        data = copy.deepcopy(SAMPLE)
        package(data, "review")["after"] = ["hours", "baseline"]
        _, out, _ = run(data)
        self.assertEqual(row(out, "review")[4:6], ["2028-10", "2028-12"])
        self.assertNotIn("review finishes", flat(out))
        self.assertIn("Critical (float 0), in order: rules > labs > "
                      "audit", out)
        self.assertIn("Span: 27 months", out)

    def test_month_labels_cross_years(self) -> None:
        index = rc.parse_month("2027-12", "t")
        self.assertEqual(rc.label(index + 1), "2028-01")
        self.assertEqual(rc.label(index - 11), "2027-01")


class InputTests(unittest.TestCase):
    """Malformed roadmaps exit with code 2 and a message."""

    def assert_rejected(self, data: object, words: str) -> None:
        code, out, err = run(data)
        self.assertEqual(code, 2, err)
        self.assertEqual(out, "")
        self.assertIn(words, err)

    def test_cycle(self) -> None:
        data = copy.deepcopy(SAMPLE)
        package(data, "rules")["after"] = ["review"]
        self.assert_rejected(data, "dependency cycle")

    def test_unknown_and_self_dependency(self) -> None:
        data = copy.deepcopy(SAMPLE)
        package(data, "hours")["after"] = ["rule"]
        self.assert_rejected(data, "unknown package 'rule'")
        data = copy.deepcopy(SAMPLE)
        package(data, "hours")["after"] = ["hours"]
        self.assert_rejected(data, "cannot wait for itself")

    def test_duplicate_id_and_tag(self) -> None:
        data = copy.deepcopy(SAMPLE)
        package(data, "hours")["id"] = "labs"
        self.assert_rejected(data, "duplicate package id 'labs'")
        data = copy.deepcopy(SAMPLE)
        package(data, "guide")["provides"] = ["agency-rules"]
        self.assert_rejected(data, "provided by both")

    def test_typo_key_and_missing_key(self) -> None:
        data = copy.deepcopy(SAMPLE)
        package(data, "hours")["afer"] = ["rules"]
        self.assert_rejected(data, "unknown key 'afer'")
        data = copy.deepcopy(SAMPLE)
        del package(data, "module")["owner"]
        self.assert_rejected(data, "missing owner")

    def test_months_values(self) -> None:
        for bad in (0, 61, True, 2.5, "6"):
            data = copy.deepcopy(SAMPLE)
            package(data, "guide")["months"] = bad
            self.assert_rejected(data, "months must be a whole number")
        data = copy.deepcopy(SAMPLE)
        package(data, "guide")["months"] = 60
        self.assertEqual(run(data)[0], 1)

    def test_month_format_and_order(self) -> None:
        for bad in ("2027-13", "2027-7", "27-07", "2027-071", 202707):
            data = copy.deepcopy(SAMPLE)
            data["start"] = bad
            self.assert_rejected(data, "start: month")
        data = copy.deepcopy(SAMPLE)
        data["horizon"] = "2027-06"
        self.assert_rejected(data, "horizon is before start")

    def test_text_limits(self) -> None:
        data = copy.deepcopy(SAMPLE)
        package(data, "guide")["name"] = "   "
        self.assert_rejected(data, "name must be a non-empty string")
        data = copy.deepcopy(SAMPLE)
        package(data, "guide")["name"] = "x" * 41
        self.assert_rejected(data, "name is longer than 40")
        data = copy.deepcopy(SAMPLE)
        package(data, "guide")["owner"] = "x" * 15
        self.assert_rejected(data, "owner is longer than 14")
        data = copy.deepcopy(SAMPLE)
        package(data, "guide")["funding"] = "x" * 9
        self.assert_rejected(data, "funding is longer than 8")

    def test_bad_ids_and_tags(self) -> None:
        data = copy.deepcopy(SAMPLE)
        package(data, "guide")["id"] = "Guide"
        self.assert_rejected(data, "bad id 'Guide'")
        data = copy.deepcopy(SAMPLE)
        package(data, "guide")["provides"] = ["Pilot guide"]
        self.assert_rejected(data, "bad tag")

    def test_list_fields(self) -> None:
        data = copy.deepcopy(SAMPLE)
        package(data, "hours")["after"] = "rules"
        self.assert_rejected(data, "after must be a list")
        data = copy.deepcopy(SAMPLE)
        package(data, "hours")["after"] = [1]
        self.assert_rejected(data, "after must list package ids")
        data = copy.deepcopy(SAMPLE)
        package(data, "hours")["after"] = ["rules", "rules"]
        self.assert_rejected(data, "repeated id in after")
        data = copy.deepcopy(SAMPLE)
        package(data, "hours")["needs"] = "agency-rules"
        self.assert_rejected(data, "needs must be a list")
        data = copy.deepcopy(SAMPLE)
        package(data, "hours")["needs"] = ["agency-rules"] * 2
        self.assert_rejected(data, "repeated tag in needs")

    def test_shapes(self) -> None:
        self.assert_rejected([SAMPLE], "top level must be an object")
        data = copy.deepcopy(SAMPLE)
        data["packages"].append(1)
        self.assert_rejected(data, "package 11: must be an object")
        data = copy.deepcopy(SAMPLE)
        data["packages"] = [
            {"id": f"p{n}", "name": "x", "owner": "o", "funding": "f",
             "months": 1, "after": []} for n in range(41)]
        self.assert_rejected(data, "more than 40 packages")
        data["packages"].pop()
        self.assertEqual(run(data)[0], 0)

    def test_unreadable_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "r.json")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("{not json")
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                self.assertEqual(rc.main(["x", path]), 2)
                self.assertEqual(rc.main(["x", path + ".none"]), 2)
        self.assertIn("bad JSON", err.getvalue())
        self.assertIn("cannot read", err.getvalue())

    def test_empty_and_usage(self) -> None:
        data = copy.deepcopy(SAMPLE)
        data["packages"] = []
        self.assert_rejected(data, "non-empty list")
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(rc.main(["roadmap_check.py"]), 2)
        self.assertIn("usage", err.getvalue())


if __name__ == "__main__":
    unittest.main()
