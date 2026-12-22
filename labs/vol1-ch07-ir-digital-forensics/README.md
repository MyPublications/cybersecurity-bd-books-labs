# Lab — Volume 1, Chapter 7: Evidence Integrity, Chain of Custody, and Volatile Collection Order

## Objective
Audit a fictional incident case file the way a reviewing examiner would before evidence is relied on:

1. Re-compute the SHA-256 digest (FIPS 180-4) of each evidence item and compare it with the digest recorded at acquisition (NIST SP 800-86).
2. Verify chain-of-custody continuity — every transfer must start from the current holder and must not be backdated.
3. Score the volatile-data collection order against the NIST SP 800-86 Section 5.2.1 recommended order by counting pairwise inversions.

Uses the Python 3 standard library only.

## Data & Privacy Notice
`case_file.json` and everything in `evidence/` are **fictional, inert teaching artifacts**. `img_cache.php.txt` is a plain-text placeholder, not a web shell. IP addresses use the RFC 5737 documentation range (`203.0.113.0/24`). The fixture deliberately contains one broken custody chain (EV-02), one modified evidence file (EV-03), and one collection-order inversion.

## Prerequisites
- Ubuntu 24.04 (WSL2) with Python 3 (standard library only; tested with Python 3.12.3), or Docker with the `python:3.12-slim` image.

## Usage
```bash
python3 evidence_integrity.py case_file.json
```
Exit code `0` means every check passed; exit code `1` means findings were reported (expected for the sample fixture).

## Tests
```bash
python3 -m unittest test_evidence_integrity -v
```

## Container Run (no host Python required)
```bash
docker run --rm -v "$PWD":/lab:ro -w /lab -e PYTHONDONTWRITEBYTECODE=1 python:3.12-slim \
  python3 evidence_integrity.py case_file.json
```
