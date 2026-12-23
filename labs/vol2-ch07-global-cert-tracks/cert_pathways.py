#!/usr/bin/env python3
"""Certification currency and pathway planner (teaching model).

Reads a JSON file holding a catalogue of certifications (fees, validity,
prerequisites, experience rules, retirement dates) and a list of people with
the certifications they hold and the ones they plan to take next. For each
person it reports:

1. the status of every held certification on the "as of" date: LIFETIME,
   ACTIVE, EXPIRING (within the warning window) or EXPIRED, and whether a
   retired certification can still be renewed;
2. continuing-education (CPE) shortfalls on certifications that are expiring;
3. for each planned certification, in order: whether it is retired, whether
   its prerequisites are held or planned earlier, whether the person has the
   required experience (otherwise passing gives Associate of ISC2), and its
   known cost (exam fee plus a first annual maintenance fee for a new ISC2
   member or associate);
4. whether the known cost of the plan fits the person's budget.

Fees are in US dollars as published; the model makes no currency conversion.
Standard library only. Exit codes: 0 = no findings, 1 = findings,
2 = invalid input.
"""
from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path


class PlanError(ValueError):
    """Raised when the input cannot be evaluated."""


def need(obj: dict, key: str, kind: type | tuple[type, ...]):
    if not isinstance(obj, dict):
        raise PlanError(f"expected an object holding {key!r}")
    value = obj.get(key)
    if isinstance(value, bool) and kind is not bool:
        raise PlanError(f"{key!r} has the wrong type")
    if not isinstance(value, kind):
        raise PlanError(f"{key!r} is missing or has the wrong type")
    return value


def day(text: object, what: str) -> date:
    try:
        return date.fromisoformat(text)  # type: ignore[arg-type]
    except (TypeError, ValueError) as exc:
        raise PlanError(f"{what} is not an ISO date") from exc


def add_years(start: date, years: int) -> date:
    try:
        return start.replace(year=start.year + years)
    except ValueError:  # 29 February in a non-leap year
        return start.replace(year=start.year + years, day=28)


def check_catalogue(cat: dict) -> None:
    for cid, c in cat.items():
        need(c, "vendor", str)
        fee = c.get("exam_usd")
        if fee is not None and (isinstance(fee, bool)
                                or not isinstance(fee, (int, float)) or fee < 0):
            raise PlanError(f"{cid}: exam_usd must be a non-negative number or null")
        years = c.get("valid_years")
        if years is not None and (isinstance(years, bool) or not isinstance(years, int)
                                  or years < 1):
            raise PlanError(f"{cid}: valid_years must be a positive integer or null")
        for ref in c.get("requires", []) + c.get("waiver_credentials", []):
            if ref not in cat:
                raise PlanError(f"{cid}: refers to unknown certification {ref!r}")
        if c.get("retired") is not None:
            day(c["retired"], f"{cid} retired")


def assess(person: dict, cat: dict, amf: dict, as_of: date,
           window: int) -> tuple[list[str], list[str], int, list[str]]:
    held_lines, plan_lines, findings = [], [], []
    held: set[str] = set()
    active: set[str] = set()
    isc2_paid = False
    for h in need(person, "holds", list):
        cid = need(h, "cert", str)
        if cid not in cat:
            raise PlanError(f"{person.get('id')}: unknown certification {cid!r}")
        c, earned = cat[cid], day(h.get("earned"), f"{cid} earned")
        if earned > as_of:
            raise PlanError(f"{cid}: earned date is after the as-of date")
        if c.get("available_from") and earned < day(c["available_from"], cid):
            raise PlanError(f"{cid}: could not be earned before {c['available_from']}")
        held.add(cid)
        if c.get("valid_years") is None:
            active.add(cid)
            held_lines.append(f"{cid:<9} earned {earned}  LIFETIME")
            continue
        expiry = add_years(earned, c["valid_years"])
        left = (expiry - as_of).days
        state = "EXPIRED" if left < 0 else "EXPIRING" if left <= window else "ACTIVE"
        line = f"{cid:<9} earned {earned}  expires {expiry}  {state}"
        if state != "EXPIRED":
            active.add(cid)
            isc2_paid = isc2_paid or c["vendor"] == "ISC2"
        retired = c.get("retired")
        held_lines.append(line)
        if retired and day(retired, cid) <= as_of and state != "EXPIRED":
            held_lines.append(f"{'':<9} retired {retired}; cannot be renewed")
            findings.append(f"{cid} was retired on {retired} and cannot be renewed; "
                            f"successor: {c.get('successor') or 'none named'}")
        if state == "EXPIRED":
            findings.append(f"{cid} expired on {expiry}")
        elif state == "EXPIRING":
            findings.append(f"{cid} expires on {expiry} ({left} days)")
            cycle, logged = c.get("cpe_cycle"), h.get("cpe", 0)
            if cycle and logged < cycle:
                findings.append(f"{cid} has {logged:g} of {cycle} CPE credits")
    months = need(person, "experience_months", int)
    degree = need(person, "degree", bool)
    cost = 0
    for cid in need(person, "plan", list):
        if cid not in cat:
            raise PlanError(f"{person.get('id')}: unknown certification {cid!r}")
        c = cat[cid]
        retired = c.get("retired")
        if retired and day(retired, cid) <= as_of:
            plan_lines.append(f"{cid:<9} retired {retired}")
            findings.append(f"{cid} in plan was retired on {retired}; "
                            f"successor: {c.get('successor') or 'none named'}")
            continue
        missing = [r for r in c.get("requires", []) if r not in held]
        if missing:
            plan_lines.append(f"{cid:<9} blocked: requires {', '.join(missing)}")
            findings.append(f"{cid} requires {', '.join(missing)} first")
            continue
        outcome = cid
        required = c.get("experience_months", 0)
        if required:
            waiver = c.get("waiver_months", 0) if degree or active & set(
                c.get("waiver_credentials", [])) else 0
            if months + waiver < required:
                outcome = "Associate of ISC2"
                findings.append(f"{cid}: experience {months + waiver} of {required} "
                                f"months; passing gives Associate of ISC2")
        fee = c.get("exam_usd")
        if fee is None:
            plan_lines.append(f"{cid:<9} fee varies by country -> {outcome}")
            findings.append(f"{cid} exam fee varies by country; check the local price")
        else:
            extra = 0
            if c["vendor"] == "ISC2" and not isc2_paid:
                extra = amf["associate"] if outcome != cid else amf["member"]
                isc2_paid = True
            cost += fee + extra
            note = f" + AMF {extra}" if extra else ""
            plan_lines.append(f"{cid:<9} {fee:g}{note} USD -> {outcome}")
        held.add(cid)
        active.add(cid)
    budget = need(person, "budget_usd", (int, float))
    if cost > budget:
        findings.append(f"known plan cost {cost:g} USD exceeds budget {budget:g} USD")
    return held_lines, plan_lines, cost, findings


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: cert_pathways.py PEOPLE.json", file=sys.stderr)
        return 2
    try:
        data = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise PlanError("top level must be a JSON object")
        as_of = day(data.get("as_of"), "as_of")
        window = need(data, "warning_days", int)
        cat = need(data, "catalogue", dict)
        amf = need(data, "isc2_amf_usd", dict)
        for key in ("member", "associate"):
            need(amf, key, (int, float))
        people = need(data, "people", list)
        if window < 0 or not cat or not people:
            raise PlanError("warning_days must be >= 0; catalogue and people non-empty")
        check_catalogue(cat)
        results = [(p, *assess(p, cat, amf, as_of, window)) for p in people]
    except (OSError, json.JSONDecodeError, PlanError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(f"Certification pathway report (as of {as_of}; warning window {window} days)")
    print("Fees are published list prices in USD; no currency conversion.")
    total = 0
    for person, held_lines, plan_lines, cost, findings in results:
        total += len(findings)
        print(f"\n{person['id']}  {person.get('role', '')}")
        print("  holds:")
        for line in held_lines or ["(none)"]:
            print(f"    {line}")
        print("  plan:")
        for line in plan_lines or ["(none)"]:
            print(f"    {line}")
        print(f"  known plan cost: {cost:g} USD (budget {person['budget_usd']:g} USD)")
        print(f"  findings: {len(findings)}")
        for f in findings:
            print(f"    - {f}")
    print(f"\nSummary: {len(results)} people, {total} findings")
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
