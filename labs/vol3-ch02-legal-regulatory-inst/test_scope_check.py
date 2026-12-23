"""Tests for scope_check.py (standard library unittest)."""
from __future__ import annotations

import copy
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import scope_check as sc

HERE = Path(__file__).resolve().parent
SAMPLE = json.loads((HERE / "engagement.json").read_text(encoding="utf-8"))

AUTH = {
    "id": "T-1", "client": "Test client", "signatory_role": "Owner",
    "signatory_controls": ["10.0.0.0/24", "app.test", "2001:db8::/64"],
    "targets": ["10.0.0.0/28", "app.test", "2001:db8::/64"],
    "excluded": ["10.0.0.9"],
    "window": {"start": "2026-12-01T09:00:00+06:00",
               "end": "2026-12-01T18:00:00+06:00"},
    "allowed_techniques": ["port_scan", "web_app_test"],
    "prohibited_techniques": ["denial_of_service"],
    "data_rules": {"max_records_viewed": 5,
                   "may_retain_personal_data": False},
}
ACTION = {"id": "X1", "time": "2026-12-01T10:00:00+06:00",
          "target": "10.0.0.4", "technique": "port_scan",
          "records_viewed": 0, "personal_data_retained": False}


def doc(*actions: dict, **auth_changes) -> dict:
    auth = copy.deepcopy(AUTH)
    auth.update(auth_changes)
    return {"authorisation": auth,
            "actions": [copy.deepcopy(a) for a in actions] or [ACTION]}


def act(**changes) -> dict:
    a = copy.deepcopy(ACTION)
    a.update(changes)
    return a


def tags(action: dict, **auth_changes) -> list[str]:
    _, _, results = sc.evaluate(doc(action, **auth_changes))
    return [tag for tag, _ in results[0]["findings"]]


def run(data) -> tuple[int, str, str]:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "in.json"
        raw = data if isinstance(data, str) else json.dumps(data)
        path.write_text(raw, encoding="utf-8")
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = sc.main(["scope_check.py", str(path)])
    return code, out.getvalue(), err.getvalue()


class SampleTests(unittest.TestCase):
    def test_sample_exit_and_summary(self):
        code, out, _ = run(SAMPLE)
        self.assertEqual(code, 1)
        self.assertIn("9 actions; 2 within the written conditions, 7 "
                      "outside; 1 authorisation finding(s).",
                      " ".join(out.split()))

    def test_sample_tags(self):
        _, auth, results = sc.evaluate(copy.deepcopy(SAMPLE))
        self.assertEqual(len(auth), 1)
        self.assertIn("198.51.100.20 is listed", auth[0])
        got = {r["id"]: [t for t, _ in r["findings"]] for r in results}
        self.assertEqual(got, {
            "A1": [], "A2": [], "A3": ["EXCLUDED"], "A4": ["TIME"],
            "A5": ["TARGET"], "A6": ["DATA", "DATA"], "A7": ["PROHIBITED"],
            "A8": ["TECHNIQUE"], "A9": ["OWNER"]})

    def test_sample_lines_fit_width(self):
        _, out, _ = run(SAMPLE)
        self.assertTrue(all(len(line) <= 78 for line in out.splitlines()))


class CheckTests(unittest.TestCase):
    def test_clean_run_exits_zero(self):
        code, out, _ = run(doc(ACTION, act(id="X2", target="APP.test",
                                            technique="Web_App_Test")))
        self.assertEqual(code, 0)
        self.assertIn("every target is controlled", out)

    def test_window_edges_and_offsets(self):
        self.assertEqual(tags(act(time="2026-12-01T09:00:00+06:00")), [])
        self.assertEqual(tags(act(time="2026-12-01T18:00:00+06:00")), [])
        self.assertEqual(tags(act(time="2026-12-01T12:00:00+00:00")), [])
        self.assertEqual(tags(act(time="2026-12-01T12:00:01+00:00")),
                         ["TIME"])
        self.assertEqual(tags(act(time="2026-12-01T03:00:00+00:00")), [])
        self.assertEqual(tags(act(time="2026-12-01T08:59:59+06:00")),
                         ["TIME"])

    def test_time_message_shows_window_offset(self):
        _, _, results = sc.evaluate(doc(act(time="2026-12-01T13:00:00Z")))
        message = results[0]["findings"][0][1]
        self.assertIn("(2026-12-01T19:00:00+06:00)", message)

    def test_targets(self):
        self.assertEqual(tags(act(target="10.0.0.15")), [])
        self.assertEqual(tags(act(target="10.0.0.16")), ["TARGET"])
        self.assertEqual(tags(act(target="10.0.0.9")), ["EXCLUDED"])
        self.assertEqual(tags(act(target="other.test")), ["TARGET"])
        self.assertEqual(tags(act(target="2001:db8::5")), [])
        self.assertEqual(tags(act(target="2001:db9::5")), ["TARGET"])

    def test_excluded_network_and_message(self):
        _, _, results = sc.evaluate(doc(act(target="10.0.0.9")))
        self.assertEqual(results[0]["findings"][0][1],
                         "10.0.0.9 is explicitly excluded")
        self.assertEqual(tags(act(target="10.0.0.3"),
                              excluded=["10.0.0.0/30"]), ["EXCLUDED"])

    def test_owner(self):
        changes = {"targets": ["10.0.0.0/28", "198.51.100.7"]}
        self.assertEqual(tags(act(target="198.51.100.7"), **changes),
                         ["OWNER"])
        _, auth, _ = sc.evaluate(doc(ACTION, **changes))
        self.assertEqual(len(auth), 1)
        wider = {"targets": ["10.0.0.0/23"]}
        _, auth, _ = sc.evaluate(doc(ACTION, **wider))
        self.assertEqual(len(auth), 1)

    def test_authorisation_case_ignored(self):
        changes = {"allowed_techniques": ["PORT_SCAN"],
                   "targets": ["App.Test", "10.0.0.0/28"],
                   "signatory_controls": ["APP.TEST", "10.0.0.0/24"]}
        self.assertEqual(tags(act(), **changes), [])
        self.assertEqual(tags(act(target="app.test"), **changes), [])

    def test_authorisation_finding_alone_exits_one(self):
        code, out, _ = run(doc(ACTION,
                               targets=["10.0.0.0/28", "198.51.100.7"]))
        self.assertEqual(code, 1)
        self.assertIn("[AUTH] 198.51.100.7 is listed", out)

    def test_techniques(self):
        self.assertEqual(tags(act(technique="denial_of_service")),
                         ["PROHIBITED"])
        self.assertEqual(tags(act(technique="phishing")), ["TECHNIQUE"])

    def test_data_rules(self):
        self.assertEqual(tags(act(records_viewed=5)), [])
        self.assertEqual(tags(act(records_viewed=6)), ["DATA"])
        self.assertEqual(tags(act(personal_data_retained=True)), ["DATA"])
        rules = dict(AUTH["data_rules"], may_retain_personal_data=True)
        self.assertEqual(tags(act(personal_data_retained=True),
                              data_rules=rules), [])


class InvalidInputTests(unittest.TestCase):
    def assertInvalid(self, data):
        code, out, err = run(data)
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertTrue(err.startswith("error:"))

    def test_bad_json_and_arguments(self):
        self.assertInvalid("[1,")
        err = io.StringIO()
        with redirect_stdout(io.StringIO()), redirect_stderr(err):
            self.assertEqual(sc.main(["scope_check.py"]), 2)
            self.assertEqual(sc.main(["x", "/no/such/file.json"]), 2)
        self.assertIn("usage:", err.getvalue())

    def test_authorisation_errors(self):
        bad = [
            {"targets": []},
            {"targets": ["10.0.0.1/24"]},
            {"targets": ["10.0.0.300"]},
            {"excluded": [" "]},
            {"allowed_techniques": ["port_scan", "denial_of_service"]},
            {"window": {"start": "2026-12-01T09:00:00",
                        "end": "2026-12-01T18:00:00+06:00"}},
            {"window": {"start": "2026-12-01T18:00:00+06:00",
                        "end": "2026-12-01T18:00:00+06:00"}},
            {"window": {"start": "yesterday",
                        "end": "2026-12-01T18:00:00+06:00"}},
            {"data_rules": {"max_records_viewed": -1,
                            "may_retain_personal_data": False}},
            {"data_rules": {"max_records_viewed": True,
                            "may_retain_personal_data": False}},
            {"data_rules": {"max_records_viewed": 5,
                            "may_retain_personal_data": "no"}},
            {"client": ""},
        ]
        for changes in bad:
            with self.subTest(changes=changes):
                self.assertInvalid(doc(ACTION, **changes))

    def test_action_errors(self):
        bad = [
            act(time="2026-12-01T10:00:00"),
            act(target="10.0.0.0/33"),
            act(records_viewed=-1),
            act(records_viewed=1.5),
            act(personal_data_retained=0),
            act(technique=" "),
        ]
        for action in bad:
            with self.subTest(action=action):
                self.assertInvalid(doc(action))
        self.assertInvalid(doc(ACTION, ACTION))
        empty = doc(ACTION)
        empty["actions"] = []
        self.assertInvalid(empty)


if __name__ == "__main__":
    unittest.main()
