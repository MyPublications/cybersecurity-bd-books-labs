"""Unit tests for roadmap_matrix.py (Python 3 standard library only)."""

from __future__ import annotations

import contextlib
import io
import json
import unittest
from datetime import date
from pathlib import Path

import roadmap_matrix as rm

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
BIB = REPO / "references.bib"


def cert(cid: str, years: int | None, questions: int | None = 10, minutes: int | None = 20) -> dict:
    return {
        "id": cid,
        "experience_years": years,
        "questions": questions,
        "minutes": minutes,
        "english_retirement": None,
        "source_key": "k",
    }


class RetirementTests(unittest.TestCase):
    def test_status_boundaries(self) -> None:
        as_of = date(2026, 12, 22)
        self.assertEqual(rm.retirement_status("2026-12-22", as_of), "RETIRES TODAY")
        self.assertEqual(rm.retirement_status("2026-12-21", as_of), "RETIRED 1 day(s) ago")
        self.assertEqual(rm.retirement_status("2027-06-11", as_of), "RETIRING in 171 day(s)")
        self.assertTrue(rm.retirement_status("2028-12-22", as_of).startswith("active"))
        self.assertEqual(rm.retirement_status(None, as_of), "no date published")


class RoadmapTests(unittest.TestCase):
    def test_unstated_experience_sorts_last(self) -> None:
        order = [c["id"] for c in rm.roadmap([cert("C", None), cert("B", 4), cert("A", 0)])]
        self.assertEqual(order, ["A", "B", "C"])

    def test_minutes_per_question(self) -> None:
        self.assertEqual(rm.minutes_per_question(cert("A", 0, 85, 165)), "1.94")
        self.assertEqual(rm.minutes_per_question(cert("A", 0, None, None)), "n/a")


class ValidationTests(unittest.TestCase):
    def test_unknown_key_bad_function_and_missing_lab_path(self) -> None:
        tools = [{"name": "t", "csf_function": "XX", "source_key": "nope", "lab_path": "labs/missing"}]
        errors = rm.validate(tools, {"certifications": [cert("A", 0)]}, {"k"}, REPO)
        joined = "\n".join(errors)
        self.assertIn("unknown source key 'nope'", joined)
        self.assertIn("invalid CSF function", joined)
        self.assertIn("lab path not found", joined)

    def test_function_counts(self) -> None:
        counts = rm.function_counts([{"csf_function": "RS"}, {"csf_function": "RS"}])
        self.assertEqual(counts["RS"], 2)
        self.assertEqual(counts["RC"], 0)


class RepositoryDatasetTests(unittest.TestCase):
    def test_shipped_datasets_are_valid(self) -> None:
        with contextlib.redirect_stdout(io.StringIO()):
            code = rm.main(
                ["prog", str(HERE / "tools.json"), str(HERE / "certs.json"), str(BIB), "2026-12-22"]
            )
        self.assertEqual(code, 0)

    def test_every_book_lab_path_has_a_readme(self) -> None:
        tools = json.loads((HERE / "tools.json").read_text(encoding="utf-8"))["tools"]
        for tool in tools:
            if tool["lab_path"]:
                self.assertTrue((REPO / tool["lab_path"] / "README.md").is_file(), tool["name"])


if __name__ == "__main__":
    unittest.main()
