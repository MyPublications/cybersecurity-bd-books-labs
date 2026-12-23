#!/usr/bin/env python3
"""Compare incident-reporting clocks across jurisdictions.

Lab 7.1, Volume 3, Chapter 7. The script reads a JSON file with one
incident, the reporting rules ("regimes") that apply to it, and the
reports actually sent. Each rule has one or more steps. A step's clock
runs from an anchor: the time the incident occurred, the time it was
detected, or the time an earlier step of the same rule was sent.

For each step it computes the deadline and a status:

  MET        sent on or before the deadline;
  LATE       sent after the deadline;
  NOT-SENT   not sent, and the deadline passed before the as-of time;
  PENDING    not sent, and the deadline is still ahead;
  UNTIMED    the rule sets no hour ("without delay", "immediately");
  WAITING    the anchor step has not been sent, so no deadline yet;
  NO-ANCHOR  the clock runs from occurrence, which is unknown.

It reports five kinds of finding: LATE, NOT-SENT, UNTIMED, NO-ANCHOR,
and EXPIRED-AT-DETECTION (a clock that runs from occurrence and ended
before the incident was detected, so no report could have met it).

Every time must carry a UTC offset. Deadlines are shown in each rule's
local time and, at the end, in UTC.

Fictional data only. Standard library only. The rules in the JSON file
are the chapter's reading of the cited texts, not legal advice.

Exit codes:
  0  no findings;
  1  at least one finding;
  2  input error.
"""
from __future__ import annotations

import json
import re
import sys
import textwrap
from datetime import datetime, timedelta, timezone

BASE_ANCHORS = ("occurred", "detected")
REGIME_ID = re.compile(r"[A-Z][A-Z0-9-]{0,7}")
STEP_ID = re.compile(r"[a-z][a-z0-9-]{0,11}")
ZONE = re.compile(r"([+-])(\d\d):(\d\d)")
MAX_HOURS = 8760
FINDING_TAGS = ("LATE", "NOT-SENT", "UNTIMED", "NO-ANCHOR",
                "EXPIRED-AT-DETECTION")


class InputError(Exception):
    """The incident file is malformed."""


def text(obj: dict, key: str, where: str, limit: int) -> str:
    """Return obj[key] as a non-empty string of at most limit chars."""
    value = obj.get(key)
    if not isinstance(value, str) or not value.strip():
        raise InputError(f"{where}: {key} must be a non-empty string")
    if len(value) > limit:
        raise InputError(f"{where}: {key} longer than {limit} characters")
    return value


def parse_time(value: object, where: str) -> datetime:
    """Parse an ISO 8601 time that carries a UTC offset."""
    if not isinstance(value, str):
        raise InputError(f"{where}: time must be a string")
    try:
        moment = datetime.fromisoformat(value)
    except ValueError:
        raise InputError(f"{where}: not an ISO 8601 time: {value}")
    if moment.tzinfo is None:
        raise InputError(f"{where}: time has no UTC offset: {value}")
    return moment.astimezone(timezone.utc)


def parse_zone(value: object, where: str) -> timezone:
    """Parse a zone written as +HH:MM or -HH:MM."""
    match = ZONE.fullmatch(value) if isinstance(value, str) else None
    if match is None:
        raise InputError(f"{where}: zone must look like +06:00")
    hours, minutes = int(match.group(2)), int(match.group(3))
    if hours > 14 or minutes > 59:
        raise InputError(f"{where}: zone out of range: {value}")
    offset = timedelta(hours=hours, minutes=minutes)
    return timezone(-offset if match.group(1) == "-" else offset)


def load_steps(regime: dict, where: str) -> list[dict]:
    """Validate the steps of one regime."""
    steps = regime.get("steps")
    if not isinstance(steps, list) or not steps:
        raise InputError(f"{where}: steps must be a non-empty list")
    seen: list[str] = []
    out = []
    for pos, step in enumerate(steps):
        here = f"{where} step {pos + 1}"
        if not isinstance(step, dict):
            raise InputError(f"{here}: must be an object")
        sid = step.get("id")
        if not isinstance(sid, str) or not STEP_ID.fullmatch(sid):
            raise InputError(f"{here}: id must match {STEP_ID.pattern}")
        if sid in seen:
            raise InputError(f"{here}: duplicate step id {sid}")
        anchor = step.get("anchor")
        if anchor not in BASE_ANCHORS and anchor not in seen:
            raise InputError(f"{here}: anchor must be occurred, detected"
                             " or an earlier step id")
        hours = step.get("hours")
        if hours is None:
            wording = text(step, "wording", here, 30)
        elif (isinstance(hours, bool) or not isinstance(hours, int)
              or not 1 <= hours <= MAX_HOURS):
            raise InputError(f"{here}: hours must be a whole number"
                             f" from 1 to {MAX_HOURS}, or null")
        else:
            wording = None
        seen.append(sid)
        out.append({"id": sid, "anchor": anchor, "hours": hours,
                    "wording": wording})
    return out


def load(path: str) -> dict:
    """Read and validate the incident file."""
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except OSError as exc:
        raise InputError(f"cannot read {path}: {exc.strerror}")
    except json.JSONDecodeError as exc:
        raise InputError(f"{path}: invalid JSON at line {exc.lineno}")
    if not isinstance(data, dict):
        raise InputError("top level must be an object")
    inc = data.get("incident")
    if not isinstance(inc, dict):
        raise InputError("incident must be an object")
    name = text(inc, "name", "incident", 68)
    occurred = inc.get("occurred")
    if occurred is not None:
        occurred = parse_time(occurred, "incident occurred")
    detected = parse_time(inc.get("detected"), "incident detected")
    as_of = parse_time(inc.get("as_of"), "incident as_of")
    if occurred is not None and occurred > detected:
        raise InputError("incident: occurred is after detected")
    if detected > as_of:
        raise InputError("incident: detected is after as_of")
    regimes = data.get("regimes")
    if not isinstance(regimes, list) or not regimes:
        raise InputError("regimes must be a non-empty list")
    out_regimes = []
    for pos, reg in enumerate(regimes):
        where = f"regime {pos + 1}"
        if not isinstance(reg, dict):
            raise InputError(f"{where}: must be an object")
        rid = reg.get("id")
        if not isinstance(rid, str) or not REGIME_ID.fullmatch(rid):
            raise InputError(f"{where}: id must match {REGIME_ID.pattern}")
        if any(r["id"] == rid for r in out_regimes):
            raise InputError(f"{where}: duplicate regime id {rid}")
        country = text(reg, "country", where, 16)
        rule = text(reg, "rule", where, 30)
        out_regimes.append({
            "id": rid, "country": country, "rule": rule,
            "zone": parse_zone(reg.get("zone"), where),
            "zone_text": reg["zone"],
            "steps": load_steps(reg, where)})
    sent = data.get("sent")
    if not isinstance(sent, list):
        raise InputError("sent must be a list")
    times: dict[tuple[str, str], datetime] = {}
    for pos, item in enumerate(sent):
        where = f"sent {pos + 1}"
        if not isinstance(item, dict):
            raise InputError(f"{where}: must be an object")
        reg = next((r for r in out_regimes
                    if r["id"] == item.get("regime")), None)
        if reg is None:
            raise InputError(f"{where}: unknown regime")
        if not any(s["id"] == item.get("step") for s in reg["steps"]):
            raise InputError(f"{where}: unknown step for {reg['id']}")
        key = (reg["id"], item["step"])
        if key in times:
            raise InputError(f"{where}: {key[0]} {key[1]} sent twice")
        moment = parse_time(item.get("at"), where)
        if moment < detected or moment > as_of:
            raise InputError(f"{where}: sent time must fall between"
                             " detected and as_of")
        times[key] = moment
    for reg in out_regimes:
        for step in reg["steps"]:
            if step["anchor"] in BASE_ANCHORS:
                continue
            mine = times.get((reg["id"], step["id"]))
            first = times.get((reg["id"], step["anchor"]))
            if mine is not None and (first is None or mine < first):
                raise InputError(f"{reg['id']} {step['id']}: sent before"
                                 f" its anchor step {step['anchor']}")
    return {"name": name, "occurred": occurred, "detected": detected,
            "as_of": as_of, "regimes": out_regimes, "sent": times}


def duration(delta: timedelta) -> str:
    """Format a non-negative duration as 14h05m."""
    minutes = int(delta.total_seconds() // 60)
    return f"{minutes // 60}h{minutes % 60:02d}m"


def anchor_words(anchor: str) -> str:
    """Name an anchor for a sentence."""
    if anchor in BASE_ANCHORS:
        return "occurrence" if anchor == "occurred" else "detection"
    return f"the {anchor} step was sent"


def judge(data: dict, reg: dict, step: dict) -> dict:
    """Return the deadline, sent time, status and findings of a step."""
    sent = data["sent"].get((reg["id"], step["id"]))
    anchor = step["anchor"]
    if anchor in BASE_ANCHORS:
        start = data[anchor]
    else:
        start = data["sent"].get((reg["id"], anchor))
    name = f"{reg['id']} {step['id']}"
    res = {"due": None, "sent": sent, "findings": []}
    if anchor == "occurred" and start is None:
        res["status"] = "NO-ANCHOR"
        res["findings"].append(("NO-ANCHOR", f"{name}: the clock runs"
                                " from occurrence, which is unknown; no"
                                " deadline can be set."))
        return res
    if step["hours"] is None:
        res["status"] = "UNTIMED"
        quote = f"\"{step['wording']}\" sets no hour"
        if start is None:
            res["findings"].append(("UNTIMED", f"{name}: {quote}."))
        elif sent is None:
            gap = duration(data["as_of"] - start)
            res["findings"].append(("UNTIMED", f"{name}: {quote}; not"
                                    f" sent {gap} after"
                                    f" {anchor_words(anchor)}."))
        else:
            gap = duration(sent - start)
            res["findings"].append(("UNTIMED", f"{name}: {quote}; sent"
                                    f" {gap} after {anchor_words(anchor)},"
                                    " which the rule cannot judge."))
        return res
    if start is None:
        res["status"] = "WAITING"
        return res
    due = start + timedelta(hours=step["hours"])
    res["due"] = due
    if anchor == "occurred" and due < data["detected"]:
        res["findings"].append((
            "EXPIRED-AT-DETECTION",
            f"{name}: the {step['hours']}h clock runs from occurrence"
            f" and ended {duration(data['detected'] - due)} before"
            " detection; no report could have met it."))
    if sent is not None and sent <= due:
        res["status"] = "MET"
    elif sent is not None:
        res["status"] = f"LATE {duration(sent - due)}"
        res["findings"].append(("LATE", f"{name}: sent"
                                f" {duration(sent - due)} after the"
                                f" {step['hours']}h deadline."))
    elif due <= data["as_of"]:
        res["status"] = "NOT-SENT"
        res["findings"].append(("NOT-SENT", f"{name}: not sent; the"
                                f" {step['hours']}h deadline passed"
                                f" {duration(data['as_of'] - due)}"
                                " before the as-of time."))
    else:
        res["status"] = "PENDING"
    return res


def local(moment: datetime | None, zone: timezone) -> str:
    """Show a UTC time in a regime's local time, or a dash."""
    if moment is None:
        return "-"
    return moment.astimezone(zone).strftime("%d %b %H:%M")


def utc(moment: datetime) -> str:
    """Show a time in UTC."""
    return moment.strftime("%Y-%m-%d %H:%MZ")


def report(data: dict) -> tuple[list[str], int]:
    """Build the report lines and count the findings."""
    lines = [f"Incident: {data['name']}"]
    if data["occurred"] is None:
        lines.append("Occurred  unknown")
    else:
        lines.append(f"Occurred  {utc(data['occurred'])}")
    gap = ""
    if data["occurred"] is not None:
        gap = (f"  ({duration(data['detected'] - data['occurred'])}"
               " after occurrence)")
    lines.append(f"Detected  {utc(data['detected'])}{gap}")
    lines.append(f"As of     {utc(data['as_of'])}")
    lines.append("")
    deadlines = []
    findings = 0
    steps = timed = 0
    for reg in data["regimes"]:
        lines.append(f"{reg['id']}  {reg['country']}: {reg['rule']}"
                     f" (local {reg['zone_text']})")
        lines.append(f"  {'step':<13}{'clock':<23}{'due':<13}"
                     f"{'sent':<13}status")
        notes = []
        for step in reg["steps"]:
            res = judge(data, reg, step)
            steps += 1
            if step["hours"] is None:
                clock = "no hour"
            else:
                timed += 1
                clock = f"{step['hours']}h from {step['anchor']}"
            lines.append(f"  {step['id']:<13}{clock:<23}"
                         f"{local(res['due'], reg['zone']):<13}"
                         f"{local(res['sent'], reg['zone']):<13}"
                         f"{res['status']}")
            if res["due"] is not None:
                deadlines.append((res["due"], reg["id"], step["id"]))
            notes.extend(res["findings"])
        for tag, msg in notes:
            lines.extend(textwrap.wrap(f"[{tag}] {msg}", width=76,
                                       initial_indent="  ",
                                       subsequent_indent="      "))
        findings += len(notes)
        lines.append("")
    lines.append("Deadlines in UTC")
    for due, rid, sid in sorted(deadlines):
        lines.append(f"  {utc(due)}  {rid} {sid}")
    if not deadlines:
        lines.append("  none")
    lines.append("")
    lines.append(f"{len(data['regimes'])} regimes, {steps} steps,"
                 f" {timed} with an hour; {findings} findings.")
    return lines, findings


def main(argv: list[str]) -> int:
    """Run the check and return the exit code."""
    if len(argv) != 2:
        print("usage: clock_check.py INCIDENT.json", file=sys.stderr)
        return 2
    try:
        data = load(argv[1])
    except InputError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    lines, findings = report(data)
    for line in lines:
        print(line)
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
