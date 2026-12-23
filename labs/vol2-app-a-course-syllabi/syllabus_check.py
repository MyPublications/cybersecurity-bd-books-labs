#!/usr/bin/env python3
"""Check course syllabi against a credit rule and basic design rules.

Reads a JSON file of course syllabi. Each course names a credit framework
(contact hours required per lecture credit and per lab credit), schedules
its teaching in blocks of weeks, lists course learning outcomes (CLOs)
mapped to programme outcomes (POs), and lists its assessments. For each
course the script:

1. adds up scheduled lecture and lab hours and compares them with the
   hours the framework requires for the course's credits;
2. flags weeks scheduled twice or outside the semester;
3. checks that assessment weights add up to 100;
4. flags any CLO that is never taught or never assessed;
5. flags any lab block that names a lab not in the known list;
6. for an offensive-security course, requires an isolated range, written
   rules of engagement and at least one CLO mapped to the ethics PO.

Standard library only. Exit codes: 0 = no findings, 1 = findings,
2 = invalid input.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path


class SyllabusError(ValueError):
    """Raised when the input cannot be evaluated."""


def need(obj: dict, key: str, kind: type | tuple[type, ...]):
    if not isinstance(obj, dict):
        raise SyllabusError(f"expected an object holding {key!r}")
    value = obj.get(key)
    if isinstance(value, bool) and kind is not bool:
        raise SyllabusError(f"{key!r} has the wrong type")
    if not isinstance(value, kind):
        raise SyllabusError(f"{key!r} is missing or has the wrong type")
    return value


def number(obj: dict, key: str) -> float:
    value = need(obj, key, (int, float))
    if value < 0:
        raise SyllabusError(f"{key!r} must not be negative")
    return value


def check_course(course: dict, data: dict) -> tuple[list[str], list[str]]:
    code = need(course, "code", str)
    frameworks = need(data, "frameworks", dict)
    name = need(course, "framework", str)
    if name not in frameworks:
        raise SyllabusError(f"{code}: unknown framework {name!r}")
    rule = frameworks[name]
    weeks_total = need(course, "semester_weeks", int)
    pos = set(need(data, "programme_outcomes", list))
    clos = {}
    for c in need(course, "clos", list):
        if need(c, "po", str) not in pos:
            raise SyllabusError(f"{code}: CLO {c.get('id')} maps to unknown PO")
        clos[need(c, "id", str)] = c["po"]
    findings, taught, used = [], set(), {}
    lecture = lab = 0.0
    for block in need(course, "schedule", list):
        weeks = need(block, "weeks", list)
        if len(weeks) != 2:
            raise SyllabusError(f"{code}: weeks must be [first, last]")
        first, last = weeks
        if not all(isinstance(w, int) and not isinstance(w, bool)
                   for w in (first, last)) or first > last:
            raise SyllabusError(f"{code}: weeks must be [first, last] integers")
        span = last - first + 1
        lecture += number(block, "lecture_hours") * span
        lab += number(block, "lab_hours") * span
        for clo in need(block, "clos", list):
            if clo not in clos:
                raise SyllabusError(f"{code}: schedule names unknown CLO {clo}")
            taught.add(clo)
        for week in range(first, last + 1):
            if week < 1 or week > weeks_total:
                findings.append(f"week {week} is outside the {weeks_total}-week "
                                "semester")
            elif week in used:
                findings.append(f"week {week} is scheduled twice")
            used[week] = True
        lab_id = block.get("lab")
        if lab_id is not None and lab_id not in need(data, "known_labs", list):
            findings.append(f"lab {lab_id!r} is not in the known lab list")
    lines = []
    for kind, got, credits_key, rate_key in (
            ("lecture", lecture, "lecture_credits", "lecture_hours_per_credit"),
            ("lab", lab, "lab_credits", "lab_hours_per_credit")):
        required = number(course, credits_key) * number(rule, rate_key)
        lines.append(f"{kind:<8} {got:5.1f} h scheduled, {required:5.1f} h required")
        if got < required:
            findings.append(f"{kind} hours {got:g} are below the {required:g} "
                            f"required by {name}")
    weights, assessed = 0, set()
    for a in need(course, "assessments", list):
        weights += number(a, "weight")
        for clo in need(a, "clos", list):
            if clo not in clos:
                raise SyllabusError(f"{code}: assessment names unknown CLO {clo}")
            assessed.add(clo)
    lines.append(f"assessment weights total {weights:g}")
    if weights != 100:
        findings.append(f"assessment weights total {weights:g}, not 100")
    for clo in clos:
        if clo not in taught:
            findings.append(f"{clo} is never taught")
        if clo not in assessed:
            findings.append(f"{clo} is never assessed")
    if need(course, "offensive", bool):
        ethics = need(data, "ethics_po", str)
        if not need(course, "isolated_range", bool):
            findings.append("offensive course without an isolated range")
        if not need(course, "rules_of_engagement", bool):
            findings.append("offensive course without written rules of engagement")
        if ethics not in clos.values():
            findings.append(f"offensive course has no CLO mapped to PO ({ethics})")
    return lines, findings


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: syllabus_check.py SYLLABI.json", file=sys.stderr)
        return 2
    try:
        data = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise SyllabusError("top level must be a JSON object")
        courses = need(data, "courses", list)
        if not courses:
            raise SyllabusError("courses must not be empty")
        results = [(c, *check_course(c, data)) for c in courses]
    except (OSError, json.JSONDecodeError, SyllabusError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    total = 0
    for course, lines, findings in results:
        total += len(findings)
        print(f"{course['code']}  {course.get('title', '')}  [{course['framework']}]")
        for line in lines:
            print(f"  {line}")
        print(f"  findings: {len(findings)}")
        for f in findings:
            print(f"    - {f}")
        print()
    n = len(results)
    print(f"Summary: {n} course{'s' * (n != 1)}, "
          f"{total} finding{'s' * (total != 1)}")
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
