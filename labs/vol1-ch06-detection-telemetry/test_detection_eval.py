#!/usr/bin/env python3
"""Unit tests for detection_eval.py (Vol. 1, Ch. 6)."""

from __future__ import annotations

import importlib.util
import io
import pathlib
import sys
import unittest
from contextlib import redirect_stdout

HERE = pathlib.Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("detection_eval", HERE / "detection_eval.py")
mod = importlib.util.module_from_spec(_spec)
sys.modules["detection_eval"] = mod
_spec.loader.exec_module(mod)


class DetectionEvalTests(unittest.TestCase):
    def setUp(self):
        self.rules = mod.load_rules(HERE / "rules.json")

    def test_sample_stream_metrics(self):
        events = mod.load_jsonl(HERE / "sample_telemetry.jsonl")
        s = mod.evaluate_stream(self.rules, events)
        self.assertEqual((s.tp, s.fp, s.fn, s.tn), (3, 1, 1, 3))
        self.assertAlmostEqual(s.precision, 0.75)
        self.assertAlmostEqual(s.recall, 0.75)
        self.assertAlmostEqual(s.f1, 0.75)
        self.assertAlmostEqual(s.fpr, 0.25)
        self.assertEqual(s.incomplete_events, (("EVT-07", ("username",)),))

    def test_perfect_detection_has_f1_one(self):
        events = [
            {
                "event_id": "E1",
                "event_source": "web-01",
                "service": "process_audit",
                "timestamp": "2026-12-15T10:00:00+06:00",
                "username": "www-data",
                "src_ip": "1.2.3.4",
                "dst_ip": "10.0.0.1",
                "parent": "www-data",
                "command": "whoami",
                "label": "malicious",
            },
            {
                "event_id": "E2",
                "event_source": "app-01",
                "service": "process_audit",
                "timestamp": "2026-12-15T10:01:00+06:00",
                "username": "ops",
                "src_ip": "10.0.0.2",
                "dst_ip": "10.0.0.1",
                "parent": "sshd",
                "command": "ls",
                "label": "benign",
            },
        ]
        s = mod.evaluate_stream(self.rules, events)
        self.assertEqual((s.tp, s.fp, s.fn, s.tn), (1, 0, 0, 1))
        self.assertAlmostEqual(s.f1, 1.0)
        self.assertEqual(s.incomplete_events, ())

    def test_invalid_label_rejected(self):
        events = [
            {
                "event_id": "E-BAD",
                "event_source": "web-01",
                "service": "process_audit",
                "timestamp": "2026-12-15T10:00:00+06:00",
                "username": "root",
                "src_ip": "1.2.3.4",
                "dst_ip": "10.0.0.1",
                "parent": "sshd",
                "command": "ls",
                "label": "unknown",
            }
        ]
        with self.assertRaises(ValueError):
            mod.evaluate_stream(self.rules, events)

    def test_empty_stream_rejected(self):
        with self.assertRaises(ValueError):
            mod.evaluate_stream(self.rules, [])

    def test_cli_output_on_sample(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = mod.main([str(HERE / "rules.json"), str(HERE / "sample_telemetry.jsonl")])
        out = buf.getvalue()
        self.assertEqual(rc, 0)
        self.assertIn("TP=3, FP=1, FN=1, TN=3", out)
        self.assertIn("Precision        : 0.750 (75.0%)", out)
        self.assertIn("EVT-07: missing username", out)


if __name__ == "__main__":
    unittest.main()
