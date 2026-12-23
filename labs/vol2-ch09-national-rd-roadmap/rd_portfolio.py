#!/usr/bin/env python3
"""Check a national cybersecurity R&D funding round (teaching model).

Reads a JSON file with a budget, priority areas, portfolio rules and
candidate projects. The script:

1. drops projects whose panel score is below the minimum;
2. funds the rest in order of score (ties: lower cost, then id) while they
   fit the remaining budget, and lists the ones that did not fit;
3. checks that each priority area receives at least its minimum share of
   the budget;
4. checks the funded mix of basic research, applied research and
   experimental development against the policy bounds;
5. checks that no institution receives more than the maximum share of the
   funded total;
6. checks every funded project: a project that ends at TRL 7 or above
   (operational environment) must name a deployment partner, and every
   indicator must state a baseline, a target and a data source.

Standard library only. Exit codes: 0 = no findings, 1 = findings,
2 = invalid input.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

TYPES = ("basic", "applied", "experimental")


class PortfolioError(ValueError):
    """Raised when the input cannot be evaluated."""


def need(obj: dict, key: str, kind: type | tuple[type, ...]):
    if not isinstance(obj, dict):
        raise PortfolioError(f"expected an object holding {key!r}")
    value = obj.get(key)
    if isinstance(value, bool) or not isinstance(value, kind):
        raise PortfolioError(f"{key!r} is missing or has the wrong type")
    return value


def share(obj: dict, key: str) -> float:
    value = need(obj, key, (int, float))
    if not 0 <= value <= 1:
        raise PortfolioError(f"{key!r} must be between 0 and 1")
    return value


def load(data: dict) -> tuple[dict, list]:
    policy = need(data, "policy", dict)
    rules = {"budget": need(policy, "budget", (int, float)),
             "min_score": need(policy, "min_score", (int, float)),
             "max_institution_share": share(policy, "max_institution_share"),
             "partner_from_trl": need(policy, "partner_from_trl", int)}
    if rules["budget"] <= 0:
        raise PortfolioError("budget must be positive")
    rules["priorities"] = {}
    for p in need(data, "priorities", list):
        rules["priorities"][need(p, "id", str)] = share(p, "min_share")
    mix = need(policy, "type_mix", dict)
    rules["type_mix"] = {}
    for t in TYPES:
        bounds = need(mix, t, list)
        if len(bounds) != 2 or any(isinstance(b, bool)
                                   or not isinstance(b, (int, float))
                                   for b in bounds):
            raise PortfolioError(f"type_mix {t!r} must be [low, high]")
        low, high = bounds
        if not 0 <= low <= high <= 1:
            raise PortfolioError(f"type_mix {t!r} must be [low, high] in 0..1")
        rules["type_mix"][t] = (low, high)
    projects = need(data, "projects", list)
    if not projects or not rules["priorities"]:
        raise PortfolioError("priorities and projects must not be empty")
    seen = set()
    for pr in projects:
        pid = need(pr, "id", str)
        if pid in seen:
            raise PortfolioError(f"duplicate project id {pid}")
        seen.add(pid)
        if need(pr, "priority", str) not in rules["priorities"]:
            raise PortfolioError(f"{pid}: unknown priority {pr['priority']}")
        if need(pr, "type", str) not in TYPES:
            raise PortfolioError(f"{pid}: type must be one of {TYPES}")
        start, end = need(pr, "trl_start", int), need(pr, "trl_end", int)
        if not 1 <= start <= end <= 9:
            raise PortfolioError(f"{pid}: TRLs must satisfy 1 <= start <= end <= 9")
        if need(pr, "cost", (int, float)) <= 0:
            raise PortfolioError(f"{pid}: cost must be positive")
        need(pr, "score", (int, float))
        need(pr, "institution", str)
        if pr.get("partner") is not None and not isinstance(pr["partner"], str):
            raise PortfolioError(f"{pid}: partner must be text or null")
        for k in need(pr, "kpis", list):
            need(k, "name", str)
    return rules, projects


def select(rules: dict, projects: list) -> tuple[list, list, list]:
    eligible = [p for p in projects if p["score"] >= rules["min_score"]]
    below = [p for p in projects if p["score"] < rules["min_score"]]
    eligible.sort(key=lambda p: (-p["score"], p["cost"], p["id"]))
    funded, unfunded, left = [], [], rules["budget"]
    for p in eligible:
        if p["cost"] <= left:
            funded.append(p)
            left -= p["cost"]
        else:
            unfunded.append((p, left))
    return funded, unfunded, below


def check(rules: dict, projects: list) -> tuple[list[str], list[str]]:
    funded, unfunded, below = select(rules, projects)
    budget = rules["budget"]
    total = sum(p["cost"] for p in funded)
    lines = ["funded (by score):"]
    lines += [f"  {p['id']:<4} {p['score']:>3}  {p['cost']:>4}  {p['priority']:<7}"
              f" {p['type']:<12} TRL {p['trl_start']}-{p['trl_end']}"
              for p in funded]
    lines += [f"  {p['id']:<4} {p['score']:>3}  {p['cost']:>4}  did not fit "
              f"(remaining {left})" for p, left in unfunded]
    lines += [f"  {p['id']:<4} {p['score']:>3}  below minimum score "
              f"{rules['min_score']}" for p in below]
    lines.append(f"funded total {total} of {budget} ({total / budget:.1%})")
    findings = []
    lines.append("priority shares of budget:")
    for pid, minimum in rules["priorities"].items():
        got = sum(p["cost"] for p in funded if p["priority"] == pid) / budget
        lines.append(f"  {pid:<7} {got:6.1%}  (minimum {minimum:.0%})")
        if got < minimum:
            findings.append(f"priority {pid} gets {got:.1%} of the budget, "
                            f"below its minimum of {minimum:.0%}")
    lines.append("R&D type shares of funded total:")
    for t, (low, high) in rules["type_mix"].items():
        got = sum(p["cost"] for p in funded if p["type"] == t) / total if total else 0
        lines.append(f"  {t:<12} {got:6.1%}  (bounds {low:.0%}-{high:.0%})")
        if not low <= got <= high:
            findings.append(f"{t} share {got:.1%} is outside {low:.0%}-{high:.0%}")
    lines.append("institution shares of funded total (maximum "
                 f"{rules['max_institution_share']:.0%}):")
    for inst in sorted({p["institution"] for p in funded}):
        got = sum(p["cost"] for p in funded if p["institution"] == inst) / total
        lines.append(f"  {inst:<12} {got:6.1%}")
        if got > rules["max_institution_share"]:
            findings.append(f"{inst} holds {got:.1%} of funding (maximum "
                            f"{rules['max_institution_share']:.0%})")
    for p in funded:
        if p["trl_end"] >= rules["partner_from_trl"] and not p.get("partner"):
            findings.append(f"{p['id']} ends at TRL {p['trl_end']} but names no "
                            "deployment partner")
        for k in p["kpis"]:
            missing = [f for f in ("baseline", "target", "source")
                       if k.get(f) in (None, "")]
            if missing:
                findings.append(f"{p['id']} indicator '{k['name']}' has no "
                                + " or ".join(missing))
    return lines, findings


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: rd_portfolio.py ROUND.json", file=sys.stderr)
        return 2
    try:
        data = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise PortfolioError("top level must be a JSON object")
        rules, projects = load(data)
        lines, findings = check(rules, projects)
    except (OSError, json.JSONDecodeError, PortfolioError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(f"R&D funding round check: {data.get('round', '?')}")
    print("Amounts are fictional teaching units.\n")
    for line in lines:
        print(line)
    print(f"\nfindings: {len(findings)}")
    for f in findings:
        print(f"  - {f}")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
