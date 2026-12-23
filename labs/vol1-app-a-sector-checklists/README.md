# Lab — Volume 1, Appendix A: Sector Checklist Verifier and Self-Assessment Scorer

## Objective
Treat the Appendix A sector checklists as data so they can be checked like code:

1. Validate every checklist item (required fields, NIST CSF 2.0 function `GV/ID/PR/DE/RS/RC`, unique id, known sector).
2. Confirm every cited source key exists in the book's `references.bib`.
3. Report per-sector CSF 2.0 function coverage and highlight gaps.
4. Optionally score a self-assessment (`yes` = 1, `partial` = 0.5, `no` = 0).

Uses the Python 3 standard library only.

## Files
- `sector_checklists.json` — 51 checklist items across five sectors; each item records its source key, clause, and PDF page.
- `sample_assessment.json` — a **fictional** government office's answers for the GOV checklist (teaching data only).
- `checklist_verifier.py` — the verifier.
- `test_checklist_verifier.py` — unit tests.

## Data Notice
Each item in `sector_checklists.json` summarises a clause of a published source and records its source key, clause and PDF page; check the source before relying on an item. `sample_assessment.json` is fictional teaching data. The verifier reads only local files and contacts no system.

## Prerequisites
- Python 3, standard library only (tested with Python 3.12).
- The book's `references.bib` two directories above this folder (`../../references.bib`). The companion repository has the same layout, with a copy of `references.bib` at its root, so the commands below work from a clone of either repository.

## Usage
```bash
python3 checklist_verifier.py sector_checklists.json ../../references.bib
python3 checklist_verifier.py sector_checklists.json ../../references.bib sample_assessment.json
```
Exit code `0` means the dataset is valid; exit code `1` means schema, citation, or answer errors were found.

## Tests
```bash
python3 -m unittest test_checklist_verifier -v
```

## Container Run (no host Python required)
```bash
docker run --rm -v "$PWD/../..":/book:ro -w /book/labs/vol1-app-a-sector-checklists \
  -e PYTHONDONTWRITEBYTECODE=1 python:3.12-slim \
  python3 checklist_verifier.py sector_checklists.json ../../references.bib sample_assessment.json
```
