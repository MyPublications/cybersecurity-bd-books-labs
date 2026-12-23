"""Tests for directory_check.py (Lab B.1)."""
from __future__ import annotations

import copy
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import directory_check as dc  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
FIXTURE = os.path.join(HERE, "directory.json")


def entry(acronym: str = "ALPHA", **changes: object) -> dict:
    """Return a clean fictional entry with optional changes."""
    base = {"acronym": acronym, "name": "Alpha Board (fictional)",
            "kind": "agency", "status": "active", "parent": None,
            "replaced_by": None, "basis": ["key_one"],
            "role": "Keeps a fictional register.",
            "chapters": ["V3C1"], "as_of": "2026-11-01"}
    base.update(changes)
    return base


def directory(*entries: dict, **changes: object) -> dict:
    """Return a clean fictional directory holding the given entries."""
    base = {"title": "Test directory (fictional)", "reviewed": "2026-12-01",
            "max_age_months": 12,
            "volumes": {"1": {"chapters": 7, "appendices": "ABC"},
                        "3": {"chapters": 8, "appendices": "ABC"}},
            "known_keys": ["key_one", "key_two"],
            "entries": list(entries) or [entry()]}
    base.update(changes)
    return base


class Runner(unittest.TestCase):
    """Helpers that write a file and run the checker on it."""

    def run_on(self, data: object) -> tuple[int, str, str]:
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "d.json")
            with open(path, "w", encoding="utf-8") as handle:
                if isinstance(data, str):
                    handle.write(data)
                else:
                    json.dump(data, handle)
            out, err = io.StringIO(), io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                code = dc.main(["directory_check.py", path])
        return code, out.getvalue(), err.getvalue()

    def tags(self, data: dict) -> list[str]:
        code, out, _ = self.run_on(data)
        found = [line.split("]")[0].lstrip(" [")
                 for line in out.splitlines()
                 if line.startswith("     [")]
        self.assertEqual(code, 1 if found else 0)
        return found


class TestFixture(Runner):

    def test_sample_findings(self) -> None:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = dc.main(["directory_check.py", FIXTURE])
        self.assertEqual(code, 1)
        text = out.getvalue()
        for tag in dc.FINDING_TAGS:
            self.assertEqual(text.count(f"[{tag}]"), 1, tag)
        self.assertIn("Summary: 12 entries, 9 with findings; 9 findings.",
                      text)
        self.assertIn("Entries last checked before 2025-12-01 are stale.",
                      text)
        self.assertIn("[UNKNOWN-KEY] 'bd_csa_2025'", text)
        self.assertIn("last checked 2025-06-10, before the cut-off "
                      "2025-12-01.", text)
        self.assertTrue(all(len(line) <= 78 for line in text.splitlines()))

    def test_fixture_fixed_is_clean(self) -> None:
        with open(FIXTURE, encoding="utf-8") as handle:
            data = json.load(handle)
        fixed = copy.deepcopy(data)
        rows = fixed["entries"]
        rows[0]["basis"][0] = "bd_csa_2026"
        rows[2]["role"] = rows[2]["role"].split(";")[0] + "."
        rows[8]["parent"] = None
        rows[4]["status"] = "historic"
        rows[5]["chapters"][-1] = "V3C2"
        rows[7]["as_of"] = "2026-11-01"
        del rows[9]
        rows[9]["basis"] = ["tbs_basis_jan_2025"]
        rows[10]["chapters"] = ["V3C1"]
        self.assertEqual(self.tags(fixed), [])
        _, out, _ = self.run_on(fixed)
        self.assertIn("Summary: 11 entries. Findings: none.", out)


class TestFindings(Runner):

    def test_clean(self) -> None:
        self.assertEqual(self.tags(directory()), [])

    def test_no_basis(self) -> None:
        self.assertEqual(self.tags(directory(entry(basis=[]))),
                         ["NO-BASIS"])

    def test_unknown_key(self) -> None:
        data = directory(entry(basis=["key_one", "key_three"]))
        self.assertEqual(self.tags(data), ["UNKNOWN-KEY"])

    def test_contact_kinds(self) -> None:
        for text, kind in (("Write to desk@example.org.", "e-mail"),
                           ("See http://example.org/a.", "web"),
                           ("See www.example.org.", "web"),
                           ("Call +880 0000 000000.", "phone"),
                           ("Call 0000-000000.", "phone"),
                           ("Call 123 4567.", "phone")):
            _, out, _ = self.run_on(directory(entry(role=text)))
            self.assertIn("[CONTACT] the role", out, text)
            self.assertIn(kind, out, text)
        _, out, _ = self.run_on(directory(entry(
            name="Desk www.example.org")))
        self.assertIn("[CONTACT] the name holds a web address", out)

    def test_not_contact(self) -> None:
        for text in ("Formed on 2025-08-11 under s.5(1).",
                     "Act No. 81 of 2026; 23 positions; 3,153 replies.",
                     "Memo 56.00.0000.036 of 15 April 2024.",
                     "Rooms 12 34 and 5-6.",
                     "Code 123 456.",
                     "Items 1 - 2 - 3 - 4 - 5 - 6 - 7."):
            self.assertEqual(self.tags(directory(entry(role=text))), [],
                             text)

    def test_duplicate_ignores_case(self) -> None:
        data = directory(entry("ALPHA"), entry("Alpha"))
        _, out, _ = self.run_on(data)
        self.assertEqual(self.tags(data), ["DUPLICATE"])
        self.assertIn("'Alpha' is used by an earlier entry", out)
        data = directory(entry("Alpha"), entry("ALPHA"))
        self.assertEqual(self.tags(data), ["DUPLICATE"])

    def test_links(self) -> None:
        good = directory(entry("ALPHA", parent="beta"), entry("BETA"))
        self.assertEqual(self.tags(good), [])
        bad = directory(entry("ALPHA", parent="GAMMA"))
        self.assertEqual(self.tags(bad), ["UNKNOWN-LINK"])
        gone = directory(entry("ALPHA", status="historic",
                               replaced_by="GAMMA"))
        _, out, _ = self.run_on(gone)
        self.assertIn("replaced_by 'GAMMA'", out)

    def test_superseded(self) -> None:
        for status in ("active", "interim"):
            data = directory(entry("ALPHA", status=status,
                                   replaced_by="BETA"), entry("BETA"))
            self.assertEqual(self.tags(data), ["SUPERSEDED"])
        data = directory(entry("ALPHA", status="historic",
                               replaced_by="BETA"), entry("BETA"))
        self.assertEqual(self.tags(data), [])

    def test_chapters(self) -> None:
        self.assertEqual(self.tags(directory(entry(chapters=[]))),
                         ["NO-CHAPTER"])
        for chapter in ("V3C9", "V3C0", "V2C1", "V3D", "V3", "v3c1",
                        "V3C1A", "V1C8"):
            data = directory(entry(chapters=[chapter]))
            self.assertEqual(self.tags(data), ["UNKNOWN-CHAPTER"], chapter)
        for chapter in ("V3C8", "V1C1", "V1C7", "V3A", "V3C"):
            data = directory(entry(chapters=[chapter]))
            self.assertEqual(self.tags(data), [], chapter)

    def test_stale_boundary(self) -> None:
        self.assertEqual(self.tags(directory(entry(as_of="2025-12-01"))),
                         [])
        self.assertEqual(self.tags(directory(entry(as_of="2025-11-30"))),
                         ["STALE"])
        self.assertEqual(self.tags(directory(entry(as_of="2025-11-30"),
                                             max_age_months=13)), [])

    def test_singular_summary(self) -> None:
        _, out, _ = self.run_on(directory(entry(basis=[])))
        self.assertIn("Summary: 1 entries, 1 with findings; 1 finding.",
                      out)
        self.assertIn("1 chapter\n", out)


class TestHelpers(unittest.TestCase):

    def test_cut_off(self) -> None:
        self.assertEqual(dc.cut_off(date(2026, 12, 1), 12),
                         date(2025, 12, 1))
        self.assertEqual(dc.cut_off(date(2026, 3, 31), 1),
                         date(2026, 2, 28))
        self.assertEqual(dc.cut_off(date(2024, 3, 31), 1),
                         date(2024, 2, 29))
        self.assertEqual(dc.cut_off(date(2026, 1, 15), 1),
                         date(2025, 12, 15))
        self.assertEqual(dc.cut_off(date(2026, 12, 31), 36),
                         date(2023, 12, 31))

    def test_chapter_exists(self) -> None:
        volumes = {3: (8, "ABC")}
        self.assertTrue(dc.chapter_exists("V3C8", volumes))
        self.assertFalse(dc.chapter_exists("V3C9", volumes))
        self.assertTrue(dc.chapter_exists("V3B", volumes))
        self.assertFalse(dc.chapter_exists("V3D", volumes))


class TestInputErrors(Runner):

    def assert_error(self, data: object, text: str) -> None:
        code, out, err = self.run_on(data)
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertIn(text, err)

    def test_file_errors(self) -> None:
        self.assert_error("{not json", "bad JSON")
        self.assert_error([], "must hold a JSON object")
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = dc.main(["directory_check.py"])
        self.assertEqual(code, 2)
        self.assertIn("usage:", err.getvalue())
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = dc.main(["x", os.path.join(HERE, "no-such.json")])
        self.assertEqual(code, 2)
        self.assertIn("cannot read", err.getvalue())

    def test_top_level(self) -> None:
        self.assert_error(directory(extra=1), "unknown key 'extra'")
        data = directory()
        del data["reviewed"]
        self.assert_error(data, "missing key 'reviewed'")
        self.assert_error(directory(title="x" * 61), "longer than 60")
        self.assert_error(directory(title=" "), "'title' must be")
        self.assert_error(directory(reviewed="2026-02-30"),
                          "not a real date")
        self.assert_error(directory(reviewed="1 Dec 2026"), "YYYY-MM-DD")
        for months in (0, 37, True, 6.5):
            self.assert_error(directory(max_age_months=months),
                              "'max_age_months'")
        self.assert_error(directory(known_keys=["Bad-Key"]),
                          "not a citation key")
        self.assert_error(directory(entries=[]), "1 to 80 entries")
        self.assert_error(directory(entries=[entry()] * 81),
                          "1 to 80 entries")

    def test_volumes(self) -> None:
        for volumes, text in (
                ({}, "non-empty"),
                ({"0": {"chapters": 1, "appendices": ""}}, "bad volume"),
                ({"1": {"chapters": 1}}, "needs 'chapters'"),
                ({"1": {"chapters": 1, "appendices": "", "x": 1}},
                 "needs 'chapters'"),
                ({"1": {"chapters": 0, "appendices": ""}}, "1 to 20"),
                ({"1": {"chapters": 21, "appendices": ""}}, "1 to 20"),
                ({"1": {"chapters": True, "appendices": ""}}, "1 to 20"),
                ({"1": {"chapters": 2, "appendices": "ab"}}, "capitals")):
            self.assert_error(directory(volumes=volumes), text)

    def test_entries(self) -> None:
        self.assert_error(directory(entries=["x"]), "must be an object")
        self.assert_error(directory(entry(colour="red")),
                          "unknown key 'colour'")
        bad = entry()
        del bad["as_of"]
        self.assert_error(directory(bad), "missing key 'as_of'")
        for acronym in ("", "1AB", "A" * 13, "A B", 7):
            self.assert_error(directory(entry(acronym)), "'acronym'")
        self.assert_error(directory(entry(name="n" * 61)), "longer than")
        self.assert_error(directory(entry(role="r" * 201)), "longer than")
        self.assert_error(directory(entry(kind="club")), "'kind'")
        self.assert_error(directory(entry(status="dead")), "'status'")
        self.assert_error(directory(entry(parent="not ok")), "'parent'")
        self.assert_error(directory(entry(replaced_by=3)),
                          "'replaced_by'")
        self.assert_error(directory(entry(basis="key_one")), "'basis'")
        self.assert_error(directory(entry(chapters=[3])), "'chapters'")
        self.assert_error(directory(entry(as_of="2026-12-02")),
                          "after the review date")


if __name__ == "__main__":
    unittest.main()
