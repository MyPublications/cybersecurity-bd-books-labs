#!/usr/bin/env python3
"""Sanity checks for published detection results (teaching model).

Reads a JSON file of detection studies (for example, classifiers for Bangla
smishing or fake news). Each study gives its test-set confusion matrix, the
accuracy, precision and recall it reports, and how its data were split. For
each study the script:

1. recomputes accuracy, precision, recall and false-positive rate from the
   confusion matrix and flags reported figures that do not match;
2. flags a test set smaller than the policy minimum;
3. flags test items that also appear in the training data;
4. flags a random split of time-ordered data (no evidence of performance on
   future messages);
5. gives a Wilson score interval for recall and flags one that is too wide;
6. estimates the share of alerts that would be true (positive predictive
   value) at each assumed deployment prevalence, and flags any below the
   policy minimum; with no false positives in the test set it cannot, and
   reports the upper bound of the false-positive rate instead.

Standard library only. Exit codes: 0 = no findings, 1 = findings,
2 = invalid input.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

SPLITS = {"random", "temporal", "by_source"}


class StudyError(ValueError):
    """Raised when the input cannot be evaluated."""


def need(obj: dict, key: str, kind: type | tuple[type, ...]):
    if not isinstance(obj, dict):
        raise StudyError(f"expected an object holding {key!r}")
    value = obj.get(key)
    if isinstance(value, bool) and kind is not bool:
        raise StudyError(f"{key!r} has the wrong type")
    if not isinstance(value, kind):
        raise StudyError(f"{key!r} is missing or has the wrong type")
    return value


def share(obj: dict, key: str) -> float:
    value = need(obj, key, (int, float))
    if not 0 < value < 1:
        raise StudyError(f"{key!r} must be strictly between 0 and 1")
    return value


def rate(obj: dict, key: str) -> float:
    value = need(obj, key, (int, float))
    if not 0 <= value <= 1:
        raise StudyError(f"{key!r} must be between 0 and 1")
    return value


def wilson(hits: int, n: int, z: float) -> tuple[float, float]:
    p = hits / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return max(0.0, centre - half), min(1.0, centre + half)


def pct(share_value: float) -> str:
    """Format a share as a percentage without rounding 0.001 down to 0%."""
    return f"{share_value * 100:g}%"


def ppv(recall: float, fpr: float, prevalence: float) -> float:
    true_alerts = recall * prevalence
    return true_alerts / (true_alerts + fpr * (1 - prevalence))


def check(study: dict, policy: dict, prevalences: list[float]) -> tuple[list, list]:
    m = need(study, "matrix", dict)
    tp, fp, fn, tn = (need(m, k, int) for k in ("tp", "fp", "fn", "tn"))
    if min(tp, fp, fn, tn) < 0 or tp + fn == 0 or fp + tn == 0:
        raise StudyError(f"{study.get('id')}: counts must be >= 0 with both classes")
    n = tp + fp + fn + tn
    got = {"accuracy": (tp + tn) / n,
           "precision": tp / (tp + fp) if tp + fp else 0.0,
           "recall": tp / (tp + fn)}
    fpr = fp / (fp + tn)
    z = policy["z"]
    lines = [f"test items {n}, positives {tp + fn} "
             f"(test prevalence {(tp + fn) / n:.1%})",
             "recomputed: " + ", ".join(f"{k} {v:.3f}" for k, v in got.items())
             + f", FPR {fpr:.4f}"]
    findings = []
    reported = need(study, "reported", dict)
    for key, value in got.items():
        claim = rate(reported, key)
        if abs(claim - value) > policy["tolerance"]:
            findings.append(f"reported {key} {claim:.3f} but the matrix "
                            f"gives {value:.3f}")
    if n < policy["min_test_size"]:
        findings.append(f"test set of {n} is below the minimum of "
                        f"{policy['min_test_size']}")
    dupes = need(study, "test_duplicates", int)
    if dupes < 0:
        raise StudyError(f"{study.get('id')}: test_duplicates must be >= 0")
    if dupes:
        findings.append(f"{dupes} test items also appear in the training data")
    split = need(study, "split", str)
    if split not in SPLITS:
        raise StudyError(f"{study.get('id')}: split must be one of {sorted(SPLITS)}")
    if need(study, "time_ordered", bool) and split == "random":
        findings.append("random split of time-ordered data: untested on "
                        "future messages")
    low, high = wilson(tp, tp + fn, z)
    lines.append(f"recall 95% interval {low:.3f}-{high:.3f} (width {high - low:.3f})")
    if high - low > policy["max_ci_width"]:
        findings.append(f"recall interval width {high - low:.3f} exceeds "
                        f"{policy['max_ci_width']}")
    if fp == 0:
        upper = wilson(0, fp + tn, z)[1]
        lines.append(f"no false positives in {fp + tn} negatives; "
                     f"false-positive rate could be up to {upper:.3f}")
        findings.append("no false positives observed: deployment precision "
                        "cannot be estimated")
        return lines, findings
    for prev in prevalences:
        value = ppv(got["recall"], fpr, prev)
        lines.append(f"at prevalence {pct(prev)}: {value:.1%} of alerts true, "
                     f"{round(100 * (1 - value))} in 100 false")
        if value < policy["min_ppv"]:
            findings.append(f"at prevalence {pct(prev)} only {value:.1%} of alerts "
                            f"would be true (minimum {pct(policy['min_ppv'])})")
    return lines, findings


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: detector_claims.py STUDIES.json", file=sys.stderr)
        return 2
    try:
        data = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise StudyError("top level must be a JSON object")
        raw = need(data, "policy", dict)
        policy = {"tolerance": share(raw, "tolerance"),
                  "min_ppv": share(raw, "min_ppv"),
                  "max_ci_width": share(raw, "max_ci_width"),
                  "min_test_size": need(raw, "min_test_size", int),
                  "z": need(raw, "z", (int, float))}
        if policy["min_test_size"] < 1 or policy["z"] <= 0:
            raise StudyError("min_test_size and z must be positive")
        prevalences = need(data, "deployment_prevalence", list)
        if not prevalences:
            raise StudyError("deployment_prevalence must not be empty")
        prevalences = [share({"p": p}, "p") for p in prevalences]
        studies = need(data, "studies", list)
        if not studies:
            raise StudyError("studies must not be empty")
        results = [(s, *check(s, policy, prevalences)) for s in studies]
    except (OSError, json.JSONDecodeError, StudyError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print("Detection-claim check (prevalence assumptions: "
          + ", ".join(pct(p) for p in prevalences) + ")")
    total = 0
    for study, lines, findings in results:
        total += len(findings)
        print(f"\n{study.get('id', '?')}  {study.get('title', '')}")
        for line in lines:
            print(f"  {line}")
        print(f"  findings: {len(findings)}")
        for f in findings:
            print(f"    - {f}")
    print(f"\nSummary: {len(results)} studies, {total} findings")
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
