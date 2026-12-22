#!/usr/bin/env python3
"""Unit tests for soc_triage_sla.py (Vol. 1, Ch. 4)."""

from __future__ import annotations

import importlib.util
import io
import pathlib
import sys
import unittest
from contextlib import redirect_stdout

HERE = pathlib.Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("soc_triage_sla", HERE / "soc_triage_sla.py")
mod = importlib.util.module_from_spec(_spec)
sys.modules["soc_triage_sla"] = mod
_spec.loader.exec_module(mod)


class IncidentMetricsTests(unittest.TestCase):
    def test_on_time_incident(self):
        rec = mod.IncidentRecord(
            "INC-T1",
            "On time",
            "High",
            "2026-05-10T09:00:00+06:00",
            "2026-05-10T11:30:00+06:00",
            "2026-05-10T14:00:00+06:00",
            "2026-05-11T10:00:00+06:00",
        )
        m = mod.evaluate_incident(rec)
        self.assertAlmostEqual(m.detect_hours, 2.5)
        self.assertAlmostEqual(m.contain_hours, 2.5)
        self.assertAlmostEqual(m.report_from_occur_hours, 25.0)
        self.assertAlmostEqual(m.sla_delta_hours, 47.0)
        self.assertEqual(m.sla_status, "ON-TIME")

    def test_breached_after_timely_detection(self):
        rec = mod.IncidentRecord(
            "INC-T2",
            "Late report",
            "Critical",
            "2026-05-18T22:00:00+06:00",
            "2026-05-19T10:00:00+06:00",
            "2026-05-19T18:00:00+06:00",
            "2026-05-22T09:00:00+06:00",
        )
        m = mod.evaluate_incident(rec)
        self.assertAlmostEqual(m.detect_hours, 12.0)
        self.assertAlmostEqual(m.report_from_occur_hours, 83.0)
        self.assertEqual(m.sla_status, "BREACHED")

    def test_breached_before_detection(self):
        rec = mod.IncidentRecord(
            "INC-T3",
            "Holiday blind spot",
            "Critical",
            "2026-05-26T20:00:00+06:00",
            "2026-05-30T10:00:00+06:00",
            "2026-05-30T16:00:00+06:00",
            "2026-05-30T20:00:00+06:00",
        )
        m = mod.evaluate_incident(rec)
        self.assertAlmostEqual(m.detect_hours, 86.0)
        self.assertAlmostEqual(m.contain_hours, 6.0)
        self.assertEqual(m.sla_status, "BREACHED BEFORE DETECTION")

    def test_naive_timestamp_rejected(self):
        rec = mod.IncidentRecord(
            "INC-BAD",
            "Missing TZ",
            "High",
            "2026-05-10T09:00:00",
            "2026-05-10T10:00:00+06:00",
            "2026-05-10T11:00:00+06:00",
            "2026-05-10T12:00:00+06:00",
        )
        with self.assertRaises(ValueError):
            mod.evaluate_incident(rec)

    def test_inverted_timestamps_rejected(self):
        rec = mod.IncidentRecord(
            "INC-INV",
            "Detect before occur",
            "High",
            "2026-05-10T10:00:00+06:00",
            "2026-05-10T09:00:00+06:00",
            "2026-05-10T11:00:00+06:00",
            "2026-05-10T12:00:00+06:00",
        )
        with self.assertRaises(ValueError):
            mod.evaluate_incident(rec)


class StaffingFloorTests(unittest.TestCase):
    def test_single_seat_default_floor_is_5(self):
        self.assertEqual(mod.compute_fte_floor(1, 40.0, 0.15), 5)

    def test_two_seats_default_floor_is_10(self):
        self.assertEqual(mod.compute_fte_floor(2, 40.0, 0.15), 10)

    def test_zero_leave_single_seat_is_5(self):
        self.assertEqual(mod.compute_fte_floor(1, 40.0, 0.0), 5)

    def test_invalid_leave_fraction_rejected(self):
        with self.assertRaises(ValueError):
            mod.compute_fte_floor(1, 40.0, 1.0)


class CliIntegrationTests(unittest.TestCase):
    def test_sample_incidents_cli_output(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = mod.main([str(HERE / "sample_incidents.json")])
        out = buf.getvalue()
        self.assertEqual(rc, 0)
        self.assertIn("1/3 within 72h SLA", out)
        self.assertIn("Mean Time to Detect (MTTD): 33.5 hours", out)
        self.assertIn("Mean Time to Contain(MTTR): 5.5 hours", out)
        self.assertIn("5 FTEs", out)


if __name__ == "__main__":
    unittest.main()
