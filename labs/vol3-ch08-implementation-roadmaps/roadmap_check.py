#!/usr/bin/env python3
"""Check the logic of a roadmap: schedule, critical path, gaps.

Lab 8.1, Volume 3, Chapter 8. The script reads a JSON file with a
programme start month, a horizon (the last month the programme may
use) and a list of work packages. Each package has an owner, a funding
source, a duration in whole months and the packages it must wait for.
A package may also name what it needs ("needs") and what it delivers
("provides"), such as a set of rules or a survey module.

It schedules every package as early as its predecessors allow (the
critical path method), then works backwards from the end to find how
many months each package can slip without moving the end ("float").
Packages with zero float form the critical path.

It reports six kinds of finding:

  NO-OWNER       no body is named to deliver the package;
  UNFUNDED       no funding source is named;
  HIDDEN-PREREQ  the package needs something another package provides,
                 but is not scheduled after it;
  UNSOURCED      the package needs something no package provides;
  LATE           the package finishes after its own deadline;
  OVER-HORIZON   the package finishes after the programme horizon.

A package that starts in month 0 for 3 months occupies the start month
and the next two; it finishes at the end of the third month.

Fictional data only. Standard library only. The sample roadmap is an
illustration for teaching, not a government plan.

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

PACKAGE_ID = re.compile(r"[a-z][a-z0-9-]{0,11}")
TAG = re.compile(r"[a-z][a-z0-9-]{0,15}")
MONTH = re.compile(r"(\d{4})-(0[1-9]|1[0-2])")
MAX_MONTHS = 60
MAX_PACKAGES = 40
REQUIRED = ("id", "name", "owner", "funding", "months", "after")
OPTIONAL = ("deadline", "needs", "provides")
FINDING_TAGS = ("NO-OWNER", "UNFUNDED", "HIDDEN-PREREQ", "UNSOURCED",
                "LATE", "OVER-HORIZON")
GREEN_BOOK_MONTHS = 36


class InputError(Exception):
    """The roadmap file is malformed."""


def text(obj: dict, key: str, where: str, limit: int) -> str:
    """Return obj[key] as a non-empty string of at most limit chars."""
    value = obj.get(key)
    if not isinstance(value, str) or not value.strip():
        raise InputError(f"{where}: {key} must be a non-empty string")
    if len(value) > limit:
        raise InputError(f"{where}: {key} is longer than {limit} characters")
    return value


def optional_text(obj: dict, key: str, where: str, limit: int) -> str | None:
    """Return obj[key] as a string, or None when it is null."""
    if obj[key] is None:
        return None
    return text(obj, key, where, limit)


def parse_month(value: object, where: str) -> int:
    """Turn 'YYYY-MM' into a month index (year * 12 + month - 1)."""
    if not isinstance(value, str):
        raise InputError(f"{where}: month must be a string 'YYYY-MM'")
    match = MONTH.fullmatch(value)
    if not match:
        raise InputError(f"{where}: month {value!r} is not 'YYYY-MM'")
    return int(match.group(1)) * 12 + int(match.group(2)) - 1


def label(index: int) -> str:
    """Turn a month index back into 'YYYY-MM'."""
    return f"{index // 12:04d}-{index % 12 + 1:02d}"


def tags(obj: dict, key: str, where: str) -> list[str]:
    """Return a list of unique tags, or [] when the key is absent."""
    value = obj.get(key, [])
    if not isinstance(value, list):
        raise InputError(f"{where}: {key} must be a list")
    for item in value:
        if not isinstance(item, str) or not TAG.fullmatch(item):
            raise InputError(f"{where}: bad tag {item!r} in {key}")
    if len(set(value)) != len(value):
        raise InputError(f"{where}: repeated tag in {key}")
    return list(value)


def load_package(raw: object, number: int) -> dict:
    """Validate one work package."""
    where = f"package {number}"
    if not isinstance(raw, dict):
        raise InputError(f"{where}: must be an object")
    for key in REQUIRED:
        if key not in raw:
            raise InputError(f"{where}: missing {key}")
    unknown = sorted(set(raw) - set(REQUIRED) - set(OPTIONAL))
    if unknown:
        raise InputError(f"{where}: unknown key {unknown[0]!r}")
    pid = raw["id"]
    if not isinstance(pid, str) or not PACKAGE_ID.fullmatch(pid):
        raise InputError(f"{where}: bad id {pid!r}")
    where = f"package {pid}"
    months = raw["months"]
    if (not isinstance(months, int) or isinstance(months, bool)
            or not 1 <= months <= MAX_MONTHS):
        raise InputError(f"{where}: months must be a whole number "
                         f"from 1 to {MAX_MONTHS}")
    after = raw["after"]
    if not isinstance(after, list):
        raise InputError(f"{where}: after must be a list")
    for item in after:
        if not isinstance(item, str):
            raise InputError(f"{where}: after must list package ids")
    if len(set(after)) != len(after):
        raise InputError(f"{where}: repeated id in after")
    if pid in after:
        raise InputError(f"{where}: cannot wait for itself")
    deadline = raw.get("deadline")
    return {
        "id": pid,
        "name": text(raw, "name", where, 40),
        "owner": optional_text(raw, "owner", where, 14),
        "funding": optional_text(raw, "funding", where, 8),
        "months": months,
        "after": list(after),
        "deadline": (None if deadline is None
                     else parse_month(deadline, where)),
        "needs": tags(raw, "needs", where),
        "provides": tags(raw, "provides", where),
    }


def order(packages: list[dict]) -> list[dict]:
    """Return packages in dependency order; reject unknown ids, cycles."""
    by_id = {p["id"]: p for p in packages}
    for package in packages:
        for pred in package["after"]:
            if pred not in by_id:
                raise InputError(f"package {package['id']}: waits for "
                                 f"unknown package {pred!r}")
    done: list[dict] = []
    placed: set[str] = set()
    remaining = list(packages)
    while remaining:
        ready = [p for p in remaining
                 if all(pred in placed for pred in p["after"])]
        if not ready:
            names = ", ".join(p["id"] for p in remaining)
            raise InputError(f"dependency cycle among: {names}")
        for package in ready:
            done.append(package)
            placed.add(package["id"])
        remaining = [p for p in remaining if p["id"] not in placed]
    return done


def load(path: str) -> dict:
    """Read and validate a roadmap file."""
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except OSError as exc:
        raise InputError(f"cannot read {path}: {exc.strerror}") from None
    except json.JSONDecodeError as exc:
        raise InputError(f"bad JSON: {exc.msg} (line {exc.lineno})") from None
    if not isinstance(data, dict):
        raise InputError("top level must be an object")
    for key in ("programme", "start", "horizon", "packages"):
        if key not in data:
            raise InputError(f"missing {key}")
    start = parse_month(data["start"], "start")
    horizon = parse_month(data["horizon"], "horizon")
    if horizon < start:
        raise InputError("horizon is before start")
    raw = data["packages"]
    if not isinstance(raw, list) or not raw:
        raise InputError("packages must be a non-empty list")
    if len(raw) > MAX_PACKAGES:
        raise InputError(f"more than {MAX_PACKAGES} packages")
    packages = [load_package(item, n) for n, item in enumerate(raw, 1)]
    seen: set[str] = set()
    providers: dict[str, str] = {}
    for package in packages:
        if package["id"] in seen:
            raise InputError(f"duplicate package id {package['id']!r}")
        seen.add(package["id"])
        for tag in package["provides"]:
            if tag in providers:
                raise InputError(f"tag {tag!r} provided by both "
                                 f"{providers[tag]} and {package['id']}")
            providers[tag] = package["id"]
    return {
        "programme": text(data, "programme", "programme", 60),
        "start": start,
        "horizon": horizon,
        "packages": order(packages),
        "input_order": [p["id"] for p in packages],
        "providers": providers,
    }


def schedule(packages: list[dict]) -> int:
    """Fill in early/late start and finish and float; return the span."""
    by_id = {p["id"]: p for p in packages}
    for package in packages:
        package["es"] = max((by_id[q]["ef"] for q in package["after"]),
                            default=0)
        package["ef"] = package["es"] + package["months"]
    span = max(p["ef"] for p in packages)
    successors: dict[str, list[str]] = {p["id"]: [] for p in packages}
    for package in packages:
        for pred in package["after"]:
            successors[pred].append(package["id"])
    for package in reversed(packages):
        later = successors[package["id"]]
        package["lf"] = min((by_id[s]["ls"] for s in later), default=span)
        package["ls"] = package["lf"] - package["months"]
        package["float"] = package["ls"] - package["es"]
    return span


def ancestors(package: dict, by_id: dict) -> set[str]:
    """Return every package this one waits for, directly or not."""
    found: set[str] = set()
    stack = list(package["after"])
    while stack:
        pid = stack.pop()
        if pid not in found:
            found.add(pid)
            stack.extend(by_id[pid]["after"])
    return found


def months_word(count: int) -> str:
    """Return '1 month' or 'N months'."""
    return "1 month" if count == 1 else f"{count} months"


def findings_for(data: dict) -> list[tuple[str, str]]:
    """Return (tag, message) pairs in tag order, then input order."""
    by_id = {p["id"]: p for p in data["packages"]}
    start = data["start"]
    found: dict[str, list[str]] = {tag: [] for tag in FINDING_TAGS}
    for pid in data["input_order"]:
        package = by_id[pid]
        begins = label(start + package["es"])
        ends = start + package["ef"] - 1
        if package["owner"] is None:
            found["NO-OWNER"].append(f"{pid} has no owner")
        if package["funding"] is None:
            found["UNFUNDED"].append(f"{pid} has no funding source")
        above = ancestors(package, by_id)
        for tag in package["needs"]:
            source = data["providers"].get(tag)
            if source is None:
                found["UNSOURCED"].append(
                    f"{pid} needs {tag}, which no package provides")
            elif source not in above:
                found["HIDDEN-PREREQ"].append(
                    f"{pid} needs {tag} from {source} but does not wait "
                    f"for it: {pid} starts {begins}, {source} finishes "
                    f"{label(start + by_id[source]['ef'] - 1)}")
        if package["deadline"] is not None and ends > package["deadline"]:
            late = ends - package["deadline"]
            found["LATE"].append(
                f"{pid} finishes {label(ends)}, {months_word(late)} after "
                f"its deadline {label(package['deadline'])}")
        if ends > data["horizon"]:
            over = ends - data["horizon"]
            found["OVER-HORIZON"].append(
                f"{pid} finishes {label(ends)}, {months_word(over)} after "
                f"the horizon {label(data['horizon'])}")
    return [(tag, message) for tag in FINDING_TAGS for message in found[tag]]


def report(data: dict) -> tuple[list[str], list[tuple[str, str]]]:
    """Return the printed lines and the findings."""
    packages = data["packages"]
    span = schedule(packages)
    start = data["start"]
    by_id = {p["id"]: p for p in packages}
    allowed = data["horizon"] - start + 1
    lines = [
        f"Roadmap check: {data['programme']}",
        f"Start {label(start)}, horizon {label(data['horizon'])} "
        f"({months_word(allowed)}), {len(packages)} packages",
        "",
        "Packages:",
    ]
    for pid in data["input_order"]:
        lines.append(f"  {pid:<13}{by_id[pid]['name']}")
    lines += [
        "",
        f"  {'id':<13}{'owner':<16}{'funding':<9}{'mo':>2}  "
        f"{'start':<9}{'finish':<9}{'float':>5}  deadline",
    ]
    for pid in data["input_order"]:
        package = by_id[pid]
        deadline = ("-" if package["deadline"] is None
                    else label(package["deadline"]))
        lines.append(
            f"  {pid:<13}{package['owner'] or '(none)':<16}"
            f"{package['funding'] or '(none)':<9}{package['months']:>2}  "
            f"{label(start + package['es']):<9}"
            f"{label(start + package['ef'] - 1):<9}"
            f"{package['float']:>5}  {deadline}")
    critical = [p["id"] for p in packages if p["float"] == 0]
    lines.append("")
    lines += textwrap.wrap(
        "Critical (float 0), in order: " + " > ".join(critical),
        width=76, subsequent_indent="  ")
    lines.append(f"Span: {months_word(span)}, {label(start)} to "
                 f"{label(start + span - 1)}")
    if span > GREEN_BOOK_MONTHS:
        lines += textwrap.wrap(
            f"Note: span over {GREEN_BOOK_MONTHS} months. As a single DPP "
            "this would need a special-case justification (Green Book "
            "para 1.1.12).", width=76, subsequent_indent="  ")
    findings = findings_for(data)
    lines.append("")
    if findings:
        lines.append("Findings:")
        for tag, message in findings:
            lines += textwrap.wrap(
                message, width=76, initial_indent=f"  {tag:<15}",
                subsequent_indent=" " * 17)
    else:
        lines.append("Findings: none")
    lines.append(
        f"Summary: {len(packages)} packages, span {months_word(span)}, "
        f"{len(critical)} critical; {len(findings)} "
        f"finding{'' if len(findings) == 1 else 's'}.")
    return lines, findings


def main(argv: list[str]) -> int:
    """Run the check and return the exit code."""
    if len(argv) != 2:
        print("usage: roadmap_check.py ROADMAP.json", file=sys.stderr)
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
