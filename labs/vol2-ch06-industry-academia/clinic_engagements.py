#!/usr/bin/env python3
"""Readiness gate for university cybersecurity-clinic engagements (teaching model).

Reads a plan in JSON listing a clinic's supervisors and its planned engagements
with outside clients (small businesses, NGOs, schools) and decides, for each
engagement, GO or HOLD. An engagement is held when:

1. no memorandum of understanding (MoU) with the client is signed;
2. it includes technical testing (vulnerability scanning or penetration
   testing) without a signed written authorisation that names the targets and
   covers every day from the start date to the report due date;
3. a student has fewer training hours than the clinic's policy requires;
4. a supervisor would oversee more students than the policy allows
   (counted across all of that supervisor's engagements);
5. the client is high-risk and a student has no pseudonym;
6. the report is due later than the policy allows after the start date;
7. findings would be stored anywhere other than approved storage.

Standard library only. Exit codes: 0 = every engagement GO,
1 = at least one HOLD, 2 = invalid input.
"""
from __future__ import annotations

import ipaddress
import json
import sys
from datetime import date
from pathlib import Path

ACTIVITIES = {"awareness", "policy_review", "risk_assessment",
              "vulnerability_scan", "penetration_test"}
TESTING = {"vulnerability_scan", "penetration_test"}
RISK_LEVELS = {"standard", "high"}


class PlanError(ValueError):
    """Raised when the plan cannot be evaluated."""


def field(obj: dict, key: str, kind: type | tuple[type, ...]):
    if not isinstance(obj, dict):
        raise PlanError(f"expected an object holding {key!r}")
    value = obj.get(key)
    if isinstance(value, bool) and kind is not bool:
        raise PlanError(f"{key!r} has the wrong type")
    if not isinstance(value, kind):
        raise PlanError(f"{key!r} is missing or has the wrong type")
    return value


def day(obj: dict, key: str) -> date:
    try:
        return date.fromisoformat(field(obj, key, str))
    except ValueError as exc:
        raise PlanError(f"{key!r} is not an ISO date") from exc


def targets(scope: list) -> list[str]:
    nets = []
    for item in scope:
        try:
            if not isinstance(item, str):
                raise TypeError(item)
            nets.append(str(ipaddress.ip_network(item, strict=False)))
        except (TypeError, ValueError) as exc:
            raise PlanError(f"scope entry {item!r} is not an IP network") from exc
    return nets


def evaluate(plan: dict) -> tuple[list[dict], dict[str, int], int]:
    policy = field(plan, "policy", dict)
    min_hours = field(policy, "min_training_hours", (int, float))
    max_load = field(policy, "max_students_per_supervisor", int)
    max_days = field(policy, "max_report_days", int)
    supervisors = field(plan, "supervisors", list)
    engagements = field(plan, "engagements", list)
    if not engagements or min(min_hours, max_load, max_days) < 1:
        raise PlanError("policy values must be positive and engagements non-empty")
    if (not all(isinstance(s, str) for s in supervisors)
            or len(set(supervisors)) != len(supervisors)):
        raise PlanError("supervisors must be a list of unique IDs")

    students_of: dict[str, set[str]] = {s: set() for s in supervisors}
    for eng in engagements:
        sup = field(eng, "supervisor", str)
        if sup not in students_of:
            raise PlanError(f"{eng.get('id')}: unknown supervisor {sup!r}")
        for st in field(eng, "students", list):
            students_of[sup].add(field(st, "id", str))
    load = {sup: len(ids) for sup, ids in students_of.items()}

    results = []
    for eng in engagements:
        eid = field(eng, "id", str)
        listed = field(eng, "activities", list)
        if not all(isinstance(a, str) for a in listed):
            raise PlanError(f"{eid}: activities must be names")
        activities = set(listed)
        if not activities or not activities <= ACTIVITIES:
            raise PlanError(f"{eid}: unknown or empty activities")
        risk = field(eng, "risk", str)
        if risk not in RISK_LEVELS:
            raise PlanError(f"{eid}: risk must be 'standard' or 'high'")
        start, due = day(eng, "start"), day(eng, "report_due")
        if due < start:
            raise PlanError(f"{eid}: report_due is before start")
        reasons = []
        if not field(eng, "mou_signed", bool):
            reasons.append("no signed MoU with the client")
        if activities & TESTING:
            auth = eng.get("authorisation")
            if not isinstance(auth, dict) or not field(auth, "signed", bool):
                reasons.append("technical testing without signed authorisation")
            else:
                scope = targets(field(auth, "scope", list))
                valid_from, valid_to = day(auth, "valid_from"), day(auth, "valid_to")
                if not scope:
                    reasons.append("authorisation names no targets")
                if start < valid_from or due > valid_to:
                    reasons.append(f"authorisation {valid_from}..{valid_to} does not "
                                   f"cover {start}..{due}")
        for st in field(eng, "students", list):
            hours = field(st, "training_hours", (int, float))
            if hours < min_hours:
                reasons.append(f"student {st['id']} has {hours:g} of "
                               f"{min_hours:g} training hours")
            if risk == "high" and not st.get("pseudonym"):
                reasons.append(f"student {st['id']} has no pseudonym "
                               f"for a high-risk client")
        if load[eng["supervisor"]] > max_load:
            reasons.append(f"supervisor {eng['supervisor']} would oversee "
                           f"{load[eng['supervisor']]} students (limit {max_load})")
        span = (due - start).days
        if span > max_days:
            reasons.append(f"report due {span} days after start (limit {max_days})")
        if field(eng, "data_store", str) != "approved":
            reasons.append("findings would not be kept in approved storage")
        results.append({"id": eid, "client": eng.get("client", ""),
                        "activities": sorted(activities), "reasons": reasons})
    return results, load, max_load


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: clinic_engagements.py PLAN.json", file=sys.stderr)
        return 2
    try:
        plan = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
        if not isinstance(plan, dict):
            raise PlanError("top level must be a JSON object")
        results, load, max_load = evaluate(plan)
    except (OSError, json.JSONDecodeError, PlanError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(f"Clinic readiness report: {plan.get('clinic', 'unnamed clinic')}")
    print("Supervisor load: " + ", ".join(
        f"{sup} {n}/{max_load}" for sup, n in load.items()))
    held = 0
    for r in results:
        verdict = "HOLD" if r["reasons"] else "GO"
        held += bool(r["reasons"])
        print(f"\n{r['id']}  {verdict:<4}  {r['client']}")
        print(f"    activities: {', '.join(r['activities'])}")
        for reason in r["reasons"]:
            print(f"    - {reason}")
    print(f"\nSummary: {len(results) - held} GO, {held} HOLD")
    return 1 if held else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
