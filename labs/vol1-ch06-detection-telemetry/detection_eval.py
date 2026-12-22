#!/usr/bin/env python3
"""Detection Rule Quality & Telemetry Schema Auditor (Vol. 1, Ch. 6).

Evaluates declarative Sigma-inspired rules against a labelled JSONL telemetry
stream to compute TP, FP, FN, TN, Precision, Recall, F1-score, and FPR, and
audits event schema completeness against Bangladesh Bank CSF v1.0 Clause 5.1.2.4
(event_source, timestamp, username, src_ip, dst_ip). Uses Python stdlib only.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path

REQUIRED_BB_FIELDS = ("event_source", "timestamp", "username", "src_ip", "dst_ip")


@dataclass(frozen=True)
class DetectionRule:
    rule_id: str
    title: str
    attack_technique: str
    logsource_service: str
    match_parent: tuple[str, ...]
    match_command_contains: tuple[str, ...]


@dataclass(frozen=True)
class EvalSummary:
    total_events: int
    tp: int
    fp: int
    fn: int
    tn: int
    precision: float
    recall: float
    f1: float
    fpr: float
    incomplete_events: tuple[tuple[str, tuple[str, ...]], ...]


def match_rule(rule: DetectionRule, event: dict[str, str]) -> bool:
    """Return True if an event matches a declarative detection rule."""
    if event.get("service", "") != rule.logsource_service:
        return False
    parent = event.get("parent", "").lower()
    if rule.match_parent and parent not in {p.lower() for p in rule.match_parent}:
        return False
    cmd = event.get("command", "").lower()
    return any(tok.lower() in cmd for tok in rule.match_command_contains)


def evaluate_stream(
    rules: list[DetectionRule],
    events: list[dict[str, str]],
) -> EvalSummary:
    """Evaluate rules across labelled events and check BB CSF 5.1.2.4 field completeness."""
    if not events:
        raise ValueError("Telemetry stream contains no events.")

    tp = fp = fn = tn = 0
    incomplete: list[tuple[str, tuple[str, ...]]] = []

    for ev in events:
        ev_id = str(ev.get("event_id", "<unknown>"))
        missing = tuple(f for f in REQUIRED_BB_FIELDS if not str(ev.get(f, "")).strip())
        if missing:
            incomplete.append((ev_id, missing))

        label = ev.get("label", "").lower()
        if label not in {"malicious", "benign"}:
            raise ValueError(f"{ev_id}: label must be 'malicious' or 'benign', got '{label}'")

        alerted = any(match_rule(r, ev) for r in rules)
        is_mal = label == "malicious"
        if alerted and is_mal:
            tp += 1
        elif alerted and not is_mal:
            fp += 1
        elif not alerted and is_mal:
            fn += 1
        else:
            tn += 1

    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
    fpr = fp / (fp + tn) if (fp + tn) > 0 else 0.0

    return EvalSummary(
        total_events=len(events),
        tp=tp,
        fp=fp,
        fn=fn,
        tn=tn,
        precision=precision,
        recall=recall,
        f1=f1,
        fpr=fpr,
        incomplete_events=tuple(incomplete),
    )


def load_rules(path: Path) -> list[DetectionRule]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    return [
        DetectionRule(
            rule_id=item["rule_id"],
            title=item["title"],
            attack_technique=item["attack_technique"],
            logsource_service=item["logsource_service"],
            match_parent=tuple(item.get("match_parent", [])),
            match_command_contains=tuple(item.get("match_command_contains", [])),
        )
        for item in raw
    ]


def load_jsonl(path: Path) -> list[dict[str, str]]:
    lines = [ln.strip() for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    return [json.loads(ln) for ln in lines]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Evaluate Sigma-inspired detection rules and BB CSF 5.1.2.4 telemetry completeness."
    )
    parser.add_argument("rules_file", type=Path, help="Path to JSON file containing detection rules.")
    parser.add_argument("telemetry_file", type=Path, help="Path to labelled JSONL telemetry file.")
    args = parser.parse_args(argv)

    rules = load_rules(args.rules_file)
    events = load_jsonl(args.telemetry_file)
    summary = evaluate_stream(rules, events)

    print(f"Rules loaded : {len(rules)} | Events evaluated: {summary.total_events}")
    print("-" * 70)
    print(
        f"Confusion Matrix : TP={summary.tp}, FP={summary.fp}, "
        f"FN={summary.fn}, TN={summary.tn}"
    )
    print(f"Precision        : {summary.precision:.3f} ({summary.precision * 100:.1f}%)")
    print(f"Recall (TPR)     : {summary.recall:.3f} ({summary.recall * 100:.1f}%)")
    print(f"F1-Score         : {summary.f1:.3f}")
    print(f"False Positive R.: {summary.fpr:.3f} ({summary.fpr * 100:.1f}%)")
    print("-" * 70)
    complete = summary.total_events - len(summary.incomplete_events)
    print(
        f"BB CSF 5.1.2.4 Schema Completeness: {complete}/{summary.total_events} "
        f"({complete / summary.total_events * 100:.1f}%)"
    )
    for ev_id, missing in summary.incomplete_events:
        print(f"  - {ev_id}: missing {', '.join(missing)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
