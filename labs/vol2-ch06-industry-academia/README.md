# Lab — Volume 2, Chapter 6: A Readiness Gate for University Cybersecurity-Clinic Engagements

## Objective
A university cybersecurity clinic sends trained students to help small businesses, NGOs and schools that cannot afford commercial security services. Before any student touches a client's systems, someone has to check that the paperwork, training and supervision are in place. `clinic_engagements.py` reads a clinic's plan for a term and decides, for each engagement, **GO** or **HOLD**. An engagement is held when:

1. no memorandum of understanding (MoU) with the client is signed;
2. it includes technical testing (`vulnerability_scan` or `penetration_test`) without a signed written authorisation that names the targets (IP addresses or networks) and covers every day from the start date to the report due date;
3. a student has fewer training hours than the clinic's policy requires;
4. a supervisor would oversee more students than the policy allows, counting each student once across all of that supervisor's engagements;
5. the client is marked high-risk and a student has no pseudonym;
6. the report is due later than the policy allows after the start date;
7. findings would be stored anywhere other than approved storage.

Awareness sessions, policy reviews and interview-based risk assessments do not need a testing authorisation, but they still need an MoU. Uses the Python 3 standard library only.

## Data Notice
`clinic_plan.json` describes a **fictional** clinic, fictional clients and fictional students (IDs only, no names). The scope addresses are taken from the IPv4 ranges reserved for documentation (RFC 5737: `192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24`) and belong to no real organisation. The policy values (24 training hours, 4 students per supervisor, 30 days to report) are teaching parameters, not a legal or university standard. The file contains no personal data.

This model does **not** make any testing lawful. Whether a given test needs more than the client's written consent under Bangladeshi law is a question for the university's legal office.

## Prerequisites
- Ubuntu 24.04 (WSL2) with Python 3 (standard library only; tested with Python 3.12.3), or Docker with the `python:3.12-slim` image.

## Usage
```bash
python3 clinic_engagements.py clinic_plan.json
```
Exit code `0` means every engagement is GO; `1` means at least one is on HOLD (expected for the sample plan); `2` means the plan is invalid (bad JSON, a missing or mistyped field, an unknown activity, supervisor or risk level, a date that is not ISO `YYYY-MM-DD`, a report due before the start, a scope entry that is not an IP address or network, duplicate supervisor IDs, a non-positive policy value, or no engagements).

### Plan format
- `clinic`: a display name.
- `policy`: `min_training_hours`, `max_students_per_supervisor`, `max_report_days`.
- `supervisors`: list of unique IDs.
- `engagements`: `id`, `client`, `risk` (`standard` or `high`), `activities` (any of `awareness`, `policy_review`, `risk_assessment`, `vulnerability_scan`, `penetration_test`), `mou_signed`, optional `authorisation` (`signed`, `scope`, `valid_from`, `valid_to`), `supervisor`, `start`, `report_due`, `students` (`id`, `training_hours`, `pseudonym` or `null`), `data_store`.

## Tests
```bash
python3 -m unittest test_clinic_engagements -v
```

## Container Run (no host Python required)
```bash
docker run --rm -v "$PWD":/lab:ro -w /lab -e PYTHONDONTWRITEBYTECODE=1 python:3.12-slim \
  python3 clinic_engagements.py clinic_plan.json
```
