# Lab — Volume 2, Chapter 5: Auditing a Degree Programme Against CSEC2017, CyBOK and the NICE Framework

## Objective
Check whether a cybersecurity degree covers what the international reference frameworks expect, before an accreditation visit or a curriculum revision. `curriculum_coverage.py` reads a programme file that lists the security-bearing courses of a degree and, for each course, the contact hours it gives to each CSEC2017 knowledge area, the crosscutting concepts it reinforces, and the CyBOK knowledge areas it draws on. It reports:

1. **CSEC2017 knowledge areas:** contact hours for each of the eight knowledge areas (Data, Software, Component, Connection, System, Human, Organizational and Societal Security), marked `MISSING` (0 h), `THIN` (below the programme's own threshold) or `OK`. CSEC2017 says the essentials of every knowledge area "should be covered in every cybersecurity program" but sets no hour count, so the threshold is a parameter you choose.
2. **Crosscutting concepts:** how many courses reinforce each of CSEC2017's six concepts (Confidentiality, Integrity, Availability, Risk, Adversarial Thinking, Systems Thinking).
3. **CyBOK 1.2:** how many of its 21 knowledge areas the courses touch. This is for information only: CyBOK is a body of knowledge, not a curriculum standard, and this lab does not assume that any single degree should cover all of it.
4. **NICE Framework:** whether each work role the programme targets exists in NICE Framework Components v2.2.0 (42 work roles in five categories: OG, DD, IO, PD, IN). A well-formed ID that is not in v2.2.0 is a finding; a malformed ID is invalid input.

It raises a finding for every `MISSING` or `THIN` knowledge area or concept and for every unknown work role. It also rejects a course whose mapped hours exceed `credits × contact_hours_per_credit`, which catches double counting. Uses the Python 3 standard library only.

## Data Notice
`programme_case.json` describes a **fictional** programme at a fictional university; it is not based on any real Bangladeshi programme. Course codes, hours and mappings are invented for teaching. The value `contact_hours_per_credit: 14` is a teaching assumption (one hour a week over a 14-week term), not a University Grants Commission rule. The file contains no personal data.

## Prerequisites
- Ubuntu 24.04 (WSL2) with Python 3 (standard library only; tested with Python 3.12.3), or Docker with the `python:3.12-slim` image.

## Usage
```bash
python3 curriculum_coverage.py programme_case.json
```
Exit code `0` means no findings; `1` means findings were reported (expected for the sample programme, which has no Societal Security hours, thin Component and Human Security, Confidentiality in only one course, and one work role ID that does not exist in v2.2.0); `2` means the programme file is invalid (bad JSON, a missing key, a non-numeric or out-of-range value, an unknown knowledge area or concept name, a malformed work role ID, or a course with more mapped hours than its credits allow).

### Programme format
- `programme`: a display name.
- `parameters`: `min_hours_per_ka`, `min_courses_per_concept`, `contact_hours_per_credit`.
- `courses`: `code`, `title`, `credits`, `csec_hours` (knowledge area → hours, names exactly as in CSEC2017), `concepts` (list), `cybok` (list, names exactly as in CyBOK 1.2).
- `target_roles`: NICE work role IDs such as `PD-WRL-003`.

## Tests
```bash
python3 -m unittest test_curriculum_coverage -v
```

## Container Run (no host Python required)
```bash
docker run --rm -v "$PWD":/lab:ro -w /lab -e PYTHONDONTWRITEBYTECODE=1 python:3.12-slim \
  python3 curriculum_coverage.py programme_case.json
```
