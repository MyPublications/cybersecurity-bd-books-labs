# Lab — Volume 1, Appendix C: Practitioner Tool Matrix and Certification Roadmap

## Objective
Keep the Volume 1 tool matrix and certification roadmap accurate as data:

1. Validate that every tool and certification cites a key present in `references.bib`, and that every book-lab tool path exists.
2. Count tools per NIST CSF 2.0 function to expose coverage gaps.
3. Order the Volume 1 certifications by officially stated experience (unstated last), compute exam minutes per question, and report each English exam's retirement status on a chosen date.

Uses the Python 3 standard library only.

## Files
- `tools.json` — 16 tools (book labs plus open-source tools used in Chapters 2–7 and Appendices A–B).
- `certs.json` — BTL1, SSCP, Security+ (SY0-701), CySA+ (CS0-003), GCIH, with exam facts from official blueprints/pages and CompTIA's published retirement dates.
- `roadmap_matrix.py` — the builder.
- `test_roadmap_matrix.py` — unit tests.

## Data Notice
The exam facts and retirement dates in `certs.json` come from official vendor pages and change; re-check them before relying on them. The builder reads only local files: it does not run the tools in `tools.json` and contacts no system.

## Prerequisites
- Python 3, standard library only (tested with Python 3.12).
- The book's `references.bib` two directories above this folder (`../../references.bib`). The other book labs must sit beside this one, because `tools.json` lists lab paths that the builder checks. The companion repository has the same layout, with a copy of `references.bib` at its root, so the commands below work from a clone of either repository.

## Usage
```bash
python3 roadmap_matrix.py tools.json certs.json ../../references.bib 2026-12-22
```
Re-run with today's date before relying on the retirement column. Exit code `0` means the datasets are valid; exit code `1` means validation errors.

## Tests
```bash
python3 -m unittest test_roadmap_matrix -v
```

## Container Run (no host Python required)
```bash
docker run --rm -v "$PWD/../..":/book:ro -w /book/labs/vol1-app-c-practitioner-tools-certs \
  -e PYTHONDONTWRITEBYTECODE=1 python:3.12-slim \
  python3 roadmap_matrix.py tools.json certs.json ../../references.bib 2026-12-22
```
