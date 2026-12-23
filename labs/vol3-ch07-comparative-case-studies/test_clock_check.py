"""Tests for clock_check.py (Lab 7.1). Standard library only."""
from __future__ import annotations

import contextlib
import copy
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import clock_check as cc  # noqa: E402

SAMPLE = json.loads((HERE / "incident.json").read_text(encoding="utf-8"))


def run(data: object) -> tuple[int, str, str]:
    """Write data to a temp file, run main, return code and streams."""
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "i.json")
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(err):
            code = cc.main(["clock_check.py", path])
    return code, out.getvalue(), err.getvalue()


def tags(text: str) -> list[str]:
    """Return the finding tags in printed order."""
    return [line.split("]")[0].split("[")[1]
            for line in text.splitlines() if line.startswith("  [")]


def flat(text: str) -> str:
    """Return the text with all runs of whitespace collapsed."""
    return " ".join(text.split())


def row(text: str, regime: str, step: str) -> str:
    """Return the table row of one step, spaces collapsed."""
    current = None
    for line in text.splitlines():
        if line and not line.startswith(" "):
            current = line.split()[0]
        elif current == regime and line.startswith(f"  {step} "):
            return " ".join(line.split())
    raise AssertionError(f"no row for {regime} {step}")


def one(hours: object = 6, anchor: str = "detected",
        sent: str | None = "2030-01-01T06:00+00:00",
        as_of: str = "2030-01-02T00:00+00:00") -> dict:
    """Build a one-regime, one-step incident detected at 00:00 UTC."""
    step = {"id": "report", "anchor": anchor, "hours": hours}
    if hours is None:
        step["wording"] = "promptly"
    data = {
        "incident": {"name": "Test", "occurred": "2029-12-31T00:00+00:00",
                     "detected": "2030-01-01T00:00+00:00", "as_of": as_of},
        "regimes": [{"id": "X", "country": "Testland", "rule": "Rule 1",
                     "zone": "+00:00", "steps": [step]}],
        "sent": []}
    if sent is not None:
        data["sent"].append({"regime": "X", "step": "report", "at": sent})
    return data


class SampleTests(unittest.TestCase):
    def test_sample_findings_and_exit(self) -> None:
        code, out, err = run(SAMPLE)
        self.assertEqual(code, 1)
        self.assertEqual(err, "")
        self.assertEqual(tags(out), [
            "UNTIMED", "EXPIRED-AT-DETECTION", "LATE", "UNTIMED", "LATE"])
        self.assertTrue(out.endswith("4 regimes, 6 steps, 4 with an hour;"
                                     " 5 findings.\n"))

    def test_sample_rows_in_local_time(self) -> None:
        _, out, _ = run(SAMPLE)
        self.assertEqual(row(out, "BD-BB", "report"),
                         "report 72h from occurred 05 Mar 01:00 "
                         "05 Mar 15:00 LATE 14h00m")
        self.assertEqual(row(out, "MY", "particulars"),
                         "particulars 6h from detected 05 Mar 17:00 "
                         "05 Mar 18:30 LATE 1h30m")
        self.assertEqual(row(out, "MY", "supplement"),
                         "supplement 336h from notify 19 Mar 12:40 - PENDING")
        self.assertEqual(row(out, "IN", "report"),
                         "report 6h from detected 05 Mar 14:30 "
                         "05 Mar 14:10 MET")
        self.assertIn("Detected  2030-03-05 03:00Z  (80h00m after "
                      "occurrence)", out)
        self.assertIn("ended 8h00m before detection", flat(out))

    def test_deadlines_sorted_in_utc(self) -> None:
        _, out, _ = run(SAMPLE)
        block = out.split("Deadlines in UTC\n")[1].split("\n\n")[0]
        self.assertEqual(block.splitlines(), [
            "  2030-03-04 19:00Z  BD-BB report",
            "  2030-03-05 09:00Z  IN report",
            "  2030-03-05 09:00Z  MY particulars",
            "  2030-03-19 04:40Z  MY supplement"])

    def test_output_width(self) -> None:
        _, out, _ = run(SAMPLE)
        for line in out.splitlines():
            self.assertLessEqual(len(line), 78, line)


class ClockTests(unittest.TestCase):
    def test_sent_at_deadline_is_met(self) -> None:
        code, out, _ = run(one(sent="2030-01-01T06:00+00:00"))
        self.assertEqual(code, 0)
        self.assertEqual(tags(out), [])
        self.assertIn("MET", row(out, "X", "report"))
        self.assertIn("1 regimes, 1 steps, 1 with an hour; 0 findings.",
                      out)

    def test_one_minute_late(self) -> None:
        code, out, _ = run(one(sent="2030-01-01T06:01+00:00"))
        self.assertEqual(code, 1)
        self.assertEqual(tags(out), ["LATE"])
        self.assertIn("LATE 0h01m", row(out, "X", "report"))

    def test_offsets_are_compared_in_utc(self) -> None:
        late = one(sent="2030-01-01T12:00+06:00")
        self.assertEqual(run(late)[0], 0)
        west = one(sent="2030-01-01T01:31-04:30")
        self.assertEqual(tags(run(west)[1]), ["LATE"])
        zulu = one(sent="2030-01-01T05:59Z")
        self.assertEqual(run(zulu)[0], 0)

    def test_local_display_negative_zone(self) -> None:
        data = one()
        data["regimes"][0]["zone"] = "-03:30"
        out = run(data)[1]
        self.assertEqual(row(out, "X", "report"),
                         "report 6h from detected 01 Jan 02:30 "
                         "01 Jan 02:30 MET")

    def test_not_sent_and_pending_boundary(self) -> None:
        at_due = one(sent=None, as_of="2030-01-01T06:00+00:00")
        code, out, _ = run(at_due)
        self.assertEqual(code, 1)
        self.assertEqual(tags(out), ["NOT-SENT"])
        self.assertIn("passed 0h00m before", flat(out))
        before = one(sent=None, as_of="2030-01-01T05:59+00:00")
        code, out, _ = run(before)
        self.assertEqual(code, 0)
        self.assertIn("PENDING", row(out, "X", "report"))

    def test_sample_not_sent_later(self) -> None:
        data = copy.deepcopy(SAMPLE)
        data["incident"]["as_of"] = "2030-03-20T00:00+06:00"
        out = run(data)[1]
        self.assertIn("NOT-SENT", row(out, "MY", "supplement"))
        self.assertIn("passed 13h20m before the as-of time", flat(out))
        self.assertEqual(tags(out).count("NOT-SENT"), 1)

    def test_expired_only_before_detection(self) -> None:
        data = one(anchor="occurred", hours=24,
                   sent="2030-01-01T01:00+00:00")
        self.assertEqual(tags(run(data)[1]), ["LATE"])
        data["regimes"][0]["steps"][0]["hours"] = 23
        self.assertEqual(tags(run(data)[1]),
                         ["EXPIRED-AT-DETECTION", "LATE"])

    def test_unknown_occurrence(self) -> None:
        data = copy.deepcopy(SAMPLE)
        data["incident"]["occurred"] = None
        code, out, _ = run(data)
        self.assertEqual(code, 1)
        self.assertIn("Occurred  unknown", out)
        self.assertNotIn("after occurrence)", out)
        self.assertEqual(tags(out),
                         ["UNTIMED", "NO-ANCHOR", "UNTIMED", "LATE"])
        self.assertEqual(row(out, "BD-BB", "report"),
                         "report 72h from occurred - 05 Mar 15:00 "
                         "NO-ANCHOR")
        self.assertNotIn("BD-BB report\n", out.split("UTC\n")[1])

    def test_untimed_messages(self) -> None:
        sent = run(one(hours=None, sent="2030-01-01T03:15+00:00"))[1]
        self.assertIn("\"promptly\" sets no hour; sent 3h15m after"
                      " detection, which the rule cannot judge.",
                      flat(sent))
        unsent = run(one(hours=None, sent=None))[1]
        self.assertIn("not sent 24h00m after detection.", flat(unsent))
        self.assertEqual(row(unsent, "X", "report"),
                         "report no hour - - UNTIMED")

    def test_waiting_for_anchor_step(self) -> None:
        data = copy.deepcopy(SAMPLE)
        data["sent"] = [s for s in data["sent"]
                        if (s["regime"], s["step"]) != ("MY", "notify")]
        out = run(data)[1]
        self.assertIn("WAITING", row(out, "MY", "supplement"))
        self.assertIn("MY notify: \"immediately\" sets no hour; not sent"
                      " 177h00m after detection.", flat(out))
        self.assertNotIn("MY supplement", out.split("UTC\n")[1])

    def test_untimed_after_unsent_step(self) -> None:
        data = one(sent=None)
        data["regimes"][0]["steps"].append(
            {"id": "later", "anchor": "report", "hours": None,
             "wording": "soon"})
        out = run(data)[1]
        self.assertIn("X later: \"soon\" sets no hour.", flat(out))

    def test_untimed_after_sent_step(self) -> None:
        data = one(sent="2030-01-01T02:00+00:00")
        data["regimes"][0]["steps"].append(
            {"id": "ack", "anchor": "report", "hours": None,
             "wording": "promptly"})
        data["sent"].append({"regime": "X", "step": "ack",
                             "at": "2030-01-01T05:00+00:00"})
        out = run(data)[1]
        self.assertIn("X ack: \"promptly\" sets no hour; sent 3h00m after"
                      " the report step was sent,", flat(out))

    def test_dependent_deadline_from_sent_time(self) -> None:
        data = one(sent="2030-01-01T02:00+00:00")
        data["regimes"][0]["steps"].append(
            {"id": "follow-up", "anchor": "report", "hours": 10})
        out = run(data)[1]
        self.assertEqual(row(out, "X", "follow-up"),
                         "follow-up 10h from report 01 Jan 12:00 - "
                         "NOT-SENT")


class InputTests(unittest.TestCase):
    def bad(self, data: object, fragment: str) -> None:
        code, out, err = run(data)
        self.assertEqual(code, 2, err)
        self.assertEqual(out, "")
        self.assertIn(fragment, err)

    def test_bad_times(self) -> None:
        data = copy.deepcopy(SAMPLE)
        data["incident"]["detected"] = "2030-03-05T09:00"
        self.bad(data, "no UTC offset")
        data["incident"]["detected"] = "5 March 2030"
        self.bad(data, "not an ISO 8601 time")
        data["incident"]["detected"] = 20300305
        self.bad(data, "time must be a string")
        data = copy.deepcopy(SAMPLE)
        data["incident"]["occurred"] = "2030-03-06T00:00+06:00"
        self.bad(data, "occurred is after detected")
        data = copy.deepcopy(SAMPLE)
        data["incident"]["as_of"] = "2030-03-05T08:00+06:00"
        self.bad(data, "detected is after as_of")

    def test_bad_regimes(self) -> None:
        cases = [
            (lambda d: d.update(regimes=[]), "regimes must be"),
            (lambda d: d["regimes"][0].update(id="bd"), "id must match"),
            (lambda d: d["regimes"][1].update(id="BD-CSA"),
             "duplicate regime id"),
            (lambda d: d["regimes"][0].update(zone="+6:00"),
             "zone must look like"),
            (lambda d: d["regimes"][0].update(zone="+15:00"),
             "zone out of range"),
            (lambda d: d["regimes"][0].update(zone="+05:60"),
             "zone out of range"),
            (lambda d: d["regimes"][0].update(country="B" * 17),
             "country longer than 16"),
            (lambda d: d["regimes"][0].update(rule=""),
             "rule must be a non-empty string"),
            (lambda d: d["regimes"][0].update(steps=[]),
             "steps must be a non-empty list"),
            (lambda d: d["regimes"].__setitem__(0, "x"), "must be an object"),
        ]
        for change, fragment in cases:
            data = copy.deepcopy(SAMPLE)
            change(data)
            self.bad(data, fragment)

    def test_bad_steps(self) -> None:
        def step(**kw: object) -> dict:
            data = copy.deepcopy(SAMPLE)
            data["regimes"][2]["steps"][1].update(kw)
            return data
        self.bad(step(id="Particulars"), "id must match")
        self.bad(step(id="a-very-long-id"), "id must match")
        self.bad(step(id="notify"), "duplicate step id")
        self.bad(step(anchor="supplement"), "anchor must be")
        self.bad(step(anchor="reported"), "anchor must be")
        for hours in (0, 8761, True, 1.5, "6"):
            self.bad(step(hours=hours), "hours must be a whole number")
        self.assertEqual(run(step(hours=8760))[0], 1)
        self.bad(step(hours=None), "wording must be a non-empty string")
        self.bad(step(hours=None, wording="x" * 31),
                 "wording longer than 30")

    def test_bad_sent(self) -> None:
        def sent(index: int, **kw: object) -> dict:
            data = copy.deepcopy(SAMPLE)
            data["sent"][index].update(kw)
            return data
        self.bad(sent(0, regime="XX"), "unknown regime")
        self.bad(sent(0, step="notify"), "unknown step for BD-CSA")
        self.bad(sent(1, regime="BD-CSA"), "BD-CSA report sent twice")
        self.bad(sent(0, at="2030-03-05T08:59+06:00"),
                 "must fall between detected and as_of")
        self.bad(sent(0, at="2030-03-12T18:01+06:00"),
                 "must fall between detected and as_of")
        data = copy.deepcopy(SAMPLE)
        data["sent"].append({"regime": "MY", "step": "supplement",
                             "at": "2030-03-05T12:39+08:00"})
        self.bad(data, "MY supplement: sent before its anchor step notify")
        data["sent"] = [s for s in data["sent"] if s["step"] != "notify"]
        data["sent"][-1]["at"] = "2030-03-06T00:00+08:00"
        self.bad(data, "MY supplement: sent before its anchor step notify")
        data = copy.deepcopy(SAMPLE)
        data["sent"] = {}
        self.bad(data, "sent must be a list")
        data["sent"] = ["x"]
        self.bad(data, "sent 1: must be an object")

    def test_bad_top_level(self) -> None:
        self.bad([], "top level must be an object")
        self.bad({"incident": []}, "incident must be an object")
        data = copy.deepcopy(SAMPLE)
        data["incident"]["name"] = "N" * 69
        self.bad(data, "name longer than 68")

    def test_usage_and_unreadable_file(self) -> None:
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(cc.main(["clock_check.py"]), 2)
            self.assertEqual(cc.main(["clock_check.py", "/no/such.json"]),
                             2)
        self.assertIn("usage:", err.getvalue())
        self.assertIn("cannot read", err.getvalue())
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "bad.json")
            Path(path).write_text("{\n  \"incident\":", encoding="utf-8")
            with contextlib.redirect_stderr(io.StringIO()) as broken:
                self.assertEqual(cc.main(["clock_check.py", path]), 2)
        self.assertIn("invalid JSON at line", broken.getvalue())


if __name__ == "__main__":
    unittest.main()
