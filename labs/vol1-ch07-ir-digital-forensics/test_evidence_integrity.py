"""Unit tests for evidence_integrity.py (Python 3 standard library only)."""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

import evidence_integrity as ei

BST = timezone(timedelta(hours=6))
T0 = datetime(2026, 12, 16, 10, 0, tzinfo=BST)


def make_item(custody: list[ei.CustodyTransfer]) -> ei.EvidenceItem:
    return ei.EvidenceItem(
        evidence_id="EV-T",
        path="x.bin",
        sha256="0" * 64,
        acquired_by="analyst",
        acquired_at=T0,
        custody=custody,
    )


class HashTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        (self.base / "x.bin").write_bytes(b"evidence")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_sha256_matches_hashlib_reference(self) -> None:
        expected = hashlib.sha256(b"evidence").hexdigest()
        self.assertEqual(ei.sha256_file(self.base / "x.bin"), expected)

    def test_verified_mismatch_and_missing(self) -> None:
        item = make_item([])
        item.sha256 = hashlib.sha256(b"evidence").hexdigest()
        self.assertEqual(ei.check_hash(item, self.base)[0], "VERIFIED")
        (self.base / "x.bin").write_bytes(b"evidence-tampered")
        self.assertEqual(ei.check_hash(item, self.base)[0], "MISMATCH")
        (self.base / "x.bin").unlink()
        self.assertEqual(ei.check_hash(item, self.base)[0], "MISSING")


class CustodyTests(unittest.TestCase):
    def test_intact_chain(self) -> None:
        item = make_item(
            [
                ei.CustodyTransfer(T0 + timedelta(minutes=5), "analyst", "locker", "store"),
                ei.CustodyTransfer(T0 + timedelta(days=1), "locker", "examiner", "checkout"),
            ]
        )
        self.assertEqual(ei.check_custody(item), ("INTACT", []))

    def test_holder_gap_is_broken(self) -> None:
        item = make_item(
            [
                ei.CustodyTransfer(T0 + timedelta(minutes=5), "analyst", "locker", "store"),
                ei.CustodyTransfer(T0 + timedelta(days=1), "examiner", "vendor", "ship"),
            ]
        )
        status, findings = ei.check_custody(item)
        self.assertEqual(status, "BROKEN")
        self.assertIn("holder was 'locker'", findings[0])

    def test_backdated_transfer_is_broken(self) -> None:
        item = make_item(
            [ei.CustodyTransfer(T0 - timedelta(minutes=1), "analyst", "locker", "store")]
        )
        status, findings = ei.check_custody(item)
        self.assertEqual(status, "BROKEN")
        self.assertIn("earlier than previous event", findings[0])

    def test_naive_timestamp_rejected(self) -> None:
        with self.assertRaises(ValueError):
            ei.parse_time("2026-12-16T10:00:00")


class VolatileOrderTests(unittest.TestCase):
    def test_recommended_order_has_no_inversions(self) -> None:
        volatile = [
            (name, T0 + timedelta(minutes=i))
            for i, name in enumerate(ei.SP800_86_VOLATILE_ORDER)
        ]
        self.assertEqual(ei.volatile_order_inversions(volatile)[:2], (0, 21))

    def test_reversed_order_maximises_inversions(self) -> None:
        volatile = [
            (name, T0 + timedelta(minutes=i))
            for i, name in enumerate(reversed(ei.SP800_86_VOLATILE_ORDER))
        ]
        self.assertEqual(ei.volatile_order_inversions(volatile)[:2], (21, 21))

    def test_unknown_artifacts_are_ignored(self) -> None:
        volatile = [("clipboard", T0), ("login_sessions", T0 + timedelta(minutes=1))]
        self.assertEqual(ei.volatile_order_inversions(volatile)[:2], (0, 0))


class EndToEndTests(unittest.TestCase):
    def test_clean_case_exits_zero(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "a.log").write_bytes(b"log line\n")
            case = {
                "case_id": "CASE-CLEAN",
                "items": [
                    {
                        "evidence_id": "EV-A",
                        "path": "a.log",
                        "sha256": hashlib.sha256(b"log line\n").hexdigest(),
                        "acquired_by": "analyst",
                        "acquired_at": "2026-12-16T10:00:00+06:00",
                        "custody": [],
                    }
                ],
                "volatile_collection": [],
            }
            (base / "case.json").write_text(json.dumps(case), encoding="utf-8")
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                exit_code = ei.main(["prog", str(base / "case.json")])
            self.assertEqual(exit_code, 0)
            self.assertIn("Result: ALL CHECKS PASSED", output.getvalue())

    def test_sample_case_reports_findings(self) -> None:
        sample = Path(__file__).resolve().parent / "case_file.json"
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            exit_code = ei.main(["prog", str(sample)])
        self.assertEqual(exit_code, 1)
        self.assertIn("EV-02", output.getvalue())
        self.assertIn("HASH=MISMATCH", output.getvalue())


if __name__ == "__main__":
    unittest.main()
