#!/usr/bin/env python3
"""Check a national strategy's indicator register for form and progress.

Lab 4.1, Volume 3, Chapter 4. The script reads a JSON register of
strategy indicators. It flags indicators that cannot hold anyone to
account:

- no named owner or data source;
- no dated baseline or target;
- a deadline outside the strategy period;
- a rank in an external index;
- an activity count with no paired outcome;
- a stale measurement.

It then compares measured progress with the straight-line path from
baseline to target.

Fictional data only. Standard library only.

Exit codes:
  0  every indicator is well formed and achieved or on track;
  1  at least one finding, or an indicator behind or not trackable;
  2  input error.
"""
from __future__ import annotations

import json
import sys
import textwrap
from datetime import date

KINDS = ("outcome", "output", "rank")
WIDTH = 78
ACHIEVED, ON_TRACK, BEHIND, UNTRACKED = (
    "ACHIEVED", "ON TRACK", "BEHIND", "NOT TRACKABLE")


class InputError(Exception):
    """The register is malformed."""


def parse_date(text: object, where: str) -> date:
    """Parse an ISO date or raise InputError naming the field."""
    try:
        return date.fromisoformat(str(text))
    except ValueError:
        raise InputError(f"{where}: not an ISO date: {text!r}") from None


def point(ind: dict, key: str) -> tuple[float, date] | None:
    """Return (value, date) for baseline, target or latest, else None."""
    item = ind.get(key)
    if not isinstance(item, dict):
        return None
    value, when = item.get("value"), item.get("date")
    if value is None or not when:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise InputError(f"{ind['id']} {key}: value must be a number")
    return float(value), parse_date(when, f"{ind['id']} {key}")


def load(path: str) -> dict:
    """Read and validate the register."""
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise InputError(f"cannot read {path}: {exc}") from None
    if not isinstance(data, dict):
        raise InputError("register must be a JSON object")
    for key in ("strategy", "start", "end", "as_of", "indicators"):
        if key not in data:
            raise InputError(f"missing top-level key: {key}")
    for key in ("start", "end", "as_of"):
        data[key] = parse_date(data[key], key)
    if data["end"] <= data["start"]:
        raise InputError("end must be after start")
    tol = data.setdefault("tolerance", 0.10)
    if isinstance(tol, bool) or not isinstance(tol, (int, float)) \
            or not 0 <= tol < 1:
        raise InputError("tolerance must be a number from 0 to below 1")
    age = data.setdefault("max_age_days", 400)
    if isinstance(age, bool) or not isinstance(age, int) or age < 1:
        raise InputError("max_age_days must be a positive integer")
    inds = data["indicators"]
    if not isinstance(inds, list) or not inds:
        raise InputError("indicators must be a non-empty list")
    seen: set[str] = set()
    for ind in inds:
        if not isinstance(ind, dict) or not ind.get("id"):
            raise InputError("every indicator needs an id")
        if ind["id"] in seen:
            raise InputError(f"duplicate indicator id: {ind['id']}")
        seen.add(ind["id"])
        if not ind.get("name"):
            raise InputError(f"{ind['id']}: missing name")
        if ind.get("kind") not in KINDS:
            raise InputError(f"{ind['id']}: kind must be one of "
                             + ", ".join(KINDS))
    for ind in inds:
        pair = ind.get("pairs_with")
        if pair is not None and pair not in seen:
            raise InputError(f"{ind['id']}: pairs_with names an "
                             f"unknown indicator: {pair}")
    return data


def findings(ind: dict, data: dict) -> list[tuple[str, str]]:
    """Return the (tag, message) findings for one indicator."""
    out: list[tuple[str, str]] = []
    if not ind.get("owner"):
        out.append(("OWNER", "no accountable owner is named"))
    if not ind.get("source"):
        out.append(("SOURCE", "no data source is named"))
    if point(ind, "baseline") is None:
        out.append(("BASELINE",
                    "no dated baseline value, so progress cannot be "
                    "measured"))
    target = point(ind, "target")
    if target is None:
        out.append(("TARGET", "no dated target value"))
    elif target[1] > data["end"]:
        out.append(("DEADLINE",
                    f"target date {target[1]} is after the strategy "
                    f"ends on {data['end']}"))
    if ind["kind"] == "rank":
        out.append(("RANK",
                    "a rank in an external index also moves when other "
                    "countries change; track the underlying score or "
                    "indicators"))
    if ind["kind"] == "output" and not ind.get("pairs_with"):
        out.append(("OUTPUT",
                    "counts activity only; pair it with an outcome "
                    "indicator"))
    latest = point(ind, "latest")
    if latest is not None:
        age = (data["as_of"] - latest[1]).days
        if age > data["max_age_days"]:
            out.append(("STALE",
                        f"latest value is {age} days old; the limit is "
                        f"{data['max_age_days']}"))
    return out


def progress(ind: dict) -> tuple[float, float, date] | None:
    """Return (done, expected, measured_on), or None if untrackable."""
    base, target, latest = (point(ind, k)
                            for k in ("baseline", "target", "latest"))
    if base is None or target is None or latest is None:
        return None
    (b_val, b_day), (t_val, t_day), (l_val, l_day) = base, target, latest
    if t_val == b_val:
        raise InputError(f"{ind['id']}: target equals baseline")
    if t_day <= b_day:
        raise InputError(f"{ind['id']}: target date must follow baseline")
    if l_day < b_day:
        raise InputError(f"{ind['id']}: latest date precedes baseline")
    done = (l_val - b_val) / (t_val - b_val)
    expected = min(1.0, (l_day - b_day).days / (t_day - b_day).days)
    return done, expected, l_day


def status(result: tuple[float, float, date] | None, tol: float) -> str:
    """Classify progress against the straight-line path."""
    if result is None:
        return UNTRACKED
    done, expected, _ = result
    if done >= 1:
        return ACHIEVED
    if done >= expected - tol:
        return ON_TRACK
    return BEHIND


def pct(fraction: float) -> str:
    """Format a fraction as a whole percentage."""
    return f"{round(fraction * 100)}%"


def wrap(text: str, first: str, rest: str) -> list[str]:
    """Wrap text to the report width."""
    return textwrap.wrap(text, WIDTH, initial_indent=first,
                         subsequent_indent=rest)


def report(data: dict) -> tuple[list[str], int]:
    """Build the report lines and the exit code."""
    tol = data["tolerance"]
    lines = [f"Indicator check: {data['strategy']}",
             f"Period {data['start']} to {data['end']}; as of "
             f"{data['as_of']}; tolerance {round(tol * 100)} points"]
    counts = {ACHIEVED: 0, ON_TRACK: 0, BEHIND: 0, UNTRACKED: 0}
    flagged = 0
    for ind in data["indicators"]:
        found = findings(ind, data)
        result = progress(ind)
        state = status(result, tol)
        counts[state] += 1
        flagged += bool(found)
        lines.append("")
        lines += wrap(f"{ind['id']} {ind['name']}: {state}", "", "    ")
        for tag, message in found:
            lines += wrap(f"[{tag}] {message}", "  ", "      ")
        if result is None:
            lines += wrap("progress needs a baseline, a target and a "
                          "latest value", "  ", "      ")
        else:
            done, expected, measured = result
            lines += wrap(f"{pct(done)} of the way to target by "
                          f"{measured}; {pct(expected)} expected",
                          "  ", "      ")
    total = len(data["indicators"])
    lines += ["",
              f"Summary: {total} indicators; {total - flagged} well "
              f"formed, {flagged} with findings.",
              f"Status: {counts[ACHIEVED]} achieved, {counts[ON_TRACK]} "
              f"on track, {counts[BEHIND]} behind, {counts[UNTRACKED]} "
              "not trackable."]
    clean = (not flagged and not counts[BEHIND]
             and not counts[UNTRACKED])
    return lines, 0 if clean else 1


def main(argv: list[str]) -> int:
    """Run the check on the register named on the command line."""
    if len(argv) != 2:
        print("usage: kpi_check.py REGISTER.json", file=sys.stderr)
        return 2
    try:
        data = load(argv[1])
        lines, code = report(data)
    except InputError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print("\n".join(lines))
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv))
