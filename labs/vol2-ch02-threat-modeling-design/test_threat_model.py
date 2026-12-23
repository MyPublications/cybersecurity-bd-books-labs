"""Unit tests for threat_model.py (standard library only)."""
from __future__ import annotations

import copy
import json
import unittest
from pathlib import Path

import threat_model as tm

HERE = Path(__file__).resolve().parent
MODEL = json.loads((HERE / "ekyc_dfd.json").read_text(encoding="utf-8"))


class ChartTests(unittest.TestCase):
    def test_stride_per_element_chart(self) -> None:
        self.assertEqual(tm.THREATS_BY_TYPE["data_flow"], ("T", "I", "D"))
        self.assertEqual(tm.THREATS_BY_TYPE["data_store"], ("T", "I", "D"))
        self.assertEqual(tm.THREATS_BY_TYPE["process"], tm.STRIDE)
        self.assertEqual(tm.THREATS_BY_TYPE["interactor"], ("S", "R"))


class EnumerationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.nodes, self.flows = tm.load_model(MODEL)

    def test_fixture_threat_count(self) -> None:
        # 2 interactors x 2 + 3 processes x 6 + 2 stores x 3 + 9 flows x 3
        self.assertEqual(len(tm.enumerate_threats(self.nodes, self.flows)), 55)

    def test_crossings_use_trust_zones(self) -> None:
        self.assertEqual(tm.crossing_flows(self.nodes, self.flows),
                         ["F2", "F3", "F4", "F5", "F9"])

    def test_unprotected_requires_both_auth_and_encryption(self) -> None:
        self.assertTrue(tm.unprotected({"authenticated": True, "encrypted": False}))
        self.assertTrue(tm.unprotected({}))
        self.assertFalse(tm.unprotected({"authenticated": True, "encrypted": True}))


class RuleTests(unittest.TestCase):
    def test_fixture_flags_write_only_audit_log(self) -> None:
        nodes, flows = tm.load_model(MODEL)
        self.assertEqual(tm.rule_violations(nodes, flows),
                         ["D2: data store is never read (magic sink)"])

    def test_flow_without_process_is_flagged(self) -> None:
        model = copy.deepcopy(MODEL)
        model["flows"].append({"id": "F10", "source": "E1", "target": "D1"})
        nodes, flows = tm.load_model(model)
        self.assertIn("F10: data moves without a process (E1 -> D1)",
                      tm.rule_violations(nodes, flows))

    def test_unknown_flow_endpoint_rejected(self) -> None:
        model = copy.deepcopy(MODEL)
        model["flows"][0]["target"] = "P9"
        with self.assertRaises(tm.ModelError):
            tm.load_model(model)

    def test_duplicate_ids_rejected(self) -> None:
        model = copy.deepcopy(MODEL)
        model["flows"][0]["id"] = "P1"
        with self.assertRaises(tm.ModelError):
            tm.load_model(model)


class MitigationTests(unittest.TestCase):
    def test_mitigation_for_inapplicable_threat_rejected(self) -> None:
        model = copy.deepcopy(MODEL)
        # Data flows have no Spoofing threat in the STRIDE-per-element chart.
        model["mitigations"]["F2"]["S"] = {"status": "implemented", "control": "x"}
        nodes, flows = tm.load_model(model)
        with self.assertRaises(tm.ModelError):
            tm.mitigation_lookup(model, tm.enumerate_threats(nodes, flows))

    def test_bad_status_rejected(self) -> None:
        model = copy.deepcopy(MODEL)
        model["mitigations"]["P2"]["S"]["status"] = "done"
        nodes, flows = tm.load_model(model)
        with self.assertRaises(tm.ModelError):
            tm.mitigation_lookup(model, tm.enumerate_threats(nodes, flows))


class EndToEndTests(unittest.TestCase):
    def test_fixture_findings(self) -> None:
        lines, findings = tm.run(MODEL)
        self.assertTrue(findings)
        self.assertIn("Implemented mitigations: 48/55 (87.3%)", lines)
        self.assertIn("Open threats: 7 (boundary-crossing flows first)", lines)
        self.assertTrue(lines[lines.index("Open threats: 7 (boundary-crossing flows first)") + 1]
                        .startswith("  F9  T"))

    def test_planned_mitigation_does_not_count(self) -> None:
        model = copy.deepcopy(MODEL)
        model["mitigations"]["E1"]["S"]["status"] = "implemented"
        lines, _ = tm.run(model)
        self.assertIn("Implemented mitigations: 49/55 (89.1%)", lines)

    def test_fully_mitigated_model_is_clean(self) -> None:
        model = copy.deepcopy(MODEL)
        model["flows"].append({"id": "F10", "source": "D2", "target": "P3",
                               "data": "audit review"})
        model["flows"][8].update({"authenticated": True, "encrypted": True})
        nodes, flows = tm.load_model(model)
        model["mitigations"] = {
            eid: {letter: {"status": "implemented", "control": "c"}
                  for letter in tm.THREATS_BY_TYPE[tm.element_type(eid, nodes)]}
            for eid in list(nodes) + list(flows)
        }
        lines, findings = tm.run(model)
        self.assertFalse(findings)
        self.assertEqual(lines[-1], "Result: NO FINDINGS")


if __name__ == "__main__":
    unittest.main()
