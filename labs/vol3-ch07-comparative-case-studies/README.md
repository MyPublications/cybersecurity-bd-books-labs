# Lab — Volume 3, Chapter 7: One Incident, Many Clocks

## Objective
When one incident touches several countries, each country's reporting rule starts its own clock. The rules differ in three ways:
- **The anchor.** Some clocks run from the moment the incident **occurred**, others from when it was **detected** (noticed, or came to the entity's knowledge), and some from when an earlier report was sent.
- **The length.** A clock may have a fixed number of hours, or none at all ("without delay", "immediately").
- **The time zone.** Each authority reads the deadline in its own local time.

`clock_check.py` reads one incident, the rules that apply to it, and the reports actually sent. It computes every deadline, shows it in the rule's local time and in UTC, and gives each step a status:

| Status | Meaning |
|---|---|
| `MET` | sent on or before the deadline |
| `LATE` | sent after the deadline |
| `NOT-SENT` | not sent, and the deadline passed before the as-of time |
| `PENDING` | not sent, and the deadline is still ahead |
| `UNTIMED` | the rule sets no hour, so lateness cannot be judged |
| `WAITING` | the clock runs from an earlier step that has not been sent |
| `NO-ANCHOR` | the clock runs from occurrence, and the occurrence time is unknown |

It reports five kinds of finding:

| Tag | What it flags |
|---|---|
| `LATE` | a report sent after its deadline |
| `NOT-SENT` | a deadline that passed with no report |
| `UNTIMED` | a step with no hour: the report's timing cannot be judged against the rule |
| `NO-ANCHOR` | a clock that cannot start, because it runs from an unknown occurrence time |
| `EXPIRED-AT-DETECTION` | a clock that runs from occurrence and ended before the incident was detected, so no report could have met it |

The last three are findings about the **rule**, not about the entity. They show where a rule's design, rather than a reporter's diligence, decides the outcome.

The sample file encodes four rule shapes, as read in Chapter 7:
- **Bangladesh, Cyber Security Act 2026, s.9(4) proviso:** report to the National CERT "without delay" (no hour).
- **Bangladesh Bank, Guidelines on Cybersecurity Framework, clause 8.1.2.1:** report a critical cyber incident within 72 hours "from the time of occurrence".
- **Malaysia, P.U. (A) 220/2024, regulation 2:** notify "immediately" on knowledge; give particulars within six hours of knowledge; give supplementary information within fourteen days (336 hours) after the first notification.
- **India, CERT-In directions of 28 April 2022, direction (ii):** report within 6 hours of noticing.

## Data Notice
The incident, the "Kestrel Pay Group" and its subsidiaries, and every time in `incident.json` are **fictional**.

The rule shapes are the chapter's reading of the cited texts, simplified for teaching:
- one detection time is used for "noticing" and "knowledge";
- the CSA s.9(4) proviso is triggered when an incident occurs, but it sets no hour, so the sample measures the report's timing from detection, the earliest moment a report is possible;
- thresholds (for example, what counts as a "critical" incident) and the content of each report are left out;
- whether a rule applies to an entity is decided by the person preparing the file, not by the script.

**This is not legal advice and not a compliance tool.** Laws change; check the current text of each rule before relying on it.

## Prerequisites
- Ubuntu 24.04 (WSL2) with Python 3, standard library only (tested with Python 3.12.3); or
- Docker with the `python:3.12-slim` image.

## Usage
```bash
python3 clock_check.py incident.json
```

Exit codes:
- `0`: no findings;
- `1`: at least one finding (expected for the sample file);
- `2`: invalid input. This includes:
  - bad JSON, or a missing `incident`, `regimes` or `sent`;
  - an incident name, country, rule or wording that is empty or too long (68, 16, 30 and 30 characters);
  - a time that is not ISO 8601 or has **no UTC offset** (for example `2030-03-05T09:00` without `+06:00`);
  - an occurrence after detection, or a detection after the as-of time;
  - a zone not written as `+HH:MM` or `-HH:MM`, or beyond ±14:59;
  - a regime id not matching `[A-Z][A-Z0-9-]{0,7}`, or a duplicate regime id;
  - no steps; a step id not matching `[a-z][a-z0-9-]{0,11}`, or a duplicate step id;
  - an anchor that is not `occurred`, `detected` or the id of an **earlier** step of the same regime;
  - `hours` that is not a whole number from 1 to 8760 or `null`, or a `null` without `wording`;
  - a sent report naming an unknown regime or step, sent twice, or dated before detection or after the as-of time;
  - a report for a step that was sent before the step its clock runs from (or when that step was never sent).

  Booleans are not accepted as numbers.

### File format
- **`incident`:** `name`, `occurred` (a time, or `null` if unknown), `detected`, `as_of`.
- **`regimes`:** a list. Each has:
  - `id`, `country`, `rule`, and `zone` (the local offset used for display);
  - `steps`: a list of `id`, `anchor`, `hours`, and `wording` when `hours` is `null`.
- **`sent`:** a list of `regime`, `step` and `at` (the time the report was sent).

## Tests
```bash
python3 -m unittest test_clock_check -v
```

## Container Run (no host Python required)
```bash
docker run --rm -v "$PWD":/lab:ro -w /lab -e PYTHONDONTWRITEBYTECODE=1 python:3.12-slim \
  python3 clock_check.py incident.json
```
