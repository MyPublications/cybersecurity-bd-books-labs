#!/usr/bin/env python3
"""Unit tests for firewall_policy_audit.py (Vol. 1, Ch. 5)."""

from __future__ import annotations

import importlib.util
import io
import pathlib
import sys
import unittest
from contextlib import redirect_stdout

HERE = pathlib.Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location(
    "firewall_policy_audit", HERE / "firewall_policy_audit.py"
)
mod = importlib.util.module_from_spec(_spec)
sys.modules["firewall_policy_audit"] = mod
_spec.loader.exec_module(mod)


def _clean_rules() -> list[mod.FirewallRule]:
    return [
        mod.FirewallRule("FW-1", "INTERNET", "DMZ", "TCP", 443, "ALLOW", "1.3", "Web ingress", 15),
        mod.FirewallRule("FW-2", "DMZ", "APP", "TCP", 8443, "ALLOW", "1.2", "API ingress", 30),
        mod.FirewallRule("FW-3", "APP", "DATA", "TCP", 5432, "ALLOW", "1.2", "DB access", 45),
        mod.FirewallRule("FW-4", "MGMT", "APP", "TCP", 22, "ALLOW", None, "Bastion SSH", 10),
        mod.FirewallRule("FW-99", "ANY", "ANY", "ANY", 0, "DENY", None, "Default deny", 10),
    ]


class FirewallPolicyAuditTests(unittest.TestCase):
    ZONES = ["INTERNET", "DMZ", "APP", "DATA", "MGMT"]

    def test_clean_policy_has_zero_findings(self):
        findings, ratio, pairs = mod.audit_policy(self.ZONES, _clean_rules())
        self.assertEqual(findings, [])
        self.assertEqual(len(pairs), 4)
        self.assertAlmostEqual(ratio, 4 / 20)

    def test_missing_default_deny_flagged(self):
        rules = _clean_rules()[:-1]
        findings, _, _ = mod.audit_policy(self.ZONES, rules)
        self.assertIn("ARCH-01", [f.check_id for f in findings])

    def test_internet_to_app_bypass_flagged(self):
        rules = [
            mod.FirewallRule("FW-BAD", "INTERNET", "APP", "TCP", 8443, "ALLOW", "1.3", "Bypass", 5),
            mod.FirewallRule("FW-99", "ANY", "ANY", "ANY", 0, "DENY", None, "Default deny", 5),
        ]
        findings, _, _ = mod.audit_policy(self.ZONES, rules)
        self.assertIn("ARCH-02", [f.check_id for f in findings])

    def test_admin_port_from_dmz_flagged(self):
        rules = [
            mod.FirewallRule("FW-DB", "DMZ", "DATA", "TCP", 5432, "ALLOW", "1.2", "Direct DB", 5),
            mod.FirewallRule("FW-99", "ANY", "ANY", "ANY", 0, "DENY", None, "Default deny", 5),
        ]
        findings, _, _ = mod.audit_policy(self.ZONES, rules)
        self.assertIn("ARCH-03", [f.check_id for f in findings])

    def test_cleartext_telnet_flagged(self):
        rules = [
            mod.FirewallRule("FW-TEL", "MGMT", "APP", "TCP", 23, "ALLOW", None, "Legacy", 5),
            mod.FirewallRule("FW-99", "ANY", "ANY", "ANY", 0, "DENY", None, "Default deny", 5),
        ]
        findings, _, _ = mod.audit_policy(self.ZONES, rules)
        self.assertIn("ARCH-04", [f.check_id for f in findings])

    def test_legacy_tls_1_0_flagged(self):
        rules = [
            mod.FirewallRule("FW-TLS", "INTERNET", "DMZ", "TCP", 443, "ALLOW", "1.0", "Old TLS", 5),
            mod.FirewallRule("FW-99", "ANY", "ANY", "ANY", 0, "DENY", None, "Default deny", 5),
        ]
        findings, _, _ = mod.audit_policy(self.ZONES, rules)
        self.assertIn("ARCH-05", [f.check_id for f in findings])

    def test_missing_justification_and_stale_review_flagged(self):
        rules = [
            mod.FirewallRule("FW-GOV", "DMZ", "APP", "TCP", 8443, "ALLOW", "1.2", "   ", 120),
            mod.FirewallRule("FW-99", "ANY", "ANY", "ANY", 0, "DENY", None, "Default deny", 5),
        ]
        findings, _, _ = mod.audit_policy(self.ZONES, rules)
        ids = [f.check_id for f in findings]
        self.assertIn("ARCH-06", ids)
        self.assertIn("ARCH-07", ids)

    def test_fewer_than_two_zones_rejected(self):
        with self.assertRaises(ValueError):
            mod.audit_policy(["ONLY_ONE"], _clean_rules())

    def test_cli_output_on_sample_policy(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = mod.main([str(HERE / "sample_firewall_policy.json")])
        out = buf.getvalue()
        self.assertEqual(rc, 0)
        self.assertIn("ARCH-02", out)
        self.assertIn("ARCH-03", out)
        self.assertIn("ARCH-04", out)
        self.assertIn("ARCH-05", out)
        self.assertIn("Total findings            : 7", out)
        self.assertIn("6/20 = 0.300 (30.0%)", out)


if __name__ == "__main__":
    unittest.main()
