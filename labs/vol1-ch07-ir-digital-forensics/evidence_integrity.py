#!/usr/bin/env python3
"""Evidence integrity, chain-of-custody, and volatile-collection-order auditor.

Volume 1, Chapter 7 lab. Python 3 standard library only.

Checks performed against a JSON case file:
  1. SHA-256 re-verification of every evidence item (FIPS 180-4 digest,
     compared with the digest recorded at acquisition, per NIST SP 800-86).
  2. Chain-of-custody continuity: every transfer must start from the current
     holder and must not be timestamped earlier than the previous event.
  3. Volatile-data collection order against the NIST SP 800-86 Section 5.2.1
     recommended order, scored by counting pairwise inversions.

Exit code 0 means every check passed; exit code 1 means findings were reported.
"""

from __future__ import annotations

import hashlib
import json
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

# NIST SP 800-86, Section 5.2.1: recommended volatile collection order.
SP800_86_VOLATILE_ORDER: tuple[str, ...] = (
    "network_connections",
    "login_sessions",
    "contents_of_memory",
    "running_processes",
    "open_files",
    "network_configuration",
    "os_time",
)

CHUNK_SIZE = 65536


@dataclass(frozen=True)
class CustodyTransfer:
    at: datetime
    source: str
    destination: str
    action: str


@dataclass
class EvidenceItem:
    evidence_id: str
    path: str
    sha256: str
    acquired_by: str
    acquired_at: datetime
    custody: list[CustodyTransfer] = field(default_factory=list)


@dataclass(frozen=True)
class ItemResult:
    evidence_id: str
    path: str
    hash_status: str
    custody_status: str
    findings: tuple[str, ...]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(CHUNK_SIZE), b""):
            digest.update(chunk)
    return digest.hexdigest()


def parse_time(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        raise ValueError(f"timestamp without UTC offset: {value}")
    return parsed


def load_case(case_path: Path) -> tuple[str, list[EvidenceItem], list[tuple[str, datetime]]]:
    with case_path.open(encoding="utf-8") as handle:
        data = json.load(handle)
    items = [
        EvidenceItem(
            evidence_id=raw["evidence_id"],
            path=raw["path"],
            sha256=raw["sha256"].lower(),
            acquired_by=raw["acquired_by"],
            acquired_at=parse_time(raw["acquired_at"]),
            custody=[
                CustodyTransfer(
                    at=parse_time(step["at"]),
                    source=step["from"],
                    destination=step["to"],
                    action=step["action"],
                )
                for step in raw.get("custody", [])
            ],
        )
        for raw in data["items"]
    ]
    volatile = [
        (entry["artifact"], parse_time(entry["at"]))
        for entry in data.get("volatile_collection", [])
    ]
    return data["case_id"], items, volatile


def check_hash(item: EvidenceItem, base_dir: Path) -> tuple[str, list[str]]:
    target = base_dir / item.path
    if not target.is_file():
        return "MISSING", [f"file not found: {item.path}"]
    actual = sha256_file(target)
    if actual != item.sha256:
        return "MISMATCH", [
            f"recorded sha256 {item.sha256[:16]}... != computed {actual[:16]}..."
        ]
    return "VERIFIED", []


def check_custody(item: EvidenceItem) -> tuple[str, list[str]]:
    findings: list[str] = []
    holder = item.acquired_by
    last_time = item.acquired_at
    for index, step in enumerate(item.custody, start=1):
        if step.source != holder:
            findings.append(
                f"transfer {index}: from '{step.source}' but holder was '{holder}'"
            )
        if step.at < last_time:
            findings.append(f"transfer {index}: timestamp earlier than previous event")
        holder = step.destination
        last_time = step.at
    return ("BROKEN" if findings else "INTACT"), findings


def audit_item(item: EvidenceItem, base_dir: Path) -> ItemResult:
    hash_status, hash_findings = check_hash(item, base_dir)
    custody_status, custody_findings = check_custody(item)
    return ItemResult(
        evidence_id=item.evidence_id,
        path=item.path,
        hash_status=hash_status,
        custody_status=custody_status,
        findings=tuple(hash_findings + custody_findings),
    )


def volatile_order_inversions(
    volatile: list[tuple[str, datetime]],
) -> tuple[int, int, list[str]]:
    """Return (inversions, comparable_pairs, messages) for known artifacts."""
    rank = {name: position for position, name in enumerate(SP800_86_VOLATILE_ORDER)}
    known = sorted(
        ((at, name) for name, at in volatile if name in rank), key=lambda pair: pair[0]
    )
    names = [name for _, name in known]
    inversions = 0
    messages: list[str] = []
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            if rank[names[i]] > rank[names[j]]:
                inversions += 1
                messages.append(f"{names[j]} collected after {names[i]}")
    pairs = len(names) * (len(names) - 1) // 2
    return inversions, pairs, messages


def render_report(
    case_id: str,
    results: list[ItemResult],
    volatile: list[tuple[str, datetime]],
) -> tuple[str, bool]:
    lines = [f"Case {case_id} | Evidence items: {len(results)}", "-" * 70]
    has_findings = False
    for result in results:
        lines.append(
            f"{result.evidence_id}  {result.path:<28} "
            f"HASH={result.hash_status:<8} CUSTODY={result.custody_status}"
        )
        for finding in result.findings:
            lines.append(f"  - {finding}")
        if result.findings:
            has_findings = True
    lines.append("-" * 70)
    inversions, pairs, messages = volatile_order_inversions(volatile)
    compliance = 1.0 if pairs == 0 else 1 - inversions / pairs
    lines.append(
        f"Volatile order (NIST SP 800-86 5.2.1): {len(volatile)} artifacts, "
        f"{inversions} inversion(s) of {pairs} pairs"
    )
    lines.append(f"Order compliance score: {compliance:.3f}")
    for message in messages:
        lines.append(f"  - {message}")
    if inversions:
        has_findings = True
    lines.append(f"Result: {'FINDINGS REPORTED' if has_findings else 'ALL CHECKS PASSED'}")
    return "\n".join(lines), has_findings


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: evidence_integrity.py <case_file.json>", file=sys.stderr)
        return 2
    case_path = Path(argv[1])
    case_id, items, volatile = load_case(case_path)
    results = [audit_item(item, case_path.parent) for item in items]
    report, has_findings = render_report(case_id, results, volatile)
    print(report)
    return 1 if has_findings else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
