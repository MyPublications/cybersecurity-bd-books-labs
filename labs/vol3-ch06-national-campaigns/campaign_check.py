#!/usr/bin/env python3
"""Check a national awareness campaign's measurement plan and results.

Lab 6.1, Volume 3, Chapter 6. The script reads a JSON campaign file.
Each objective has indicators of three kinds: activities (what the
campaign did), outputs (whom it reached) and outcomes (what changed).
It reports six kinds of finding:

  OUTPUT-ONLY  an objective has no outcome indicator;
  NO-BASELINE  an outcome has no baseline taken before the start;
  NOISE        a survey change is inside the margin of error;
  UNPAIRED     a count of reports has no survey measure beside it,
               so a rise cannot be told apart from more harm;
  SMALL-CELL   a published count is below the minimum cell size and
               is shown suppressed;
  DERIVABLE    only one cell is suppressed and the cells add up to
               the published total, so subtraction reveals it.

The margin for a change between two survey rounds is
z * sqrt(deff * (p1(1-p1)/n1 + p2(1-p2)/n2)).

Fictional data only. Standard library only. The rules are teaching
parameters set in the JSON file, not an official method.

Exit codes:
  0  no findings;
  1  at least one finding;
  2  input error.
"""
from __future__ import annotations

import json
import math
import sys
from datetime import date

KINDS = ("activity", "output", "outcome")
SOURCES = ("survey", "reports")


class InputError(Exception):
    """The campaign file is malformed."""


def number(obj: dict, key: str, where: str, low: float,
           high: float | None = None) -> float:
    """Return obj[key] as a number within [low, high] or raise."""
    value = obj.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise InputError(f"{where}: {key} must be a number")
    if value < low or (high is not None and value > high):
        raise InputError(f"{where}: {key} out of range: {value}")
    return float(value)


def count(obj: dict, key: str, where: str, low: int) -> int:
    """Return obj[key] as an integer of at least low or raise."""
    value = obj.get(key)
    if isinstance(value, bool) or not isinstance(value, int):
        raise InputError(f"{where}: {key} must be a whole number")
    if value < low:
        raise InputError(f"{where}: {key} out of range: {value}")
    return value


def parse_date(text: object, where: str) -> date:
    """Parse an ISO date or raise InputError naming the field."""
    try:
        return date.fromisoformat(str(text))
    except ValueError:
        raise InputError(f"{where}: not an ISO date: {text!r}") from None


def check_round(rnd: object, where: str) -> None:
    """Validate one survey round: date, proportion p and sample n."""
    if not isinstance(rnd, dict):
        raise InputError(f"{where}: must be an object")
    parse_date(rnd.get("date"), where)
    number(rnd, "p", where, 0.0, 1.0)
    count(rnd, "n", where, 1)


def load(path: str) -> dict:
    """Read and validate the campaign file."""
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise InputError(f"cannot read {path}: {exc}") from None
    for key in ("campaign", "start", "end", "rules", "objectives",
                "indicators"):
        if key not in data:
            raise InputError(f"missing key: {key}")
    if parse_date(data["end"], "end") <= parse_date(data["start"],
                                                    "start"):
        raise InputError("end must be after start")
    rules = data["rules"]
    number(rules, "z", "rules", 0.5, 4.0)
    number(rules, "design_effect", "rules", 1.0, 10.0)
    count(rules, "min_cell", "rules", 1)
    objectives = {}
    for obj in data["objectives"]:
        oid = obj.get("id")
        if not oid or oid in objectives:
            raise InputError(f"missing or duplicate objective id: {oid}")
        if not obj.get("name"):
            raise InputError(f"{oid}: missing name")
        objectives[oid] = obj
    if not objectives:
        raise InputError("no objectives")
    seen = set()
    for ind in data["indicators"]:
        iid = ind.get("id")
        if not iid or iid in seen:
            raise InputError(f"missing or duplicate indicator id: {iid}")
        seen.add(iid)
        if not ind.get("name"):
            raise InputError(f"{iid}: missing name")
        if ind.get("objective") not in objectives:
            raise InputError(f"{iid}: unknown objective")
        if ind.get("kind") not in KINDS:
            raise InputError(f"{iid}: unknown kind")
        if ind["kind"] != "outcome":
            count(ind, "value", iid, 0)
        elif ind.get("source") == "reports":
            count(ind, "value", iid, 0)
        elif ind.get("source") == "survey":
            check_round(ind.get("latest"), f"{iid} latest")
            if "baseline" in ind:
                check_round(ind["baseline"], f"{iid} baseline")
                if (parse_date(ind["baseline"]["date"], iid)
                        >= parse_date(ind["latest"]["date"], iid)):
                    raise InputError(f"{iid}: latest round must come "
                                     "after the baseline")
            if not isinstance(ind.get("higher_is_better", True), bool):
                raise InputError(f"{iid}: higher_is_better must be "
                                 "true or false")
        else:
            raise InputError(f"{iid}: unknown source")
    pub = data.get("published")
    if pub is not None:
        target = [i for i in data["indicators"]
                  if i["id"] == pub.get("indicator")]
        if not target:
            raise InputError("published: unknown indicator")
        if "value" not in target[0]:
            raise InputError("published: indicator has no count")
        if not pub.get("cells"):
            raise InputError("published: no cells")
        for cell in pub["cells"]:
            count(cell, "count", "published cell", 0)
            if not cell.get("area"):
                raise InputError("published cell: missing area")
    return data


def margin(base: dict, last: dict, z: float, deff: float) -> float:
    """Margin of error for the change between two survey rounds."""
    var = (base["p"] * (1 - base["p"]) / base["n"]
           + last["p"] * (1 - last["p"]) / last["n"])
    return z * math.sqrt(deff * var)


def judge(ind: dict, start: date, rules: dict) -> tuple[str, list]:
    """Return a status line and findings for one survey outcome."""
    iid = ind["id"]
    last = ind["latest"]
    base = ind.get("baseline")
    if base is None:
        return (f"now {last['p'] * 100:.1f}%, no baseline",
                [("NO-BASELINE", f"{iid} has no baseline")])
    if parse_date(base["date"], iid) >= start:
        return (f"now {last['p'] * 100:.1f}%, baseline too late",
                [("NO-BASELINE", f"{iid} baseline taken after the "
                  "start")])
    change = last["p"] - base["p"]
    moe = margin(base, last, rules["z"], rules["design_effect"])
    head = (f"{base['p'] * 100:.1f}% -> {last['p'] * 100:.1f}%, "
            f"change {change * 100:+.1f} pts, margin {moe * 100:.1f}")
    if abs(change) <= moe:
        return (f"{head}: NO CLEAR CHANGE",
                [("NOISE", f"{iid} change is inside the margin")])
    better = change > 0 if ind.get("higher_is_better", True) else (
        change < 0)
    return (f"{head}: {'IMPROVED' if better else 'WORSE'}", [])


def evaluate(data: dict) -> list[dict]:
    """Group indicators under objectives and attach findings."""
    start = parse_date(data["start"], "start")
    rules = data["rules"]
    results = []
    for obj in data["objectives"]:
        inds = [i for i in data["indicators"]
                if i["objective"] == obj["id"]]
        rows, findings = [], []
        for ind in inds:
            if ind["kind"] == "outcome" and ind["source"] == "survey":
                line, found = judge(ind, start, rules)
            else:
                line, found = f"{ind['value']:,}", []
            rows.append((ind, line))
            findings.extend(found)
        outcomes = [i for i in inds if i["kind"] == "outcome"]
        if not outcomes:
            findings.append(("OUTPUT-ONLY", f"{obj['id']} has no "
                             "outcome indicator"))
        surveyed = any(i["source"] == "survey" for i in outcomes)
        for ind in outcomes:
            if ind["source"] == "reports" and not surveyed:
                findings.append(("UNPAIRED", f"{ind['id']} counts "
                                 "reports with no survey beside it"))
        results.append({"objective": obj, "rows": rows,
                        "findings": findings})
    return results


def publish(data: dict) -> tuple[list[str], list]:
    """Format published cells, suppressing those below min_cell."""
    pub = data.get("published")
    if pub is None:
        return [], []
    low = data["rules"]["min_cell"]
    lines = [f"Published table for {pub['indicator']} "
             f"(cells under {low} suppressed):"]
    findings = []
    for cell in pub["cells"]:
        shown = f"{cell['count']:,}"
        if cell["count"] < low:
            shown = f"<{low}"
            findings.append(("SMALL-CELL", f"{cell['area']} "
                             "suppressed"))
        lines.append(f"  {cell['area']:<12} {shown:>8}")
    hidden = [c for c in pub["cells"] if c["count"] < low]
    total = [i["value"] for i in data["indicators"]
             if i["id"] == pub["indicator"]][0]
    if len(hidden) == 1 and total == sum(c["count"]
                                         for c in pub["cells"]):
        findings.append(("DERIVABLE", f"{hidden[0]['area']} = total "
                         f"{total:,} minus the other cells"))
    return lines, findings


def report(data: dict, results: list[dict]) -> list[str]:
    """Build the printable report."""
    rules = data["rules"]
    lines = [f"Campaign: {data['campaign']}",
             f"Period {data['start']} to {data['end']}; z "
             f"{rules['z']}, design effect {rules['design_effect']}",
             ""]
    total = []
    for res in results:
        obj = res["objective"]
        lines.append(f"{obj['id']} {obj['name']}")
        for ind, line in res["rows"]:
            src = f" ({ind['source']})" if ind["kind"] == "outcome" \
                else ""
            lines.append(f"  {ind['id']:<4}{ind['kind']:<9}"
                         f"{ind['name']}{src}")
            lines.append(f"{'':15}{line}")
        for tag, text in res["findings"]:
            lines.append(f"  [{tag}] {text}")
        total.extend(res["findings"])
        lines.append("")
    pub_lines, pub_found = publish(data)
    if pub_lines:
        lines.extend(pub_lines)
        for tag, text in pub_found:
            lines.append(f"  [{tag}] {text}")
        lines.append("")
    total.extend(pub_found)
    measured = sum(1 for r in results
                   if any(i["kind"] == "outcome" for i, _ in r["rows"]))
    lines.append(f"{len(results)} objectives, {measured} with an "
                 f"outcome indicator; {len(total)} findings.")
    return lines


def main(argv: list[str]) -> int:
    """Run the check and return the exit code."""
    if len(argv) != 2:
        print("usage: campaign_check.py CAMPAIGN.json", file=sys.stderr)
        return 2
    try:
        data = load(argv[1])
        results = evaluate(data)
    except InputError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    for line in report(data, results):
        print(line)
    found = any(r["findings"] for r in results) or publish(data)[1]
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
