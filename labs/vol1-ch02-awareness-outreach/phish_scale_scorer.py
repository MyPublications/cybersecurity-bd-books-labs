#!/usr/bin/env python3
"""NIST TN 2276 Phish Scale Scorer for Awareness-Training Calibration.

Implements Tables 3-7 and Equation 1 of NIST Technical Note 2276
("NIST Phish Scale User Guide", Nov 2023) using only the Python standard library.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path

VALID_APPLICABILITY_SCORES = {0, 2, 4, 6, 8}

DIFFICULTY_MATRIX: dict[tuple[str, str], str] = {
    ("Few", "Strong"): "Very difficult",
    ("Few", "Medium"): "Very difficult",
    ("Few", "Weak"): "Moderately difficult",
    ("Some", "Strong"): "Very difficult",
    ("Some", "Medium"): "Moderately difficult",
    ("Some", "Weak"): "Moderately to Least difficult",
    ("Many", "Strong"): "Moderately difficult",
    ("Many", "Medium"): "Moderately difficult",
    ("Many", "Weak"): "Least difficult",
}


@dataclass(frozen=True)
class PhishScenario:
    name: str
    cues: int
    e1_workplace_process: int
    e2_workplace_relevance: int
    e3_external_events: int
    e4_consequences: int
    e5_prior_training: int


def categorize_cues(cue_count: int) -> str:
    """Map total cue count to NIST TN 2276 Table 3 cue category."""
    if cue_count < 1:
        raise ValueError("cue_count must be >= 1 per NIST TN 2276 Table 3")
    if cue_count <= 8:
        return "Few"
    if cue_count <= 14:
        return "Some"
    return "Many"


def score_premise_alignment(scenario: PhishScenario) -> tuple[int, str]:
    """Compute NIST TN 2276 Equation 1 rating and Table 6 category."""
    elements = [
        scenario.e1_workplace_process,
        scenario.e2_workplace_relevance,
        scenario.e3_external_events,
        scenario.e4_consequences,
        scenario.e5_prior_training,
    ]
    for val in elements:
        if val not in VALID_APPLICABILITY_SCORES:
            raise ValueError(
                f"Applicability score {val} invalid; must be one of {sorted(VALID_APPLICABILITY_SCORES)}"
            )

    rating = sum(elements[:4]) - elements[4]
    if rating <= 10:
        category = "Weak"
    elif rating <= 17:
        category = "Medium"
    else:
        category = "Strong"
    return rating, category


def evaluate_scenario(scenario: PhishScenario) -> dict[str, object]:
    """Return full NIST Phish Scale evaluation for a scenario."""
    cue_category = categorize_cues(scenario.cues)
    premise_rating, premise_category = score_premise_alignment(scenario)
    difficulty = DIFFICULTY_MATRIX[(cue_category, premise_category)]
    return {
        "name": scenario.name,
        "cues": scenario.cues,
        "cue_category": cue_category,
        "premise_rating": premise_rating,
        "premise_category": premise_category,
        "detection_difficulty": difficulty,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Score phishing-awareness templates using NIST TN 2276 (Phish Scale)."
    )
    parser.add_argument(
        "scenarios_file",
        type=Path,
        help="Path to JSON file containing a list of phishing-awareness scenarios.",
    )
    args = parser.parse_args(argv)

    raw_items = json.loads(args.scenarios_file.read_text(encoding="utf-8"))
    results = [evaluate_scenario(PhishScenario(**item)) for item in raw_items]

    header = (
        f"{'Scenario':<38} | {'Cues':>4} ({'Cat':<4}) | "
        f"{'Premise':>7} ({'Cat':<6}) | {'Detection Difficulty'}"
    )
    print(header)
    print("-" * len(header))
    for r in results:
        print(
            f"{str(r['name']):<38} | {r['cues']:>4} ({str(r['cue_category']):<4}) | "
            f"{r['premise_rating']:>7} ({str(r['premise_category']):<6}) | "
            f"{r['detection_difficulty']}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
