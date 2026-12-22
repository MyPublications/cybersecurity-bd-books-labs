#!/usr/bin/env python3
"""Sector checklist verifier and self-assessment scorer.

Volume 1, Appendix A lab. Python 3 standard library only.

1. Validates every checklist item (required fields, NIST CSF 2.0 function,
   unique identifier, known sector).
2. Confirms that every cited source key exists in references.bib.
3. Reports per-sector coverage of the six CSF 2.0 functions and lists gaps.
4. Optionally scores a self-assessment (yes = 1, partial = 0.5, no = 0).

Exit code 0: dataset valid. Exit code 1: schema or citation errors found.
"""

from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

CSF_FUNCTIONS: tuple[str, ...] = ("GV", "ID", "PR", "DE", "RS", "RC")
REQUIRED_FIELDS: tuple[str, ...] = (
    "id",
    "sector",
    "csf_function",
    "control",
    "source_key",
    "clause",
    "pdf_page",
)
ANSWER_SCORES: dict[str, float] = {"yes": 1.0, "partial": 0.5, "no": 0.0}
BIB_KEY_PATTERN = re.compile(r"^@\w+\{([^,\s]+),", re.MULTILINE)


@dataclass(frozen=True)
class ChecklistItem:
    item_id: str
    sector: str
    csf_function: str
    source_key: str


def load_bib_keys(bib_path: Path) -> set[str]:
    return set(BIB_KEY_PATTERN.findall(bib_path.read_text(encoding="utf-8")))


def validate(
    data: dict, bib_keys: set[str]
) -> tuple[list[ChecklistItem], list[str]]:
    errors: list[str] = []
    items: list[ChecklistItem] = []
    seen: set[str] = set()
    sectors = data.get("sectors", {})
    for index, raw in enumerate(data.get("items", []), start=1):
        missing = [name for name in REQUIRED_FIELDS if not str(raw.get(name, "")).strip()]
        label = raw.get("id", f"item #{index}")
        if missing:
            errors.append(f"{label}: missing field(s) {', '.join(missing)}")
            continue
        if raw["id"] in seen:
            errors.append(f"{label}: duplicate id")
        seen.add(raw["id"])
        if raw["sector"] not in sectors:
            errors.append(f"{label}: unknown sector '{raw['sector']}'")
        if raw["csf_function"] not in CSF_FUNCTIONS:
            errors.append(f"{label}: invalid CSF function '{raw['csf_function']}'")
        if raw["source_key"] not in bib_keys:
            errors.append(f"{label}: source key '{raw['source_key']}' not in references.bib")
        items.append(
            ChecklistItem(raw["id"], raw["sector"], raw["csf_function"], raw["source_key"])
        )
    return items, errors


def coverage(items: list[ChecklistItem], sectors: dict[str, str]) -> dict[str, dict[str, int]]:
    table = {sector: {fn: 0 for fn in CSF_FUNCTIONS} for sector in sectors}
    for item in items:
        if item.sector in table and item.csf_function in CSF_FUNCTIONS:
            table[item.sector][item.csf_function] += 1
    return table


def score_assessment(
    answers: dict[str, str], items: list[ChecklistItem]
) -> tuple[dict[str, tuple[float, int]], list[str]]:
    """Return {sector: (score, answered_count)} and a list of answer errors."""
    by_id = {item.item_id: item for item in items}
    totals: dict[str, list[float]] = {}
    errors: list[str] = []
    for item_id, answer in answers.items():
        if item_id not in by_id:
            errors.append(f"assessment: unknown item '{item_id}'")
            continue
        if answer not in ANSWER_SCORES:
            errors.append(f"assessment: {item_id} has invalid answer '{answer}'")
            continue
        totals.setdefault(by_id[item_id].sector, []).append(ANSWER_SCORES[answer])
    return {s: (sum(v) / len(v), len(v)) for s, v in totals.items()}, errors


def render(
    items: list[ChecklistItem],
    sectors: dict[str, str],
    errors: list[str],
    scores: dict[str, tuple[float, int]] | None,
) -> str:
    lines = [f"Checklist items: {len(items)} | Sectors: {len(sectors)}", "-" * 62]
    lines.append("Sector " + " ".join(f"{fn:>3}" for fn in CSF_FUNCTIONS) + "  Total  Gaps")
    for sector, counts in coverage(items, sectors).items():
        gaps = [fn for fn in CSF_FUNCTIONS if counts[fn] == 0]
        lines.append(
            f"{sector:<6} "
            + " ".join(f"{counts[fn]:>3}" for fn in CSF_FUNCTIONS)
            + f"  {sum(counts.values()):>5}  {','.join(gaps) if gaps else '-'}"
        )
    lines.append("-" * 62)
    lines.append(f"Citation/schema errors: {len(errors)}")
    lines.extend(f"  - {error}" for error in errors)
    if scores is not None:
        lines.append("Self-assessment (yes=1, partial=0.5, no=0):")
        for sector, (value, count) in sorted(scores.items()):
            lines.append(f"  {sector}: {value * 100:.1f}% across {count} answered item(s)")
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    if len(argv) not in (3, 4):
        print(
            "usage: checklist_verifier.py <checklists.json> <references.bib> [assessment.json]",
            file=sys.stderr,
        )
        return 2
    data = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
    items, errors = validate(data, load_bib_keys(Path(argv[2])))
    scores = None
    if len(argv) == 4:
        answers = json.loads(Path(argv[3]).read_text(encoding="utf-8"))["answers"]
        scores, answer_errors = score_assessment(answers, items)
        errors.extend(answer_errors)
    print(render(items, data.get("sectors", {}), errors, scores))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
