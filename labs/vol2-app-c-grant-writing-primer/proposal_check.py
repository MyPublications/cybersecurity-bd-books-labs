#!/usr/bin/env python3
"""Check research proposals against a funding call before they are submitted.

Reads a JSON file holding one call profile, the proposals written for it and
some worked evaluation marks. For each proposal the script checks:

1. the budget: line items add up to the stated total, the total sits inside
   the call's grant range, capped categories stay under their caps,
   no line uses an ineligible category, and student allowances match the
   student plan and its limits;
2. the timeline: duration, work packages, milestones (each with an objective
   and a verification method, and every objective with a milestone) and
   performance indicators (each with a calculation, baseline, target and
   verification method);
3. the team: one SPM, the allowed number of ASPMs and members, an
   industry-partner representative when the call requires one, years of
   service ahead, and other ongoing projects;
4. research integrity (the book's own rules): an ethics plan when people's
   data is used, a disclosure plan for vulnerability research, and a data
   plan naming an identifier, a licence and access conditions;
5. a self-score against the call's rubric.

It then works through the evaluation examples: the mean of three marks plus
a presentation-panel mean for Window 3, and for other windows the
more-than-20 rule and "the two closer evaluation marks".

Standard library only. Exit codes: 0 = no findings, 1 = findings,
2 = invalid input.
"""
from __future__ import annotations

import json
import sys
import textwrap
from itertools import combinations
from pathlib import Path

WIDTH = 78
ROLES = ("SPM", "ASPM", "Member")
FAIR = (("identifier", "F1", "persistent identifier"),
        ("licence", "R1.1", "usage licence"),
        ("access", "A1.2", "access conditions"))


class ProposalError(ValueError):
    """Raised when the input cannot be checked."""


def need(obj: dict, key: str, kind: type | tuple[type, ...]):
    if not isinstance(obj, dict):
        raise ProposalError(f"expected an object holding {key!r}")
    value = obj.get(key)
    if isinstance(value, bool) and kind is not bool:
        raise ProposalError(f"{key!r} has the wrong type")
    if not isinstance(value, kind):
        raise ProposalError(f"{key!r} is missing or has the wrong type")
    return value


def count(obj: dict, key: str, low: int = 0) -> int:
    value = need(obj, key, int)
    if value < low:
        raise ProposalError(f"{key!r} must be at least {low}")
    return value


def text(obj: dict, key: str) -> str:
    value = obj.get(key, "")
    if not isinstance(value, str):
        raise ProposalError(f"{key!r} must be text")
    return value.strip()


def marks_ok(values: list, high: float) -> bool:
    return all(isinstance(v, (int, float)) and not isinstance(v, bool)
               and 0 <= v <= high for v in values)


def fmt(x: float) -> str:
    return f"{x:.2f}".rstrip("0").rstrip(".")


def tk(n: int) -> str:
    return f"Tk {n:,}"


def validate_call(call: dict) -> None:
    need(call, "name", str)
    count(call, "max_months", 1)
    grant = need(call, "grant_tk", dict)
    if count(grant, "min") > count(grant, "max"):
        raise ProposalError("grant_tk min is above max")
    cats = set(need(call, "categories", list)) | set(need(call, "ineligible", dict))
    for cap in need(call, "caps", list):
        if need(cap, "category", str) not in cats:
            raise ProposalError(f"cap on unknown category {cap['category']!r}")
        if not 0 <= count(cap, "max_pct") <= 100:
            raise ProposalError("max_pct must be between 0 and 100")
        if "max_tk" in cap:
            count(cap, "max_tk")
    students = need(call, "students", dict)
    if need(students, "category", str) not in cats:
        raise ProposalError("students category is not a budget category")
    for level in need(students, "levels", dict).values():
        for key in ("max_count", "max_months", "max_monthly_tk"):
            count(level, key)
    team = need(call, "team", dict)
    for key in ("aspm", "members"):
        span = need(team, key, list)
        if len(span) != 2 or not all(isinstance(v, int) for v in span) or not (
                0 <= span[0] <= span[1]):
            raise ProposalError(f"team {key} must be [low, high]")
    need(team, "industry_member", bool)
    count(team, "min_service_years")
    count(team, "other_projects_limit_tk")
    ids = [need(c, "id", str) for c in need(call, "rubric", list)]
    if len(set(ids)) != len(ids):
        raise ProposalError("rubric ids must be unique")
    total = sum(need(c, "max", (int, float)) for c in call["rubric"])
    if round(total, 6) != 100:
        raise ProposalError(f"rubric totals {fmt(total)}, not 100")
    if not 0 <= need(call, "self_score_target", (int, float)) <= 100:
        raise ProposalError("self_score_target must be between 0 and 100")


def check_budget(call: dict, prop: dict) -> list[str]:
    out: list[str] = []
    budget = need(prop, "budget", dict)
    total = count(budget, "total_tk", 1)
    lines = need(budget, "lines", list)
    known = set(call["categories"]) | set(call["ineligible"])
    spent: dict[str, int] = {}
    for line in lines:
        cat = need(line, "category", str)
        if cat not in known:
            raise ProposalError(f"{prop['id']}: unknown category {cat!r}")
        spent[cat] = spent.get(cat, 0) + count(line, "tk")
        if cat in call["ineligible"]:
            out.append(f"[{call['ineligible'][cat]}] line "
                       f"{need(line, 'item', str)!r} is ineligible ({cat})")
    if sum(spent.values()) != total:
        out.append(f"[BOOK] budget lines add to {tk(sum(spent.values()))}, "
                   f"not the stated {tk(total)}")
    grant = call["grant_tk"]
    if not grant["min"] <= total <= grant["max"]:
        out.append(f"[{call['grant_basis']}] total {tk(total)} is outside "
                   f"{tk(grant['min'])} to {tk(grant['max'])}")
    for cap in call["caps"]:
        limit = total * cap["max_pct"] // 100
        limit = min(limit, cap.get("max_tk", limit))
        used = spent.get(cap["category"], 0)
        if used > limit:
            out.append(f"[{cap['basis']}] {cap['category']} {tk(used)} "
                       f"exceeds the cap of {tk(limit)}")
    rules = call["students"]
    planned, heads = 0, {level: 0 for level in rules["levels"]}
    for plan in need(prop, "students", list):
        level = need(plan, "level", str)
        if level not in rules["levels"]:
            raise ProposalError(f"{prop['id']}: unknown student level {level!r}")
        rule, n = rules["levels"][level], count(plan, "count", 1)
        months, rate = count(plan, "months", 1), count(plan, "monthly_tk")
        heads[level] += n
        planned += n * months * rate
        if months > rule["max_months"]:
            out.append(f"[{rules['basis']}] {level} allowance for {months} "
                       f"months; the maximum is {rule['max_months']}")
        if rate > rule["max_monthly_tk"]:
            out.append(f"[{rules['basis']}] {level} rate {tk(rate)} a month "
                       f"is above {tk(rule['max_monthly_tk'])}")
    for level, n in heads.items():
        if n > rules["levels"][level]["max_count"]:
            out.append(f"[{rules['basis']}] {n} {level} students; the maximum "
                       f"is {rules['levels'][level]['max_count']}")
    paid = spent.get(rules["category"], 0)
    if paid != planned:
        out.append(f"[BOOK] {rules['category']} lines {tk(paid)} differ from "
                   f"the student plan {tk(planned)}")
    return out


def check_timeline(call: dict, prop: dict) -> list[str]:
    out: list[str] = []
    months = count(prop, "months", 1)
    if months > call["max_months"]:
        out.append(f"[{call['duration_basis']}] {months} months exceeds the "
                   f"{call['max_months']}-month maximum")
    objectives = need(prop, "objectives", list)
    if not objectives or len(set(objectives)) != len(objectives):
        raise ProposalError(f"{prop['id']}: objectives must be unique and present")
    for wp in need(prop, "work_packages", list):
        start, end = count(wp, "start", 1), count(wp, "end", 1)
        if start > end or end > months:
            out.append(f"[BOOK] {need(wp, 'id', str)} runs from month {start} "
                       f"to {end} in a {months}-month project")
    covered = set()
    for ms in need(prop, "milestones", list):
        mid, obj = need(ms, "id", str), need(ms, "objective", str)
        if obj not in objectives:
            out.append(f"[ATFOM Annex 1a] milestone {mid} cites unknown "
                       f"objective {obj}")
        covered.add(obj)
        if not 1 <= count(ms, "month", 1) <= months:
            out.append(f"[BOOK] milestone {mid} falls in month {ms['month']}, "
                       f"outside the project")
        if not text(ms, "verification"):
            out.append(f"[ATFOM Annex 1a] milestone {mid} has no "
                       f"verification method")
    for obj in objectives:
        if obj not in covered:
            out.append(f"[W3b form] objective {obj} has no milestone")
    for ind in need(prop, "indicators", list):
        iid = need(ind, "id", str)
        if need(ind, "objective", str) not in objectives:
            out.append(f"[ATFOM Annex 1b] indicator {iid} cites unknown "
                       f"objective {ind['objective']}")
        missing = [k for k in ("baseline", "target") if ind.get(k) is None]
        missing += [k for k in ("calculation", "verification") if not text(ind, k)]
        if missing:
            out.append(f"[ATFOM Annex 1b] indicator {iid} has no "
                       f"{' or '.join(missing)}")
    return out


def check_team(call: dict, prop: dict) -> list[str]:
    out: list[str] = []
    rules, members = call["team"], need(prop, "team", list)
    roles = [need(m, "role", str) for m in members]
    if any(r not in ROLES for r in roles):
        raise ProposalError(f"{prop['id']}: role must be one of {ROLES}")
    for role, (low, high) in (("SPM", (1, 1)), ("ASPM", rules["aspm"]),
                              ("Member", rules["members"])):
        n = roles.count(role)
        if not low <= n <= high:
            want = str(low) if low == high else f"{low} to {high}"
            out.append(f"[{rules['basis']}] {n} {role}(s); the call wants {want}")
    if rules["industry_member"] and not any(
            need(m, "industry", bool) and m["role"] != "SPM" for m in members):
        out.append(f"[{rules['basis']}] no industry-partner representative "
                   f"among the ASPMs or members")
    for m in members:
        if need(m, "industry", bool):
            continue
        mid = need(m, "id", str)
        if m["role"] != "Member":
            years = need(m, "service_years", (int, float))
            if years < rules["min_service_years"]:
                out.append(f"[{rules['service_basis']}] {mid} ({m['role']}) has "
                           f"{fmt(years)} years of service ahead; "
                           f"{rules['min_service_years']} required")
        if count(m, "other_projects_tk") >= rules["other_projects_limit_tk"]:
            out.append(f"[{rules['projects_basis']}] {mid} already runs projects "
                       f"of {tk(m['other_projects_tk'])}; the limit is below "
                       f"{tk(rules['other_projects_limit_tk'])}")
    return out


def check_integrity(prop: dict) -> list[str]:
    out: list[str] = []
    res = need(prop, "research", dict)
    if need(res, "human_data", bool) and not text(res, "ethics_plan"):
        out.append("[BOOK; Menlo] people's data is used but there is no "
                   "ethics plan")
    if need(res, "vulnerability_research", bool) and not text(
            res, "disclosure_plan"):
        out.append("[BOOK; CERT CVD] vulnerability research but no "
                   "disclosure plan")
    plan = need(res, "data_plan", dict)
    for key, principle, words in FAIR:
        if not text(plan, key):
            out.append(f"[BOOK; FAIR {principle}] data plan names no {words}")
    return out


def self_score(call: dict, prop: dict) -> tuple[float, dict, list, list[str]]:
    scores = need(prop, "self_scores", dict)
    rubric = {c["id"]: c for c in call["rubric"]}
    for cid, mark in scores.items():
        if cid not in rubric:
            raise ProposalError(f"{prop['id']}: unknown rubric id {cid!r}")
        if isinstance(mark, bool) or not isinstance(mark, (int, float)) or not (
                0 <= mark <= rubric[cid]["max"]):
            raise ProposalError(f"{prop['id']}: {cid} must be 0 to "
                                f"{fmt(rubric[cid]['max'])}")
    sections: dict[str, list[float]] = {}
    gaps = []
    for c in call["rubric"]:
        got = scores.get(c["id"], 0)
        part = sections.setdefault(need(c, "section", str), [0, 0])
        part[0] += got
        part[1] += c["max"]
        gaps.append((-(c["max"] - got), len(gaps), c["id"], c["max"] - got))
    total = round(sum(p[0] for p in sections.values()), 6)
    top = [(cid, gap) for _, _, cid, gap in sorted(gaps)[:3] if gap > 0]
    out = []
    unscored = [c["id"] for c in call["rubric"] if c["id"] not in scores]
    if unscored:
        out.append(f"[BOOK] not self-scored: {', '.join(unscored)}")
    if total < call["self_score_target"]:
        out.append(f"[BOOK] self-score {fmt(total)} is below the team's "
                   f"target of {fmt(call['self_score_target'])}")
    return total, sections, top, out


def merit(ev: dict) -> str:
    marks = need(ev, "aep", list)
    if not marks_ok(marks, 100):
        raise ProposalError(f"{ev.get('id')}: AEP marks must be 0 to 100")
    if need(ev, "window3", bool):
        panel = need(ev, "panel", list)
        if len(marks) != 3 or not 1 <= len(panel) <= 6 or not marks_ok(panel, 10):
            raise ProposalError(f"{ev['id']}: Window 3 needs 3 AEP marks "
                                f"and 1 to 6 panel marks of 0 to 10")
        base, extra = sum(marks) / 3, sum(panel) / len(panel)
        return (f"Window 3: AEP mean {fmt(base)} + panel mean {fmt(extra)} "
                f"= {fmt(base + extra)} (out of 110)")
    if len(marks) not in (2, 3):
        raise ProposalError(f"{ev['id']}: give 2 AEP marks, or 2 and an EE mark")
    a, b = marks[:2]
    gap = abs(a - b)
    if len(marks) == 2:
        if gap > 20:
            return (f"AEPs {fmt(a)} and {fmt(b)} differ by {fmt(gap)} > 20: "
                    f"a third evaluator (EE) is needed")
        return (f"AEPs {fmt(a)} and {fmt(b)} differ by {fmt(gap)}, not more "
                f"than 20: score {fmt((a + b) / 2)}")
    if gap <= 20:
        raise ProposalError(f"{ev['id']}: an EE mark needs AEPs more than 20 apart")
    pairs = sorted((abs(x - y), (x + y) / 2, x, y) for x, y in combinations(marks, 2))
    head = f"AEPs {fmt(a)}, {fmt(b)}, EE {fmt(marks[2])}: "
    ties = {p[1] for p in pairs if p[0] == pairs[0][0]}
    if len(ties) > 1:
        return head + "two pairs are equally close; the rule does not say"
    _, mean, x, y = pairs[0]
    low, high = sorted((x, y))
    return head + f"closer pair {fmt(low)} and {fmt(high)}, score {fmt(mean)}"


def say(line: str, indent: str = "   ", more: str = "     ") -> None:
    print(textwrap.fill(line, WIDTH, initial_indent=indent,
                        subsequent_indent=more))


def run(data: dict) -> int:
    call = need(data, "call", dict)
    validate_call(call)
    props, total_findings = need(data, "proposals", list), 0
    if len({need(p, "id", str) for p in props}) != len(props):
        raise ProposalError("proposal ids must be unique")
    reports = []
    for prop in props:
        found = (check_budget(call, prop) + check_timeline(call, prop)
                 + check_team(call, prop) + check_integrity(prop))
        score, sections, top, extra = self_score(call, prop)
        reports.append((prop, score, sections, top, found + extra))
    lines = [merit(ev) for ev in need(data, "evaluations", list)]
    say(f"Call: {call['name']}", "", "  ")
    print(f"Rubric: {len(call['rubric'])} criteria, 100 marks; "
          f"team target {fmt(call['self_score_target'])}")
    for prop, score, sections, top, found in reports:
        print()
        say(f"{prop['id']} {need(prop, 'title', str)}", "", "   ")
        total = prop["budget"]["total_tk"]
        print(f"   {prop['months']} months; {tk(total)} "
              f"({fmt(total / 100000)} lakh)")
        parts = ", ".join(f"{s} {fmt(v[0])}/{fmt(v[1])}"
                          for s, v in sections.items())
        print(f"   self-score {fmt(score)}/100 ({parts})")
        print("   largest gaps: "
              + (", ".join(f"{c} {fmt(g)}" for c, g in top) or "none"))
        print(f"   {len(found)} finding{'s' * (len(found) != 1)}"
              + (":" if found else ""))
        for item in found:
            say(item, "   - ")
        total_findings += len(found)
    if lines:
        print()
        print(f"Evaluation arithmetic ({call['evaluation_basis']}):")
        for ev, line in zip(data["evaluations"], lines):
            say(f"{ev['id']} {line}")
    n = len(props)
    print(f"Summary: {n} proposal{'s' * (n != 1)}, {total_findings} "
          f"finding{'s' * (total_findings != 1)}")
    return 1 if total_findings else 0


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: proposal_check.py <proposals.json>", file=sys.stderr)
        return 2
    try:
        data = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
        return run(data)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
