#!/usr/bin/env python3
"""Incident response playbook linter and notification-deadline calculator.

Volume 1, Appendix B lab. Python 3 standard library only.

lint     Checks each playbook covers every required phase in order, that every
         step names an owner and cites a key present in references.bib, and
         that evidence preservation happens before eradication.
deadlines
         For each sample incident, lists every notification regime that
         applies (by sector and personal-data involvement) and its deadline.

Exit code 0: no findings. Exit code 1: lint findings or input errors.
"""

from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

BIB_KEY_PATTERN = re.compile(r"^@\w+\{([^,\s]+),", re.MULTILINE)
PERSONAL_DATA_SCOPE = "ANY_PERSONAL_DATA"


def load_bib_keys(bib_path: Path) -> set[str]:
    return set(BIB_KEY_PATTERN.findall(bib_path.read_text(encoding="utf-8")))


def lint_playbook(playbook: dict, required: list[str], bib_keys: set[str]) -> list[str]:
    findings: list[str] = []
    pid = playbook.get("id", "?")
    phases = [step.get("phase") for step in playbook.get("steps", [])]
    for phase in required:
        if phase not in phases:
            findings.append(f"{pid}: missing phase '{phase}'")
    order = [required.index(p) for p in phases if p in required]
    if order != sorted(order):
        findings.append(f"{pid}: phases out of order")
    if (
        "evidence_preservation" in phases
        and "eradication" in phases
        and phases.index("eradication") < phases.index("evidence_preservation")
    ):
        findings.append(f"{pid}: eradication precedes evidence preservation")
    for number, step in enumerate(playbook.get("steps", []), start=1):
        if not str(step.get("owner", "")).strip():
            findings.append(f"{pid} step {number}: no owner")
        if step.get("source_key") not in bib_keys:
            findings.append(f"{pid} step {number}: unknown source key '{step.get('source_key')}'")
    return findings


def parse_time(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        raise ValueError(f"timestamp without UTC offset: {value}")
    return parsed


def applicable_regimes(incident: dict, regimes: list[dict]) -> list[dict]:
    selected = []
    for regime in regimes:
        scope = regime["applies_to"]
        if incident["sector"] in scope or (
            PERSONAL_DATA_SCOPE in scope and incident.get("personal_data_breach")
        ):
            selected.append(regime)
    return selected


def deadline_for(incident: dict, regime: dict) -> str:
    if regime["hours"] is None:
        return "time set by regulations (none located)"
    start = parse_time(incident[regime["anchor"]])
    due = start + timedelta(hours=regime["hours"])
    return f"{due.isoformat(timespec='minutes')} ({regime['hours']} h from {regime['anchor']})"


def render(
    playbooks: list[dict], findings: list[str], incidents: list[dict], regimes: list[dict]
) -> str:
    lines = [f"Playbooks linted: {len(playbooks)} | Findings: {len(findings)}"]
    lines.extend(f"  - {finding}" for finding in findings)
    lines.append("-" * 72)
    for incident in incidents:
        lines.append(
            f"{incident['id']} sector={incident['sector']} playbook={incident['playbook']} "
            f"personal_data={'yes' if incident.get('personal_data_breach') else 'no'}"
        )
        for regime in applicable_regimes(incident, regimes):
            lines.append(
                f"  {regime['id']:<9} -> {regime['recipient']}: {deadline_for(incident, regime)}"
                f" [{regime['source_key']} {regime['clause']}]"
            )
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    if len(argv) != 4:
        print(
            "usage: playbook_lint.py <playbooks.json> <incidents.json> <references.bib>",
            file=sys.stderr,
        )
        return 2
    data = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
    incidents = json.loads(Path(argv[2]).read_text(encoding="utf-8"))["incidents"]
    bib_keys = load_bib_keys(Path(argv[3]))
    findings: list[str] = []
    for playbook in data["playbooks"]:
        findings.extend(lint_playbook(playbook, data["required_phases"], bib_keys))
    for regime in data["notification_regimes"]:
        if regime["source_key"] not in bib_keys:
            findings.append(f"regime {regime['id']}: unknown source key '{regime['source_key']}'")
    print(render(data["playbooks"], findings, incidents, data["notification_regimes"]))
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
