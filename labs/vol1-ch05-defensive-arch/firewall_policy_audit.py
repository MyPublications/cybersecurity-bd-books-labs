#!/usr/bin/env python3
"""Firewall Policy, Network Segmentation, and TLS Compliance Auditor (Vol. 1, Ch. 5).

Audits a declarative JSON zone-based firewall policy against:
  - Explicit final default-deny rule (NIST SP 800-41 Rev. 1, s.4.1.4)
  - No direct INTERNET -> APP/DATA/MGMT bypass of DMZ (BB CSF v1.0, Clause 6.1.3.13(d))
  - No remote administrative or database ports exposed from INTERNET or DMZ
    (BGD e-GOV CIRT Dec 2026 advisory; BB CSF v1.0, Clause 4.1.2.12)
  - No cleartext legacy protocols (Telnet/FTP) and minimum TLS >= 1.2 where TLS applies
    (BB CSF v1.0, Clauses 4.1.3.13 & 4.1.5.19; NIST SP 800-52 Rev. 2, s.3.1)
  - Documented business justification and quarterly (<= 90-day) rule review
    (BB CSF v1.0, Clause 6.1.3.13(f)-(g))

Also computes the directed Zone Exposure Ratio R_seg = |allowed zone pairs| / (Z * (Z - 1)).
Uses Python 3 standard library only.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path

ADMIN_AND_DB_PORTS = frozenset({22, 3389, 5432, 3306, 1433, 27017, 6379})
CLEARTEXT_PORTS = frozenset({21, 23})
ALLOWED_TLS_VERSIONS = frozenset({"1.2", "1.3"})
INTERNAL_ZONES = frozenset({"APP", "DATA", "MGMT"})
QUARTERLY_MAX_DAYS = 90


@dataclass(frozen=True)
class FirewallRule:
    rule_id: str
    src_zone: str
    dst_zone: str
    protocol: str
    port: int
    action: str
    tls_min_version: str | None
    justification: str
    last_reviewed_days: int


@dataclass(frozen=True)
class Finding:
    rule_id: str
    check_id: str
    severity: str
    message: str


def audit_policy(
    zones: list[str],
    rules: list[FirewallRule],
    max_review_days: int = QUARTERLY_MAX_DAYS,
) -> tuple[list[Finding], float, set[tuple[str, str]]]:
    """Audit firewall rules and compute the directed Zone Exposure Ratio."""
    if len(zones) < 2:
        raise ValueError("Policy must define at least 2 zones.")
    if not rules:
        raise ValueError("Policy must contain at least one rule.")

    findings: list[Finding] = []
    allowed_pairs: set[tuple[str, str]] = set()
    zone_set = set(zones)

    last = rules[-1]
    if not (
        last.action.upper() == "DENY"
        and last.src_zone.upper() == "ANY"
        and last.dst_zone.upper() == "ANY"
    ):
        findings.append(
            Finding(
                rule_id=last.rule_id,
                check_id="ARCH-01",
                severity="CRITICAL",
                message="Final rule is not an explicit DENY ANY -> ANY default-deny catch-all.",
            )
        )

    for r in rules:
        action = r.action.upper()
        src = r.src_zone.upper()
        dst = r.dst_zone.upper()

        if action != "ALLOW":
            continue

        if src in zone_set and dst in zone_set and src != dst:
            allowed_pairs.add((src, dst))

        if src == "INTERNET" and dst in INTERNAL_ZONES:
            findings.append(
                Finding(
                    rule_id=r.rule_id,
                    check_id="ARCH-02",
                    severity="CRITICAL",
                    message=f"Direct INTERNET -> {dst} path bypasses DMZ.",
                )
            )

        if r.port in ADMIN_AND_DB_PORTS and src in {"INTERNET", "DMZ"}:
            findings.append(
                Finding(
                    rule_id=r.rule_id,
                    check_id="ARCH-03",
                    severity="HIGH",
                    message=f"Admin/DB port {r.port} exposed from untrusted zone {src}.",
                )
            )

        if r.port in CLEARTEXT_PORTS:
            findings.append(
                Finding(
                    rule_id=r.rule_id,
                    check_id="ARCH-04",
                    severity="HIGH",
                    message=f"Cleartext legacy port {r.port} permitted ({src} -> {dst}).",
                )
            )

        if r.tls_min_version is not None and r.tls_min_version not in ALLOWED_TLS_VERSIONS:
            findings.append(
                Finding(
                    rule_id=r.rule_id,
                    check_id="ARCH-05",
                    severity="HIGH",
                    message=f"TLS version '{r.tls_min_version}' is below NIST SP 800-52r2 minimum (1.2).",
                )
            )

        if not r.justification.strip():
            findings.append(
                Finding(
                    rule_id=r.rule_id,
                    check_id="ARCH-06",
                    severity="MEDIUM",
                    message="ALLOW rule lacks documented business justification.",
                )
            )

        if r.last_reviewed_days > max_review_days:
            findings.append(
                Finding(
                    rule_id=r.rule_id,
                    check_id="ARCH-07",
                    severity="MEDIUM",
                    message=(
                        f"Rule last reviewed {r.last_reviewed_days} days ago "
                        f"(exceeds {max_review_days}-day quarterly limit)."
                    ),
                )
            )

    total_directed_pairs = len(zones) * (len(zones) - 1)
    exposure_ratio = len(allowed_pairs) / total_directed_pairs
    return findings, exposure_ratio, allowed_pairs


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Audit a JSON zone-based firewall policy for segmentation and TLS compliance."
    )
    parser.add_argument(
        "policy_file",
        type=Path,
        help="Path to JSON firewall policy file.",
    )
    parser.add_argument(
        "--max-review-days",
        type=int,
        default=QUARTERLY_MAX_DAYS,
        help=f"Maximum days between firewall rule reviews (default: {QUARTERLY_MAX_DAYS}).",
    )
    args = parser.parse_args(argv)

    data = json.loads(args.policy_file.read_text(encoding="utf-8"))
    zones = data["zones"]
    rules = [FirewallRule(**item) for item in data["rules"]]
    findings, ratio, pairs = audit_policy(zones, rules, max_review_days=args.max_review_days)

    print(f"Policy: {data.get('policy_name', args.policy_file.name)}")
    print(f"Zones ({len(zones)}): {', '.join(zones)} | Rules evaluated: {len(rules)}")
    print("-" * 86)
    if not findings:
        print("No policy violations detected.")
    else:
        print(f"{'Rule':<8} | {'Check':<8} | {'Severity':<8} | {'Finding'}")
        print("-" * 86)
        for f in findings:
            print(f"{f.rule_id:<8} | {f.check_id:<8} | {f.severity:<8} | {f.message}")
    print("-" * 86)
    total_pairs = len(zones) * (len(zones) - 1)
    print(f"Total findings            : {len(findings)}")
    print(
        f"Zone Exposure Ratio R_seg : {len(pairs)}/{total_pairs} = {ratio:.3f} "
        f"({ratio * 100:.1f}%)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
