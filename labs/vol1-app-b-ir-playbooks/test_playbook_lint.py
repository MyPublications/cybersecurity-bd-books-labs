"""Unit tests for playbook_lint.py (Python 3 standard library only)."""

from __future__ import annotations

import contextlib
import io
import json
import unittest
from pathlib import Path

import playbook_lint as pl

HERE = Path(__file__).resolve().parent
BIB = HERE.parent.parent / "references.bib"
PHASES = ["detection_analysis", "containment", "evidence_preservation", "eradication"]


def step(phase: str, owner: str = "Analyst", key: str = "k") -> dict:
    return {"phase": phase, "action": "x", "owner": owner, "source_key": key}


class LintTests(unittest.TestCase):
    def test_complete_ordered_playbook_passes(self) -> None:
        playbook = {"id": "P", "steps": [step(p) for p in PHASES]}
        self.assertEqual(pl.lint_playbook(playbook, PHASES, {"k"}), [])

    def test_missing_phase_reported(self) -> None:
        playbook = {"id": "P", "steps": [step(p) for p in PHASES[:-1]]}
        self.assertIn("P: missing phase 'eradication'", pl.lint_playbook(playbook, PHASES, {"k"}))

    def test_eradication_before_evidence_is_flagged(self) -> None:
        order = ["detection_analysis", "containment", "eradication", "evidence_preservation"]
        findings = pl.lint_playbook({"id": "P", "steps": [step(p) for p in order]}, PHASES, {"k"})
        self.assertIn("P: eradication precedes evidence preservation", findings)
        self.assertIn("P: phases out of order", findings)

    def test_owner_and_citation_required(self) -> None:
        steps = [step(p) for p in PHASES]
        steps[0] = step(PHASES[0], owner="")
        steps[1] = step(PHASES[1], key="missing")
        findings = pl.lint_playbook({"id": "P", "steps": steps}, PHASES, {"k"})
        self.assertIn("P step 1: no owner", findings)
        self.assertIn("P step 2: unknown source key 'missing'", findings)


class DeadlineTests(unittest.TestCase):
    regimes = [
        {"id": "BB-72H", "applies_to": ["FIN"], "anchor": "occurred_at", "hours": 72},
        {"id": "CIRT-6H", "applies_to": ["GOV"], "anchor": "noticed_at", "hours": 6},
        {"id": "PDPA", "applies_to": ["ANY_PERSONAL_DATA"], "anchor": "regulations", "hours": None},
    ]

    def test_regime_selection_by_sector_and_personal_data(self) -> None:
        incident = {"sector": "FIN", "personal_data_breach": True}
        ids = [r["id"] for r in pl.applicable_regimes(incident, self.regimes)]
        self.assertEqual(ids, ["BB-72H", "PDPA"])
        ids = [r["id"] for r in pl.applicable_regimes({"sector": "GOV"}, self.regimes)]
        self.assertEqual(ids, ["CIRT-6H"])

    def test_deadline_anchors(self) -> None:
        incident = {
            "occurred_at": "2026-12-18T02:10:00+06:00",
            "noticed_at": "2026-12-19T08:00:00+06:00",
        }
        self.assertTrue(pl.deadline_for(incident, self.regimes[0]).startswith("2026-12-21T02:10+06:00"))
        self.assertTrue(pl.deadline_for(incident, self.regimes[1]).startswith("2026-12-19T14:00+06:00"))
        self.assertIn("none located", pl.deadline_for(incident, self.regimes[2]))

    def test_naive_timestamp_rejected(self) -> None:
        with self.assertRaises(ValueError):
            pl.deadline_for({"noticed_at": "2026-12-19T08:00:00"}, self.regimes[1])


class RepositoryDatasetTests(unittest.TestCase):
    def test_shipped_playbooks_lint_clean(self) -> None:
        with contextlib.redirect_stdout(io.StringIO()):
            code = pl.main(
                ["prog", str(HERE / "playbooks.json"), str(HERE / "sample_incidents.json"), str(BIB)]
            )
        self.assertEqual(code, 0)

    def test_every_playbook_has_all_required_phases(self) -> None:
        data = json.loads((HERE / "playbooks.json").read_text(encoding="utf-8"))
        for playbook in data["playbooks"]:
            phases = [s["phase"] for s in playbook["steps"]]
            self.assertEqual(phases, data["required_phases"], playbook["id"])


if __name__ == "__main__":
    unittest.main()
