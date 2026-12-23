#!/usr/bin/env python3
"""Score candidate security tools and test whether the choice is robust.

Reads a JSON file that describes an intended use, a selection policy,
weighted criteria and candidate tools grouped by category. For each tool the
script:

1. applies hard gates: an archived or moved repository, a last release older
   than the policy allows, a licence the organisation does not allow for its
   intended use, and a need for network access when offline operation is
   required;
2. computes a weighted score from criterion scores between 0 and 5.

For each category it ranks the tools that pass every gate (ties: lower id
first), names the winner, and ranks again with each criterion weight in turn
multiplied by (1 - s) and (1 + s), where s is the sensitivity, renormalising
the weights each time. Findings are: every tool that fails a gate, every
category with no eligible tool, and every category whose winner changes under
one of those weight shifts.

Standard library only. Exit codes: 0 = no findings, 1 = findings,
2 = invalid input.
"""
from __future__ import annotations

import json
import sys
import textwrap
from datetime import date
from pathlib import Path

USES = ("internal", "embed", "service")
WIDTH = 78


class MatrixError(ValueError):
    """Raised when the input cannot be evaluated."""


def need(obj: dict, key: str, kind: type | tuple[type, ...]):
    if not isinstance(obj, dict):
        raise MatrixError(f"expected an object holding {key!r}")
    value = obj.get(key)
    if isinstance(value, bool) and kind is not bool:
        raise MatrixError(f"{key!r} has the wrong type")
    if not isinstance(value, kind):
        raise MatrixError(f"{key!r} is missing or has the wrong type")
    return value


def number(obj: dict, key: str, low: float, high: float) -> float:
    value = need(obj, key, (int, float))
    if not low <= value <= high:
        raise MatrixError(f"{key!r} must be between {low} and {high}")
    return value


def day(obj: dict, key: str) -> date:
    try:
        return date.fromisoformat(need(obj, key, str))
    except ValueError as exc:
        raise MatrixError(f"{key!r} is not a YYYY-MM-DD date") from exc


def score(tool: dict, weights: dict[str, float]) -> float:
    return round(sum(w * tool["scores"][c] for c, w in weights.items()), 9)


def ranked(tools: list[dict], weights: dict[str, float]) -> list[dict]:
    return sorted(tools, key=lambda t: (-score(t, weights), t["id"]))


def shifted(weights: dict[str, float], crit: str, factor: float) -> dict:
    new = dict(weights)
    new[crit] *= factor
    total = sum(new.values())
    return {c: w / total for c, w in new.items()}


def gate(tool: dict, data: dict, as_of: date) -> list[str]:
    use, policy = data["use"], data["policy"]
    reasons = []
    if need(tool, "archived", bool):
        reasons.append("repository archived")
    moved = tool.get("moved_to")
    if moved is not None:
        if not isinstance(moved, str) or not moved:
            raise MatrixError(f"{tool['id']}: 'moved_to' must be text or null")
        reasons.append(f"repository moved to {moved}")
    age = (as_of - day(tool, "latest_release")).days
    if age < 0:
        raise MatrixError(f"{tool['id']}: release date is after as_of")
    if age > policy["max_release_age_days"]:
        reasons.append(f"last release {age} days before {as_of}")
    licence = need(tool, "licence", str)
    if licence not in policy["licences_allowed"][use["distribution"]]:
        reasons.append(f"licence {licence} not allowed for "
                       f"{use['distribution']} use")
    if use["offline_required"] and not need(tool, "offline", bool):
        reasons.append("needs network access; offline use required")
    return reasons


def validate(data: dict) -> tuple[date, dict[str, float], float]:
    if not isinstance(data, dict):
        raise MatrixError("top level must be a JSON object")
    need(data, "title", str)
    as_of = day(data, "as_of")
    use = need(data, "use", dict)
    if need(use, "distribution", str) not in USES:
        raise MatrixError(f"distribution must be one of {', '.join(USES)}")
    need(use, "offline_required", bool)
    policy = need(data, "policy", dict)
    max_age = need(policy, "max_release_age_days", int)
    if max_age < 0:
        raise MatrixError("'max_release_age_days' must not be negative")
    allowed = need(policy, "licences_allowed", dict)
    names = need(allowed, use["distribution"], list)
    if not all(isinstance(n, str) for n in names):
        raise MatrixError("licence names must be text")
    sens = number(policy, "sensitivity", 0, 0.9)
    if sens == 0:
        raise MatrixError("'sensitivity' must be above 0")
    weights = need(data, "criteria", dict)
    if not weights:
        raise MatrixError("criteria must not be empty")
    for crit in weights:
        if number(weights, crit, 0, 1) == 0:
            raise MatrixError(f"weight for {crit!r} must be above 0")
    if abs(sum(weights.values()) - 1) > 1e-6:
        raise MatrixError("criterion weights must add up to 1")
    tools = need(data, "tools", list)
    if not tools:
        raise MatrixError("tools must not be empty")
    seen = set()
    for tool in tools:
        tid = need(tool, "id", str)
        if tid in seen:
            raise MatrixError(f"duplicate tool id {tid}")
        seen.add(tid)
        need(tool, "name", str)
        need(tool, "category", str)
        scores = need(tool, "scores", dict)
        if set(scores) != set(weights):
            raise MatrixError(f"{tid}: scores must cover exactly the criteria")
        for crit in weights:
            number(scores, crit, 0, 5)
    return as_of, weights, sens


def evaluate(data: dict) -> tuple[list[str], list[str]]:
    as_of, weights, sens = validate(data)
    use, policy = data["use"], data["policy"]
    allowed = ", ".join(sorted(policy["licences_allowed"][use["distribution"]]))
    head = [f"Tool evaluation: {data['title']}",
            f"As of {as_of}; use: {use['distribution']}; offline required: "
            f"{'yes' if use['offline_required'] else 'no'}",
            f"Gates: last release within {policy['max_release_age_days']} "
            f"days; licences allowed for {use['distribution']} use: {allowed}",
            "Weights: " + ", ".join(f"{c} {w:g}" for c, w in weights.items()),
            f"Sensitivity: each weight x{1 - sens:g} and x{1 + sens:g}, "
            "renormalised"]
    lines = [textwrap.fill(h, WIDTH, subsequent_indent="  ") for h in head]
    findings = []
    categories: dict[str, list[dict]] = {}
    for tool in data["tools"]:
        categories.setdefault(tool["category"], []).append(tool)
    for cat, tools in categories.items():
        lines += ["", f"[{cat}]"]
        eligible = []
        for tool in ranked(tools, weights):
            reasons = gate(tool, data, as_of)
            lines.append(f"  {tool['id']:<3} {tool['name']:<15} "
                         f"{score(tool, weights):4.2f}  "
                         f"{'gated' if reasons else 'eligible'}")
            lines += [f"        gate: {r}" for r in reasons]
            if reasons:
                findings.append(f"{cat}/{tool['id']} {tool['name']}: "
                                + "; ".join(reasons))
            else:
                eligible.append(tool)
        if not eligible:
            lines.append("  winner: none (no tool passes every gate)")
            findings.append(f"{cat}: no eligible tool")
            continue
        best = eligible[0]
        if len(eligible) == 1:
            lines.append(f"  winner: {best['name']} (only eligible tool)")
            continue
        margin = score(best, weights) - score(eligible[1], weights)
        lines.append(f"  winner: {best['name']} (margin {margin:.2f} over "
                     f"{eligible[1]['name']})")
        flips = []
        for crit in weights:
            for factor in (1 - sens, 1 + sens):
                top = ranked(eligible, shifted(weights, crit, factor))[0]
                if top is not best:
                    flips.append(f"{crit} x{factor:g} -> {top['name']}")
        if flips:
            lines.append(f"  UNSTABLE under {len(flips)} of {2 * len(weights)} "
                         "weight shifts:")
            lines += [f"    {f}" for f in flips]
            findings.append(f"{cat}: winner changes when "
                            + "; ".join(flips))
        else:
            lines.append("  stable under every weight shift")
    return lines, findings


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: tool_matrix.py MATRIX.json", file=sys.stderr)
        return 2
    try:
        data = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
        lines, findings = evaluate(data)
    except (OSError, json.JSONDecodeError, MatrixError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print("\n".join(lines))
    print(f"\nFindings: {len(findings)}")
    for i, finding in enumerate(findings, 1):
        print(textwrap.fill(finding, WIDTH, initial_indent=f"  {i}. ",
                            subsequent_indent="     "))
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
