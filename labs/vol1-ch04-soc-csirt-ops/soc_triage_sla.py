#!/usr/bin/env python3
"""SOC Incident Triage KPI, 72-Hour SLA, and 24/7 Staffing Calculator (Vol. 1, Ch. 4).

Computes Mean Time to Detect (MTTD), Mean Time to Respond/Contain (MTTR),
and Bangladesh Bank CSF v1.0 Clause 8.1.2.1 72-hour critical-incident reporting
compliance (measured from time of occurrence) from a JSON incident log, plus
the minimum FTE floor for 24/7 shift coverage. Uses Python stdlib only.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

SLA_HOURS = 72.0


@dataclass(frozen=True)
class IncidentRecord:
    incident_id: str
    title: str
    severity: str
    occurred_at: str
    detected_at: str
    contained_at: str
    reported_at: str


@dataclass(frozen=True)
class IncidentMetrics:
    incident_id: str
    title: str
    severity: str
    detect_hours: float
    contain_hours: float
    report_from_occur_hours: float
    sla_delta_hours: float
    sla_status: str


def parse_iso(ts: str) -> datetime:
    """Parse an ISO-8601 timestamp with timezone offset."""
    dt = datetime.fromisoformat(ts)
    if dt.tzinfo is None:
        raise ValueError(f"Timestamp '{ts}' must include a timezone offset (e.g., +06:00)")
    return dt


def evaluate_incident(rec: IncidentRecord, sla_hours: float = SLA_HOURS) -> IncidentMetrics:
    """Compute detection lag, containment lag, and 72-hour SLA compliance."""
    t_occur = parse_iso(rec.occurred_at)
    t_detect = parse_iso(rec.detected_at)
    t_contain = parse_iso(rec.contained_at)
    t_report = parse_iso(rec.reported_at)

    if t_detect < t_occur:
        raise ValueError(f"{rec.incident_id}: detected_at precedes occurred_at")
    if t_contain < t_detect:
        raise ValueError(f"{rec.incident_id}: contained_at precedes detected_at")
    if t_report < t_detect:
        raise ValueError(f"{rec.incident_id}: reported_at precedes detected_at")

    detect_h = (t_detect - t_occur).total_seconds() / 3600.0
    contain_h = (t_contain - t_detect).total_seconds() / 3600.0
    report_h = (t_report - t_occur).total_seconds() / 3600.0
    delta_h = sla_hours - report_h

    if detect_h > sla_hours:
        status = "BREACHED BEFORE DETECTION"
    elif report_h > sla_hours:
        status = "BREACHED"
    else:
        status = "ON-TIME"

    return IncidentMetrics(
        incident_id=rec.incident_id,
        title=rec.title,
        severity=rec.severity,
        detect_hours=detect_h,
        contain_hours=contain_h,
        report_from_occur_hours=report_h,
        sla_delta_hours=delta_h,
        sla_status=status,
    )


def compute_fte_floor(
    seats: int = 1,
    hours_per_week: float = 40.0,
    leave_fraction: float = 0.15,
) -> int:
    """Compute minimum FTEs for continuous 24/7 (168 h/week) shift coverage."""
    if seats < 1:
        raise ValueError("seats must be >= 1")
    if hours_per_week <= 0:
        raise ValueError("hours_per_week must be > 0")
    if not (0.0 <= leave_fraction < 1.0):
        raise ValueError("leave_fraction must satisfy 0.0 <= leave_fraction < 1.0")
    effective_hours = hours_per_week * (1.0 - leave_fraction)
    return math.ceil((168.0 * seats) / effective_hours)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Compute SOC MTTD/MTTR KPIs, 72-hour SLA compliance, and 24/7 FTE floor."
    )
    parser.add_argument(
        "incidents_file",
        type=Path,
        help="Path to JSON file containing a list of incident records.",
    )
    parser.add_argument(
        "--seats",
        type=int,
        default=1,
        help="Minimum analysts on shift simultaneously for 24/7 FTE calculation (default: 1).",
    )
    parser.add_argument(
        "--hours-per-week",
        type=float,
        default=40.0,
        help="Standard working hours per analyst per week (default: 40.0).",
    )
    parser.add_argument(
        "--leave-fraction",
        type=float,
        default=0.15,
        help="Allowance fraction for leave, holidays, sickness, and training (default: 0.15).",
    )
    args = parser.parse_args(argv)

    raw_items = json.loads(args.incidents_file.read_text(encoding="utf-8"))
    if not raw_items:
        print("ERROR: incidents file contains no records.", file=sys.stderr)
        return 1

    metrics = [evaluate_incident(IncidentRecord(**item)) for item in raw_items]
    mttd = sum(m.detect_hours for m in metrics) / len(metrics)
    mttr = sum(m.contain_hours for m in metrics) / len(metrics)
    on_time = sum(1 for m in metrics if m.sla_status == "ON-TIME")
    fte_min = compute_fte_floor(args.seats, args.hours_per_week, args.leave_fraction)

    header = (
        f"{'ID':<8} | {'Severity':<8} | {'Detect(h)':>9} | {'Contain(h)':>10} | "
        f"{'Report(h)':>9} | {'SLA Status'}"
    )
    print(header)
    print("-" * 82)
    for m in metrics:
        print(
            f"{m.incident_id:<8} | {m.severity:<8} | {m.detect_hours:>9.1f} | "
            f"{m.contain_hours:>10.1f} | {m.report_from_occur_hours:>9.1f} | {m.sla_status}"
        )
    print("-" * 82)
    print(f"Incidents evaluated       : {len(metrics)} ({on_time}/{len(metrics)} within 72h SLA)")
    print(f"Mean Time to Detect (MTTD): {mttd:.1f} hours")
    print(f"Mean Time to Contain(MTTR): {mttr:.1f} hours")
    print(
        f"24/7 FTE Floor ({args.seats} seat(s), {args.hours_per_week:.0f}h/wk, "
        f"{args.leave_fraction:.0%} leave): {fte_min} FTEs"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
