# Lab — Volume 2, Chapter 2: STRIDE-per-Element Threat Model for Mobile e-KYC Onboarding

## Objective
Treat a threat model as data you can check. `threat_model.py` reads a data flow diagram (DFD) of a fictional mobile e-KYC onboarding flow and:

1. checks two DFD construction rules from Hernan, Lambert, Ostwald and Shostack, "Uncover Security Design Flaws Using the STRIDE Approach" (MSDN Magazine, November 2006): every data flow needs a process at one end, and every data store must be both written and read;
2. enumerates threats with the STRIDE-per-element chart from the same article (data flows and data stores: Tampering, Information disclosure, Denial of service; processes: all six; interactors: Spoofing, Repudiation);
3. flags data flows that cross a trust boundary without both authentication and encryption;
4. reports which enumerated threats still lack an implemented mitigation (planned controls do not count).

Uses the Python 3 standard library only.

## Data & Privacy Notice
`ekyc_dfd.json` describes a **fictional** system. It contains no personal data, real endpoints or credentials. Control names cite public standards (OWASP MASVS v2.1.0, OWASP ASVS 5.0.0, OWASP API Security Top 10 2023, Bangladesh Bank e-KYC Guidelines 2026) as illustrative design choices, not as statements of what those documents require for this exact element.

## Prerequisites
- Ubuntu 24.04 (WSL2) with Python 3 (standard library only; tested with Python 3.12.3), or Docker with the `python:3.12-slim` image.

## Usage
```bash
python3 threat_model.py ekyc_dfd.json
```
Exit code `0` means no findings; `1` means findings were reported (expected for the sample model); `2` means the DFD file is invalid.

### DFD format
- `nodes`: `id`, `type` (`process`, `data_store`, `interactor`), `name`, `zone` (trust zone).
- `flows`: `id`, `source`, `target`, `data`, and for boundary-crossing flows `authenticated` and `encrypted` (booleans).
- `mitigations`: `{element_id: {STRIDE_letter: {"status": "implemented"|"planned", "control": "..."}}}`. A mitigation for a threat the chart does not assign to that element type is rejected.

## Tests
```bash
python3 -m unittest test_threat_model -v
```

## Container Run (no host Python required)
```bash
docker run --rm -v "$PWD":/lab:ro -w /lab -e PYTHONDONTWRITEBYTECODE=1 python:3.12-slim \
  python3 threat_model.py ekyc_dfd.json
```
