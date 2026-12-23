#!/usr/bin/env python3
"""Curriculum coverage audit for a cybersecurity degree programme (teaching model).

Reads a programme file in JSON that lists the security-bearing courses of a
degree and, for each course, the contact hours it gives to each CSEC2017
knowledge area, the CSEC2017 crosscutting concepts it reinforces, and the
CyBOK 1.2 knowledge areas it draws on. It also reads the NICE Framework work
roles the programme says it prepares graduates for. It reports:

1. contact hours per CSEC2017 knowledge area (MISSING, THIN or OK against the
   programme's own threshold; CSEC2017 sets no hour count);
2. how many courses reinforce each crosscutting concept;
3. how many of the 21 CyBOK 1.2 knowledge areas the courses touch (shown for
   information: CyBOK is a body of knowledge, not a curriculum standard);
4. whether each target work role exists in NICE Framework Components v2.2.0.

Findings are raised for MISSING or THIN areas and concepts and for unknown
work roles. Standard library only.
Exit codes: 0 = no findings, 1 = findings reported, 2 = invalid input.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

CSEC_KAS = (
    "Data Security", "Software Security", "Component Security",
    "Connection Security", "System Security", "Human Security",
    "Organizational Security", "Societal Security",
)
CONCEPTS = (
    "Confidentiality", "Integrity", "Availability", "Risk",
    "Adversarial Thinking", "Systems Thinking",
)
CYBOK_KAS = (
    "Risk Management & Governance", "Law & Regulation", "Human Factors",
    "Privacy & Online Rights", "Malware & Attack Technologies",
    "Adversarial Behaviours", "Security Operations & Incident Management",
    "Forensics", "Cryptography", "Operating Systems & Virtualisation Security",
    "Distributed Systems Security", "Formal Methods for Security",
    "Authentication, Authorisation & Accountability", "Software Security",
    "Web & Mobile Security", "Secure Software Lifecycle",
    "Applied Cryptography", "Network Security", "Hardware Security",
    "Cyber Physical Systems", "Physical Layer and Telecommunications Security",
)
# Highest work-role number per category in NICE Framework Components v2.2.0
# (42 roles: OG-WRL-001..017, DD-WRL-001..009, IO-WRL-001..007,
# PD-WRL-001..007, IN-WRL-001..002).
NICE_V220 = {"OG": 17, "DD": 9, "IO": 7, "PD": 7, "IN": 2}
ROLE_PATTERN = re.compile(r"^([A-Z]{2})-WRL-(\d{3})$")


class CaseError(ValueError):
    """Raised when the programme file cannot be evaluated."""


def number(obj: dict, key: str, low: float = 0.0) -> float:
    value = obj.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise CaseError(f"{key!r} must be a number")
    if value < low:
        raise CaseError(f"{key!r} = {value} is out of range")
    return float(value)


def names(course: dict, key: str, allowed: tuple[str, ...]) -> list[str]:
    value = course.get(key, [])
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise CaseError(f"{course.get('code')}: {key!r} must be a list of names")
    for item in value:
        if item not in allowed:
            raise CaseError(f"{course.get('code')}: unknown {key} entry {item!r}")
    return value


def status(value: float, floor: float) -> str:
    return "MISSING" if value == 0 else "THIN" if value < floor else "OK"


def role_known(role: str) -> bool:
    match = ROLE_PATTERN.match(role)
    if not match:
        raise CaseError(f"malformed NICE work role ID {role!r}")
    category, serial = match.group(1), int(match.group(2))
    return 1 <= serial <= NICE_V220.get(category, 0)


def audit(case: dict) -> dict:
    params = case.get("parameters")
    courses = case.get("courses")
    roles = case.get("target_roles")
    if not isinstance(params, dict) or not isinstance(courses, list) or not courses:
        raise CaseError("'parameters' and a non-empty 'courses' list are required")
    if not isinstance(roles, list) or not all(isinstance(r, str) for r in roles):
        raise CaseError("'target_roles' must be a list of work role IDs")
    min_hours = number(params, "min_hours_per_ka", 1)
    min_courses = number(params, "min_courses_per_concept", 1)
    per_credit = number(params, "contact_hours_per_credit", 1)

    hours = dict.fromkeys(CSEC_KAS, 0.0)
    concept_courses: dict[str, list[str]] = {c: [] for c in CONCEPTS}
    cybok: set[str] = set()
    credits = 0.0
    for course in courses:
        if not isinstance(course, dict) or not isinstance(course.get("code"), str):
            raise CaseError("every course needs a 'code'")
        code = course["code"]
        course_credits = number(course, "credits", 0.5)
        mapping = course.get("csec_hours")
        if not isinstance(mapping, dict) or not mapping:
            raise CaseError(f"{code}: 'csec_hours' must map knowledge areas to hours")
        for ka in mapping:
            if ka not in CSEC_KAS:
                raise CaseError(f"{code}: unknown CSEC2017 knowledge area {ka!r}")
        course_hours = sum(number(mapping, ka) for ka in mapping)
        if course_hours > course_credits * per_credit:
            raise CaseError(
                f"{code}: {course_hours:g} mapped hours exceed "
                f"{course_credits:g} credits x {per_credit:g} contact hours")
        for ka in mapping:
            hours[ka] += mapping[ka]
        for concept in names(course, "concepts", CONCEPTS):
            concept_courses[concept].append(code)
        cybok.update(names(course, "cybok", CYBOK_KAS))
        credits += course_credits

    findings = []
    for ka in CSEC_KAS:
        state = status(hours[ka], min_hours)
        if state != "OK":
            findings.append(f"CSEC2017 {ka}: {hours[ka]:g} h ({state})")
    for concept in CONCEPTS:
        state = status(len(concept_courses[concept]), min_courses)
        if state != "OK":
            findings.append(f"Crosscutting concept {concept}: "
                            f"{len(concept_courses[concept])} course(s) ({state})")
    known = {role: role_known(role) for role in roles}
    findings += [f"NICE work role {r} is not in Components v2.2.0"
                 for r, ok in known.items() if not ok]
    return {
        "credits": credits, "hours": hours, "concepts": concept_courses,
        "cybok": cybok, "roles": known, "findings": findings,
        "min_hours": min_hours, "min_courses": min_courses,
    }


def report(case: dict, result: dict) -> list[str]:
    hours = result["hours"]
    lines = [
        f"Curriculum coverage report: {case.get('programme', 'unnamed programme')}",
        f"Courses: {len(case['courses'])} | credits: {result['credits']:g} | "
        f"mapped contact hours: {sum(hours.values()):g}",
        "Reference versions: CSEC2017 v1.0 | CyBOK 1.2 | NICE Components 2.2.0",
        "",
        f"CSEC2017 knowledge areas (threshold {result['min_hours']:g} h)",
    ]
    for ka in CSEC_KAS:
        state = status(hours[ka], result["min_hours"])
        lines.append(f"  {ka:<24}{hours[ka]:>5g} h  {state}")
    lines += ["", f"Crosscutting concepts (threshold {result['min_courses']:g} courses)"]
    for concept, codes in result["concepts"].items():
        state = status(len(codes), result["min_courses"])
        lines.append(f"  {concept:<22}{len(codes):>3}  {state:<8}{', '.join(codes)}")
    missing = [ka for ka in CYBOK_KAS if ka not in result["cybok"]]
    lines += ["", f"CyBOK 1.2 knowledge areas touched: "
              f"{len(CYBOK_KAS) - len(missing)} of {len(CYBOK_KAS)}"]
    lines += [f"  not touched: {ka}" for ka in missing]
    lines += ["", "NICE target work roles (Components v2.2.0)"]
    for role, ok in result["roles"].items():
        lines.append(f"  {role}  {'OK' if ok else 'UNKNOWN'}")
    covered = sorted({r[:2] for r, ok in result["roles"].items() if ok})
    lines.append(f"  categories covered: {', '.join(covered) or 'none'}")
    lines += ["", f"Findings ({len(result['findings'])})"]
    lines += [f"  {i}. {f}" for i, f in enumerate(result["findings"], 1)]
    return lines


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: curriculum_coverage.py PROGRAMME.json", file=sys.stderr)
        return 2
    try:
        case = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
        if not isinstance(case, dict):
            raise CaseError("top level must be a JSON object")
        result = audit(case)
    except (OSError, json.JSONDecodeError, CaseError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print("\n".join(report(case, result)))
    return 1 if result["findings"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
