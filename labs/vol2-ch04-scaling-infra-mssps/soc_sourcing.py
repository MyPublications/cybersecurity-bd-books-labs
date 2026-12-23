#!/usr/bin/env python3
"""SOC sourcing, log-tiering and DFIR cost model for a consortium (teaching model).

Reads a case file in JSON describing several small institutions and compares,
per member and per year, in illustrative cost units:

1. three ways to get 24/7 monitoring: an in-house SOC, a managed security
   services provider (MSSP), and a SOC shared by the consortium (cost split by
   endpoints or equally). Shift staffing uses the 24/7 FTE floor from
   Volume 1, Chapter 4: ceil(168 x seats / (hours_per_week x (1 - leave)));
2. tiered log storage (hot days + compressed cold days) against keeping every
   day in hot storage, and whether the policy meets the required retention;
3. an in-house forensic examiner against an external DFIR retainer, with the
   break-even number of incidents per year.

It reports findings for retention shortfalls and for any sourced option that
keeps no internal staff to oversee the provider. Standard library only.
Exit codes: 0 = no findings, 1 = findings reported, 2 = invalid input.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

HOURS_PER_WEEK = 168


class CaseError(ValueError):
    """Raised when the case file cannot be evaluated."""


def number(obj: dict, key: str, low: float = 0.0, high: float | None = None) -> float:
    value = obj.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise CaseError(f"{key!r} must be a number")
    if value < low or (high is not None and value > high):
        raise CaseError(f"{key!r} = {value} is out of range")
    return float(value)


def fte_floor(seats: float, hours_per_week: float, leave: float) -> int:
    """Minimum shift FTEs to keep `seats` analysts on duty 24/7 (Vol 1, Ch 4)."""
    return math.ceil(HOURS_PER_WEEK * seats / (hours_per_week * (1 - leave)))


def soc_costs(case: dict) -> tuple[dict[str, dict[str, float]], dict[str, float]]:
    """Annual cost per member for each option, plus shared-SOC facts."""
    cpf = number(case, "cost_per_fte", 1)
    staff = case["staffing"]
    hours = number(staff, "hours_per_week", 1, HOURS_PER_WEEK)
    leave = number(staff, "leave_fraction", 0, 0.9)
    opt = case["options"]
    ih, ms, sh = opt["in_house"], opt["mssp"], opt["shared_soc"]
    members = case["members"]
    total_ep = sum(number(m, "endpoints", 1) for m in members)

    ih_fte = fte_floor(number(ih, "seats", 1), hours, leave) + number(ih, "lead_fte")
    sh_shift = fte_floor(number(sh, "seats", 1), hours, leave)
    sh_total = (sh_shift + number(sh, "lead_fte")) * cpf + number(sh, "tooling")
    split = sh.get("split")
    if split not in ("endpoints", "equal"):
        raise CaseError("shared_soc.split must be 'endpoints' or 'equal'")

    costs: dict[str, dict[str, float]] = {}
    for m in members:
        ep = m["endpoints"]
        share = ep / total_ep if split == "endpoints" else 1 / len(members)
        costs[m["name"]] = {
            "in_house": ih_fte * cpf + number(ih, "tooling_per_member"),
            "mssp": (ep * number(ms, "fee_per_endpoint")
                     + number(ms, "onboarding") / number(ms, "contract_years", 1)
                     + number(ms, "liaison_fte") * cpf),
            "shared": share * sh_total + number(sh, "liaison_fte_per_member") * cpf,
        }
    facts = {"ih_fte": ih_fte, "sh_shift": sh_shift, "sh_fte": sh_shift + sh["lead_fte"],
             "sh_total": sh_total, "total_ep": total_ep}
    return costs, facts


def log_costs(member: dict, policy: dict) -> dict[str, float]:
    """Steady-state annual storage cost: tiered vs all-hot."""
    gb = number(member, "log_gb_per_day")
    hot = number(policy, "hot_days")
    cold = number(policy, "cold_days")
    ratio = number(policy, "cold_compression_ratio", 1)
    hot_price = number(policy, "hot_price_per_gb_month")
    cold_price = number(policy, "cold_price_per_gb_month")
    tiered = 12 * (gb * hot * hot_price + gb * cold / ratio * cold_price)
    all_hot = 12 * gb * (hot + cold) * hot_price
    return {"gb": gb, "hot": hot, "cold": cold, "days": hot + cold,
            "tiered": tiered, "all_hot": all_hot,
            "saving": 1 - tiered / all_hot if all_hot else 0.0}


def dfir(case: dict) -> tuple[float, float, float, float]:
    d = case["dfir"]
    in_house = number(d, "examiner_fte") * case["cost_per_fte"] + number(d, "lab_tooling")
    fee = number(d, "retainer_fee")
    per_incident = number(d, "cost_per_incident_external", 0.01)
    break_even = (in_house - fee) / per_incident
    return in_house, fee, per_incident, break_even


def run(case: dict) -> tuple[list[str], bool]:
    for key in ("cost_per_fte", "staffing", "members", "options", "log_policy", "dfir"):
        if key not in case:
            raise CaseError(f"missing top-level key {key!r}")
    names = [m.get("name") for m in case["members"]]
    if len(names) < 2 or len(set(names)) != len(names) or None in names:
        raise CaseError("need at least two members with unique names")
    costs, f = soc_costs(case)
    staff = case["staffing"]
    rule = "-" * 72
    lines = [f"Case {case.get('case_id', '?')} | {len(names)} members | "
             f"{f['total_ep']:,.0f} endpoints | cost units: {case.get('currency', 'CU')}",
             f"24/7 FTE floor per seat: ceil(168 / ({staff['hours_per_week']:g} x "
             f"(1 - {staff['leave_fraction']:g}))) = "
             f"{fte_floor(1, staff['hours_per_week'], staff['leave_fraction'])}", rule,
             "SOC sourcing, annual cost per member",
             f"{'MEMBER':<10} {'ENDPOINTS':>9} {'IN-HOUSE':>9} {'MSSP':>8} "
             f"{'SHARED':>8}  LOWEST"]
    labels = {"in_house": "IN-HOUSE", "mssp": "MSSP", "shared": "SHARED"}
    for m in case["members"]:
        c = costs[m["name"]]
        best = min(c, key=lambda k: (c[k], k))
        lines.append(f"{m['name']:<10} {m['endpoints']:>9,} {c['in_house']:>9,.0f} "
                     f"{c['mssp']:>8,.0f} {c['shared']:>8,.0f}  {labels[best]}")
    totals = {k: sum(c[k] for c in costs.values()) for k in labels}
    lines.append(f"{'TOTAL':<10} {'':>9} {totals['in_house']:>9,.0f} "
                 f"{totals['mssp']:>8,.0f} {totals['shared']:>8,.0f}")
    sh = case["options"]["shared_soc"]
    lines.append(f"In-house: {f['ih_fte']:g} FTE per member. Shared SOC: "
                 f"{sh['seats']:g} seats, {f['sh_fte']:g} FTE, {f['sh_total']:,.0f} per year, "
                 f"split by {sh['split']}.")

    findings: list[str] = []
    for label, key in (("MSSP", case["options"]["mssp"].get("liaison_fte")),
                       ("Shared SOC", sh.get("liaison_fte_per_member"))):
        if key == 0:
            findings.append(f"{label}: no internal FTE retained to oversee the provider")

    policy = case["log_policy"]
    required = number(policy, "required_days", 1)
    lines += [rule, f"Log storage, annual cost per member (required retention "
              f"{required:g} days)",
              f"{'MEMBER':<10} {'GB/DAY':>6} {'HOT':>4} {'COLD':>4} {'DAYS':>5} "
              f"{'TIERED':>7} {'ALL-HOT':>8} {'SAVING':>7}  RETENTION"]
    for m in case["members"]:
        member_policy = {**policy, **m.get("log_policy_override", {})}
        lc = log_costs(m, member_policy)
        ok = lc["days"] >= required
        if not ok:
            findings.append(f"{m['name']}: log retention {lc['days']:g} days is below "
                            f"the required {required:g} days")
        lines.append(f"{m['name']:<10} {lc['gb']:>6.1f} {lc['hot']:>4g} {lc['cold']:>4g} "
                     f"{lc['days']:>5g} {lc['tiered']:>7,.0f} {lc['all_hot']:>8,.0f} "
                     f"{lc['saving']:>7.1%}  {'OK' if ok else 'SHORT'}")

    in_house, fee, per_incident, break_even = dfir(case)
    lines += [rule, f"DFIR: in-house examiner {in_house:,.0f} per year vs retainer "
              f"{fee:,.0f} + {per_incident:,.0f} per incident; break-even "
              f"{break_even:.2f} incidents/year",
              f"{'MEMBER':<10} {'INCIDENTS':>9} {'IN-HOUSE':>9} {'RETAINER':>9}  LOWER"]
    for m in case["members"]:
        n = number(m, "expected_incidents_per_year")
        retainer = fee + n * per_incident
        lower = "RETAINER" if retainer < in_house else "IN-HOUSE"
        lines.append(f"{m['name']:<10} {n:>9g} {in_house:>9,.0f} {retainer:>9,.0f}  {lower}")

    lines.append(rule)
    lines.append(f"Findings: {len(findings)}")
    lines += [f"  - {x}" for x in findings]
    lines.append("Result: FINDINGS REPORTED" if findings else "Result: NO FINDINGS")
    return lines, bool(findings)


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: soc_sourcing.py CASE_FILE.json", file=sys.stderr)
        return 2
    try:
        case = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
        lines, findings = run(case)
    except (OSError, json.JSONDecodeError, KeyError, TypeError, AttributeError,
            CaseError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print("\n".join(lines))
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
