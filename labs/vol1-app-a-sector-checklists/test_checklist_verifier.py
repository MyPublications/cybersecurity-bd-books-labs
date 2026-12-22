"""Unit tests for checklist_verifier.py (Python 3 standard library only)."""

from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

import checklist_verifier as cv

HERE = Path(__file__).resolve().parent
BIB = HERE.parent.parent / "references.bib"


def item(**overrides: str) -> dict:
    base = {
        "id": "T-01",
        "sector": "SME",
        "csf_function": "PR",
        "control": "Example control",
        "source_key": "known_key",
        "clause": "1.1",
        "pdf_page": "1",
    }
    base.update(overrides)
    return base


class ValidationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.sectors = {"SME": "Small and medium enterprises"}

    def test_valid_item_passes(self) -> None:
        items, errors = cv.validate({"sectors": self.sectors, "items": [item()]}, {"known_key"})
        self.assertEqual(errors, [])
        self.assertEqual(len(items), 1)

    def test_unknown_citation_key_is_error(self) -> None:
        _, errors = cv.validate({"sectors": self.sectors, "items": [item()]}, set())
        self.assertIn("not in references.bib", errors[0])

    def test_invalid_function_duplicate_and_sector(self) -> None:
        data = {
            "sectors": self.sectors,
            "items": [item(), item(csf_function="XX", sector="ZZZ")],
        }
        _, errors = cv.validate(data, {"known_key"})
        joined = "\n".join(errors)
        self.assertIn("duplicate id", joined)
        self.assertIn("invalid CSF function", joined)
        self.assertIn("unknown sector", joined)

    def test_missing_field_is_error(self) -> None:
        _, errors = cv.validate(
            {"sectors": self.sectors, "items": [item(clause="")]}, {"known_key"}
        )
        self.assertIn("missing field(s) clause", errors[0])


class CoverageAndScoringTests(unittest.TestCase):
    def test_coverage_counts_and_gaps(self) -> None:
        items = [cv.ChecklistItem("A", "SME", "PR", "k"), cv.ChecklistItem("B", "SME", "RS", "k")]
        table = cv.coverage(items, {"SME": "x"})
        self.assertEqual(table["SME"]["PR"], 1)
        self.assertEqual(table["SME"]["DE"], 0)

    def test_assessment_scoring(self) -> None:
        items = [cv.ChecklistItem(f"G-{n}", "GOV", "PR", "k") for n in range(4)]
        scores, errors = cv.score_assessment(
            {"G-0": "yes", "G-1": "partial", "G-2": "no", "G-3": "yes"}, items
        )
        self.assertEqual(errors, [])
        self.assertAlmostEqual(scores["GOV"][0], 2.5 / 4)

    def test_assessment_rejects_unknown_item_and_answer(self) -> None:
        items = [cv.ChecklistItem("G-0", "GOV", "PR", "k")]
        _, errors = cv.score_assessment({"G-0": "maybe", "X-9": "yes"}, items)
        self.assertEqual(len(errors), 2)


class RepositoryDatasetTests(unittest.TestCase):
    def test_shipped_dataset_cites_only_known_keys(self) -> None:
        data = json.loads((HERE / "sector_checklists.json").read_text(encoding="utf-8"))
        _, errors = cv.validate(data, cv.load_bib_keys(BIB))
        self.assertEqual(errors, [])

    def test_cli_exit_code_on_bad_dataset(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.json"
            bad.write_text(
                json.dumps({"sectors": {"SME": "x"}, "items": [item(source_key="nope")]}),
                encoding="utf-8",
            )
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(cv.main(["prog", str(bad), str(BIB)]), 1)


if __name__ == "__main__":
    unittest.main()
