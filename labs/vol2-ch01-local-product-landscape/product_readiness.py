#!/usr/bin/env python3
"""Product readiness and total-cost-of-ownership (TCO) model.

Two analyses on one fictional case file:

1. Discounted TCO of three acquisition options (imported licence,
   self-hosted open source, local vendor subscription), the licence share
   of each option's TCO, and the staff-cost multiplier at which the
   open-source option costs as much as a reference option.
2. A vendor's evidence coverage of the 19 active NIST SP 800-218 (SSDF v1.1)
   practices, plus buyer-side contract checks drawn from the Bangladesh Bank
   Cybersecurity Framework.

Standard library only. All monetary inputs are illustrative cost units.
Exit codes: 0 = no gaps, 1 = gaps reported, 2 = invalid input.
"""
from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from pathlib import Path

# NIST SP 800-218 (SSDF v1.1), practice table. PW.3 is "Moved to" PW.4,
# so 19 practices are active.
SSDF_PRACTICES: dict[str, str] = {
    "PO.1": "Define Security Requirements for Software Development",
    "PO.2": "Implement Roles and Responsibilities",
    "PO.3": "Implement Supporting Toolchains",
    "PO.4": "Define and Use Criteria for Software Security Checks",
    "PO.5": "Implement and Maintain Secure Environments for Software Development",
    "PS.1": "Protect All Forms of Code from Unauthorized Access and Tampering",
    "PS.2": "Provide a Mechanism for Verifying Software Release Integrity",
    "PS.3": "Archive and Protect Each Software Release",
    "PW.1": "Design Software to Meet Security Requirements and Mitigate Security Risks",
    "PW.2": "Review the Software Design to Verify Compliance with Security "
    "Requirements and Risk Information",
    "PW.4": "Reuse Existing, Well-Secured Software When Feasible Instead of "
    "Duplicating Functionality",
    "PW.5": "Create Source Code by Adhering to Secure Coding Practices",
    "PW.6": "Configure the Compilation, Interpreter, and Build Processes to "
    "Improve Executable Security",
    "PW.7": "Review and/or Analyze Human-Readable Code to Identify "
    "Vulnerabilities and Verify Compliance with Security Requirements",
    "PW.8": "Test Executable Code to Identify Vulnerabilities and Verify "
    "Compliance with Security Requirements",
    "PW.9": "Configure Software to Have Secure Settings by Default",
    "RV.1": "Identify and Confirm Vulnerabilities on an Ongoing Basis",
    "RV.2": "Assess, Prioritize, and Remediate Vulnerabilities",
    "RV.3": "Analyze Vulnerabilities to Identify Their Root Causes",
}
GROUPS = ("PO", "PS", "PW", "RV")
STATUS_SCORE = {"none": 0.0, "partial": 0.5, "documented": 1.0}
COST_LINES = ("licence", "hosting", "training", "upgrade")

# Buyer-side clauses from the Bangladesh Bank Cybersecurity Framework v1.0.
BUYER_CLAUSES: dict[str, str] = {
    "3.1.6.3": "supplier can be assessed through audits, test results or "
    "other evaluations",
    "3.1.6.4": "response and recovery planning and testing with the supplier",
    "4.1.4.9": "support agreement with a confidentiality agreement",
    "4.1.4.12": "dated vendor security patches so critical patches can be "
    "installed within one month of release",
}


class CaseError(ValueError):
    """Raised when the case file is invalid."""


@dataclass(frozen=True)
class Option:
    option_id: str
    name: str
    one_time: float
    annual: dict[str, float]
    staff_fte: float


def discount_factors(years: int, rate: float) -> list[float]:
    """Factors for payments at the start of years 0..years-1."""
    if years < 1:
        raise CaseError("years must be >= 1")
    if not 0.0 <= rate < 1.0:
        raise CaseError("discount_rate must be in [0, 1)")
    return [1.0 / (1.0 + rate) ** t for t in range(years)]


def parse_option(raw: dict) -> Option:
    try:
        annual = {line: float(raw["annual"][line]) for line in COST_LINES}
        option = Option(
            option_id=str(raw["id"]),
            name=str(raw["name"]),
            one_time=float(raw["one_time"]),
            annual=annual,
            staff_fte=float(raw["staff_fte"]),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise CaseError(f"bad option {raw.get('id', '?')}: {exc}") from exc
    if option.one_time < 0 or option.staff_fte < 0 or min(annual.values()) < 0:
        raise CaseError(f"option {option.option_id}: negative cost")
    return option


def tco(option: Option, cost_per_fte: float, factors: list[float]) -> dict:
    """Discounted TCO split into licence, staff and other costs."""
    pv = sum(factors)
    licence = option.annual["licence"] * pv
    staff = option.staff_fte * cost_per_fte * pv
    other = option.one_time + sum(
        option.annual[line] * pv for line in COST_LINES if line != "licence"
    )
    return {"licence": licence, "staff": staff, "other": other,
            "total": licence + staff + other}


def break_even_multiplier(target_total: float, candidate: dict) -> float | None:
    """Staff-cost multiplier m at which candidate total equals target_total.

    candidate_total(m) = licence + other + m * staff.
    Returns None when the candidate has no staff cost.
    """
    if candidate["staff"] == 0:
        return None
    return (target_total - candidate["licence"] - candidate["other"]) / candidate[
        "staff"
    ]


def ssdf_coverage(evidence: dict[str, str]) -> tuple[dict[str, float], float, list[str]]:
    """Return per-group coverage, overall coverage and practices with no evidence."""
    missing = sorted(set(SSDF_PRACTICES) - set(evidence))
    if missing:
        raise CaseError(f"SSDF evidence missing for: {', '.join(missing)}")
    unknown = sorted(set(evidence) - set(SSDF_PRACTICES))
    if unknown:
        raise CaseError(f"unknown SSDF practice id(s): {', '.join(unknown)}")
    scores: dict[str, float] = {}
    for pid, status in evidence.items():
        if status not in STATUS_SCORE:
            raise CaseError(f"{pid}: status must be one of {sorted(STATUS_SCORE)}")
        scores[pid] = STATUS_SCORE[status]
    groups = {
        g: sum(v for k, v in scores.items() if k.startswith(g))
        / sum(1 for k in scores if k.startswith(g))
        for g in GROUPS
    }
    overall = sum(scores.values()) / len(scores)
    gaps = sorted(pid for pid, status in evidence.items() if status == "none")
    return groups, overall, gaps


def buyer_gaps(checks: dict[str, bool]) -> list[str]:
    missing = sorted(set(BUYER_CLAUSES) - set(checks))
    if missing:
        raise CaseError(f"buyer check missing for clause(s): {', '.join(missing)}")
    return sorted(clause for clause, ok in checks.items()
                  if clause in BUYER_CLAUSES and ok is not True)


def run(case: dict) -> tuple[list[str], bool]:
    """Build the report lines; return (lines, has_gaps)."""
    try:
        years = int(case["years"])
        rate = float(case["discount_rate"])
        cost_per_fte = float(case["cost_per_fte"])
        reference = str(case["break_even_reference"])
        candidate = str(case["break_even_candidate"])
        options = [parse_option(o) for o in case["options"]]
        product = case["product"]
        evidence = product["ssdf"]
        checks = product["buyer_checks"]
    except (KeyError, TypeError, ValueError) as exc:
        raise CaseError(f"missing or invalid field: {exc}") from exc
    factors = discount_factors(years, rate)
    results = {o.option_id: tco(o, cost_per_fte, factors) for o in options}
    if reference not in results or candidate not in results:
        raise CaseError("break-even option ids not found in options")

    rule = "-" * 70
    lines = [
        f"Case {case.get('case_id', '?')} | {years} years | discount rate "
        f"{rate:.0%} | cost units: {case.get('currency_label', 'CU')}",
        rule,
        "Option  Licence   Staff     Other     TCO       Licence share",
    ]
    for o in options:
        r = results[o.option_id]
        lines.append(
            f"{o.option_id:<7} {r['licence']:>8.0f}  {r['staff']:>8.0f}  "
            f"{r['other']:>8.0f}  {r['total']:>8.0f}  {r['licence'] / r['total']:>6.1%}"
            f"   {o.name}"
        )
    cheapest = min(results, key=lambda k: results[k]["total"])
    m = break_even_multiplier(results[reference]["total"], results[candidate])
    lines.append(f"Lowest TCO: option {cheapest}")
    if m is None:
        lines.append(f"Break-even: option {candidate} has no staff cost")
    else:
        lines.append(
            f"Break-even: option {candidate} matches option {reference} when staff "
            f"cost is x{m:.2f} the assumed {cost_per_fte:.0f} per FTE-year"
        )
    lines.append(rule)

    groups, overall, gaps = ssdf_coverage(evidence)
    lines.append(f"Product: {product.get('name', '?')}")
    lines.append(
        "SSDF v1.1 coverage: "
        + "  ".join(f"{g} {groups[g]:.2f}" for g in GROUPS)
        + f"  | overall {overall:.2f} ({len(SSDF_PRACTICES)} practices)"
    )
    for pid in gaps:
        lines.append(f"  - no evidence: {pid} {SSDF_PRACTICES[pid]}")
    clause_gaps = buyer_gaps(checks)
    lines.append(
        f"BB CSF buyer checks: {len(BUYER_CLAUSES) - len(clause_gaps)} of "
        f"{len(BUYER_CLAUSES)} met"
    )
    for clause in clause_gaps:
        lines.append(f"  - clause {clause} not met: {BUYER_CLAUSES[clause]}")
    has_gaps = bool(gaps or clause_gaps)
    lines.append(rule)
    lines.append("Result: GAPS REPORTED" if has_gaps else "Result: NO GAPS")
    return lines, has_gaps


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: product_readiness.py CASE_FILE.json", file=sys.stderr)
        return 2
    try:
        case = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
        lines, has_gaps = run(case)
    except (OSError, json.JSONDecodeError, CaseError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print("\n".join(lines))
    return 1 if has_gaps else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
