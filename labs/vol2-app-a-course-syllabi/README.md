# Lab — Volume 2, Appendix A: Checking a Syllabus Before It Is Taught

## Objective
A syllabus makes promises that can be checked before the first class: enough contact hours for the credits claimed, a schedule that fits the semester, assessment weights that add up, and every course learning outcome (CLO) both taught and assessed. An offensive-security course makes further promises about safety and ethics. `syllabus_check.py` reads a JSON file of syllabi and, for each course:

1. adds up scheduled lecture and lab contact hours (hours per week × number of weeks in each block) and compares them with the hours the course's credit framework requires;
2. flags weeks scheduled twice or outside the semester;
3. checks that assessment weights total 100;
4. flags any CLO that is never taught or never assessed;
5. flags any lab block that names a lab not in the known list;
6. for an offensive-security course, requires an isolated range, written rules of engagement and at least one CLO mapped to the ethics programme outcome.

Uses the Python 3 standard library only.

## Data Notice
The three courses, their codes, CLOs, schedules and assessments in `syllabi_case.json` are **fictional** teaching examples. They are not the syllabi of any university.

The two credit frameworks in the file use contact hours per credit taken from public documents:

- `BNQF`: 14 lecture hours and 21 lab hours per credit. This is the face-to-face part of the Bangladesh National Qualifications Framework rule: one credit is 1 hour of lecture per week for 14 weeks, or 1.5 hours of lab per week for 14 weeks (Ministry of Education, BNQF update manual, December 2021, Table 2). BNQF counts one credit as 40 notional hours of learning in total; the lab checks contact hours only.
- `BAETE`: 12.5 lecture hours and 25 lab hours per credit. These are 750 and 1500 minutes, the minimums in the BAETE Accreditation Manual, Edition 2.1 (2022), for one semester credit hour in engineering programmes.

The programme outcomes `a` to `l` and the ethics outcome `h` follow the BAETE list of graduate attributes. The sample file applies that list to every course for simplicity; a programme should use its own outcomes. Which framework governs a particular course is a matter for the institution, its regulator and its accreditor. Check the current documents before relying on these numbers.

`known_labs` lists some of the companion labs from Volume 2 of this book series. The id `vol2-ch10-red-team` is deliberately not a real lab.

## Prerequisites
- Ubuntu 24.04 (WSL2) with Python 3 (standard library only; tested with Python 3.12.3), or Docker with the `python:3.12-slim` image.

## Usage
```bash
python3 syllabus_check.py syllabi_case.json
```
Exit code `0` means no findings; `1` means at least one finding (expected for the sample file); `2` means invalid input. Invalid input includes bad JSON, a top level that is not an object, a missing or mistyped field, a negative number, an unknown framework, a CLO mapped to an unknown programme outcome, a schedule or assessment naming an unknown CLO, `weeks` that are not two integers `[first, last]` with first ≤ last, or an empty course list.

### File format
- `frameworks`: each name maps to `lecture_hours_per_credit` and `lab_hours_per_credit` (contact hours).
- `programme_outcomes`: the outcome ids a CLO may map to; `ethics_po`: the id of the ethics outcome.
- `known_labs`: lab ids a schedule block may name.
- `courses`: each with `code`, `title`, `framework`, `semester_weeks` (integer), `lecture_credits`, `lab_credits`, `offensive`, `isolated_range` and `rules_of_engagement` (true/false), and:
  - `clos`: `id`, `po`, `text`;
  - `schedule`: blocks with `weeks` as `[first, last]`, `lecture_hours` and `lab_hours` **per week**, `clos` taught, and an optional `lab`;
  - `assessments`: `name`, `weight`, `clos` assessed.

## Tests
```bash
python3 -m unittest test_syllabus_check -v
```

## Container Run (no host Python required)
```bash
docker run --rm -v "$PWD":/lab:ro -w /lab -e PYTHONDONTWRITEBYTECODE=1 python:3.12-slim \
  python3 syllabus_check.py syllabi_case.json
```
