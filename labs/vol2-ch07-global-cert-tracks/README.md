# Lab — Volume 2, Chapter 7: A Certification Currency and Pathway Planner

## Objective
Certifications expire, exams retire, prerequisites chain together and experience rules decide whether passing an exam gives the full credential at all. `cert_pathways.py` reads a catalogue of certifications and a list of people, and for each person reports:

1. the status of every certification held on the "as of" date: **LIFETIME**, **ACTIVE**, **EXPIRING** (within the warning window) or **EXPIRED**, and whether a retired certification can still be renewed;
2. a CPE shortfall on any certification that is expiring;
3. for each planned certification, in order: whether it has been retired (and its named successor), whether its prerequisites are held or planned earlier, whether the person has the required experience (if not, passing the CISSP gives **Associate of ISC2**), and its known cost;
4. whether the known cost of the plan fits the person's budget.

Uses the Python 3 standard library only.

## Data Notice
The people in `people_case.json` are **fictional**. The catalogue values were taken on 23 December 2026 from the vendors' own pages (cited in the references of Volume 2, Chapter 7), and they change:

- **ISC2:** CISSP U.S. $749 and SSCP U.S. $249 (Asia Pacific standard registration); three-year cycles with 120 and 60 CPE credits; an annual maintenance fee of U.S. $135 for members and U.S. $50 for associates, the first paid before the credential is granted and one fee covering all of a member's ISC2 certifications; five years' CISSP experience, of which a degree **or** one approved credential may satisfy one year.
- **Linux Foundation:** CKA and CKS U.S. $445 each, valid two years; CKS candidates "must have taken and passed" the CKA.
- **AWS:** Security – Specialty U.S. $300, valid three years.
- **Microsoft:** AZ-500 retired on 31 August 2026 and cannot be renewed; its successor is SC-500, whose price depends on the country; associate certifications are valid for one year.
- **OffSec:** OSCP+ standalone exam U.S. $1,699, expiring three years after issue, available from 1 November 2024; OSCP and OSWE do not expire; OSWE is priced here at the U.S. $1,749 Course + Cert Bundle.

Fees are list prices in US dollars. The model makes **no currency conversion** and holds no taka prices. Taxes, discounts, retake fees and renewal costs other than the first ISC2 maintenance fee are not modelled. The experience rule is modelled for the CISSP only. Treating only an unexpired credential as "held" for the waiver is this lab's reading of ISC2's wording. Check every value against the vendor's page before you rely on it.

## Prerequisites
- Ubuntu 24.04 (WSL2) with Python 3 (standard library only; tested with Python 3.12.3), or Docker with the `python:3.12-slim` image.

## Usage
```bash
python3 cert_pathways.py people_case.json
```
Exit code `0` means no findings; `1` means at least one finding (expected for the sample file); `2` means invalid input. Invalid input includes bad JSON, a missing or mistyped field, an unknown certification, a date that is not ISO `YYYY-MM-DD`, an earned date after the as-of date or before the certification existed, a negative or non-numeric fee, a non-positive validity, a negative warning window, or no people.

### File format
- `as_of`: the date to assess.
- `warning_days`: the expiry warning window.
- `isc2_amf_usd`: `member` and `associate`.
- `catalogue`: per certification, `vendor`, `exam_usd` (number or `null`), `valid_years` (integer or `null` for no expiry), and optionally `cpe_cycle`, `requires`, `experience_months`, `waiver_months`, `waiver_credentials`, `retired`, `successor` and `available_from`.
- `people`: `id`, `role`, `holds` (`cert`, `earned`, optional `cpe`), `experience_months`, `degree`, `plan` (an ordered list) and `budget_usd`.

## Tests
```bash
python3 -m unittest test_cert_pathways -v
```

## Container Run (no host Python required)
```bash
docker run --rm -v "$PWD":/lab:ro -w /lab -e PYTHONDONTWRITEBYTECODE=1 python:3.12-slim \
  python3 cert_pathways.py people_case.json
```
