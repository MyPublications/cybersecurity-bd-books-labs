#!/usr/bin/env python3
"""Practitioner tool matrix and certification roadmap builder.

Volume 1, Appendix C lab. Python 3 standard library only.

1. Validates that every tool and certification cites a key in references.bib
   and that every book-lab tool path exists in the repository.
2. Counts tools per NIST CSF 2.0 function.
3. Orders certifications by stated experience (unstated last) and reports
   minutes per question and English-exam retirement status on an as-of date.

Exit code 0: datasets valid. Exit code 1: validation errors found.
"""

from __future__ import annotations

import json
import re
import sys
from datetime import date
from pathlib import Path

CSF_FUNCTIONS: tuple[str, ...] = ("GV", "ID", "PR", "DE", "RS", "RC")
BIB_KEY_PATTERN = re.compile(r"^@\w+\{([^,\s]+),", re.MULTILINE)
RETIRING_WINDOW_DAYS = 365


def load_bib_keys(bib_path: Path) -> set[str]:
    return set(BIB_KEY_PATTERN.findall(bib_path.read_text(encoding="utf-8")))


def validate(tools: list[dict], certs: dict, bib_keys: set[str], repo_root: Path) -> list[str]:
    errors: list[str] = []
    for tool in tools:
        if tool["source_key"] not in bib_keys:
            errors.append(f"tool {tool['name']}: unknown source key '{tool['source_key']}'")
        if tool["csf_function"] not in CSF_FUNCTIONS:
            errors.append(f"tool {tool['name']}: invalid CSF function '{tool['csf_function']}'")
        if tool["lab_path"] and not (repo_root / tool["lab_path"]).is_dir():
            errors.append(f"tool {tool['name']}: lab path not found '{tool['lab_path']}'")
    for cert in certs["certifications"]:
        if cert["source_key"] not in bib_keys:
            errors.append(f"cert {cert['id']}: unknown source key '{cert['source_key']}'")
    for cert_id, key in certs.get("retirement_sources", {}).items():
        if key not in bib_keys:
            errors.append(f"cert {cert_id}: unknown retirement source key '{key}'")
    return errors


def function_counts(tools: list[dict]) -> dict[str, int]:
    counts = {fn: 0 for fn in CSF_FUNCTIONS}
    for tool in tools:
        if tool["csf_function"] in counts:
            counts[tool["csf_function"]] += 1
    return counts


def retirement_status(retirement: str | None, as_of: date) -> str:
    if retirement is None:
        return "no date published"
    days = (date.fromisoformat(retirement) - as_of).days
    if days < 0:
        return f"RETIRED {-days} day(s) ago"
    if days == 0:
        return "RETIRES TODAY"
    if days <= RETIRING_WINDOW_DAYS:
        return f"RETIRING in {days} day(s)"
    return f"active ({days} days to retirement)"


def roadmap(certs: list[dict]) -> list[dict]:
    return sorted(
        certs,
        key=lambda c: (c["experience_years"] is None, c["experience_years"] or 0, c["id"]),
    )


def minutes_per_question(cert: dict) -> str:
    if not cert["questions"] or not cert["minutes"]:
        return "n/a"
    return f"{cert['minutes'] / cert['questions']:.2f}"


def render(tools: list[dict], certs: dict, errors: list[str], as_of: date) -> str:
    counts = function_counts(tools)
    lines = [f"Tools: {len(tools)} | Certifications: {len(certs['certifications'])} | As of: {as_of}"]
    lines.append("Tools per CSF function: " + " ".join(f"{fn}={counts[fn]}" for fn in CSF_FUNCTIONS))
    lines.append("-" * 72)
    lines.append(f"{'Step':<5}{'Cert':<7}{'Exp(y)':<8}{'Min/Q':<7}English exam status")
    for step, cert in enumerate(roadmap(certs["certifications"]), start=1):
        experience = "n/s" if cert["experience_years"] is None else str(cert["experience_years"])
        lines.append(
            f"{step:<5}{cert['id']:<7}{experience:<8}{minutes_per_question(cert):<7}"
            f"{retirement_status(cert['english_retirement'], as_of)}"
        )
    lines.append("-" * 72)
    lines.append(f"Validation errors: {len(errors)}")
    lines.extend(f"  - {error}" for error in errors)
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    if len(argv) != 5:
        print(
            "usage: roadmap_matrix.py <tools.json> <certs.json> <references.bib> <YYYY-MM-DD>",
            file=sys.stderr,
        )
        return 2
    tools = json.loads(Path(argv[1]).read_text(encoding="utf-8"))["tools"]
    certs = json.loads(Path(argv[2]).read_text(encoding="utf-8"))
    bib_path = Path(argv[3])
    as_of = date.fromisoformat(argv[4])
    errors = validate(tools, certs, load_bib_keys(bib_path), bib_path.resolve().parent)
    print(render(tools, certs, errors, as_of))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
