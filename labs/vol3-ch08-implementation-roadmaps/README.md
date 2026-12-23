# Lab — Volume 3, Chapter 8: Does the Roadmap Hold Together?

## Objective
A roadmap is a list of work packages with owners, money, durations and an order. It can look complete and still fail in four ways:
- **No owner or no money.** A package that nobody is named to deliver, or that has no funding source, will not start.
- **A hidden prerequisite.** A package needs something that another package delivers (for example, a guideline), but the plan does not make it wait.
- **A missed deadline.** The chain of packages before a dated milestone is longer than the time allowed.
- **No room left.** The whole programme runs past its horizon.

Bangladesh's DPP appraisal asks the same question in its own words: "Whether project activities are scheduled taking into account the work breakdown and critical path" (DPP item 15.4, *Handbook for DPP Preparation*, p. 47).

`roadmap_check.py` uses the **critical path method**:

| Step | What it computes |
|---|---|
| Forward pass | Each package starts as soon as every package it waits for has finished (early start and early finish). |
| Span | The latest early finish; the programme's length. |
| Backward pass | Working back from the span, the latest each package can finish without moving the span (late finish and late start). |
| Float | Late start minus early start: how many months a package can slip without delaying the programme. |
| Critical path | The packages with zero float. Any slip in them moves the end date. |

It reports six kinds of finding:

| Tag | What it flags |
|---|---|
| `NO-OWNER` | a package with no owner |
| `UNFUNDED` | a package with no funding source |
| `HIDDEN-PREREQ` | a package that needs something another package provides, but does not wait for it, directly or through other packages |
| `UNSOURCED` | a package that needs something no package provides |
| `LATE` | a package that finishes after its own deadline |
| `OVER-HORIZON` | a package that finishes after the programme horizon |

If the span is longer than 36 months, the script adds a note: the Green Book's general rule is that a project lasts three years "except for Special cases" (para 1.1.12, as quoted in the DPP Handbook, p. 12). The note is not a finding. A programme is often several projects.

## Data Notice
The roadmap in `roadmap.json` is **illustrative**:
- the durations, deadlines and dates are invented for teaching;
- owners are **roles** (ministry, agency, procurement, statistics, council, cii-owners), not named institutions;
- funding values are kinds of source (`revenue`, `partner`, `operator`), not amounts.

The package themes come from gaps discussed in Volume 3, but **this is not a government plan, and the script does not judge whether a plan is wise**. It checks only that the plan's own logic holds.

## Prerequisites
- Ubuntu 24.04 (WSL2) with Python 3, standard library only (tested with Python 3.12.3); or
- Docker with the `python:3.12-slim` image.

## Usage
```bash
python3 roadmap_check.py roadmap.json
```

Months are whole calendar months. A package that starts in July for 3 months occupies July, August and September and finishes at the end of September. A deadline of `2028-09` is met by a package that finishes in September 2028.

Exit codes:
- `0`: no findings;
- `1`: at least one finding (expected for the sample file);
- `2`: invalid input. This includes:
  - bad JSON, an unreadable file, or a missing `programme`, `start`, `horizon` or `packages`;
  - a month not written `YYYY-MM`, or a horizon before the start;
  - no packages, or more than 40;
  - a package that is not an object, lacks a required key, or has an **unknown key** (so a typo such as `afer` is caught rather than silently ignored);
  - an id not matching `[a-z][a-z0-9-]{0,11}`, or a duplicate id;
  - a name that is empty or longer than 40 characters, an owner longer than 14, or a funding source longer than 8;
  - `months` that is not a whole number from 1 to 60 (booleans are not accepted);
  - `after` that is not a list of ids, repeats an id, names the package itself, or names an unknown package;
  - a dependency cycle;
  - a tag not matching `[a-z][a-z0-9-]{0,15}`, a repeated tag, or a tag provided by two packages.

### File format
- **`programme`:** a title, at most 60 characters.
- **`start`, `horizon`:** months `YYYY-MM`. The horizon is the last month the programme may use.
- **`packages`:** a list. Each has:
  - `id`, `name`;
  - `owner` and `funding`: a string, or `null` when none is named. The key must be present, so a missing owner is a decision you can see;
  - `months` and `after` (the ids it waits for; `[]` for none);
  - optional `deadline` (a month), `needs` and `provides` (lists of tags).

## Tests
```bash
python3 -m unittest test_roadmap_check -v
```

## Container Run (no host Python required)
```bash
docker run --rm -v "$PWD":/lab:ro -w /lab -e PYTHONDONTWRITEBYTECODE=1 python:3.12-slim \
  python3 roadmap_check.py roadmap.json
```
