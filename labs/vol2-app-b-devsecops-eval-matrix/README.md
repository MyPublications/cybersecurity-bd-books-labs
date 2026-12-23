# Lab — Volume 2, Appendix B: Choosing Security Tools with Gates, Weights and a Sensitivity Check

## Objective
Teams often choose a scanner by adding up scores in a spreadsheet. Two things go wrong. First, a tool can score highest and still be unusable: its licence does not fit the way the organisation will use it, the project has stopped releasing, the repository has been archived or moved, or the tool needs internet access where none is allowed. Second, a narrow winner can depend on weights that nobody can defend to two decimal places.

`tool_matrix.py` reads an intended use, a selection policy, weighted criteria and candidate tools grouped by category. For each tool it:

1. applies hard gates: an archived or moved repository, a last release older than the policy allows, a licence not on the organisation's allowed list for its intended use (`internal`, `embed` or `service`), and a need for network access when offline use is required;
2. computes a weighted score from criterion scores between 0 and 5.

For each category it ranks the tools that pass every gate (ties go to the lower id) and names the winner. It then ranks again with each criterion weight in turn multiplied by (1 − s) and (1 + s), where s is the sensitivity, and renormalises the weights each time. Findings are every gated tool, every category with no eligible tool, and every category whose winner changes under one of those shifts.

Uses the Python 3 standard library only.

## Data Notice
The organisation, tools, scores, release dates and weights in `matrix_case.json` are **fictional**. The tool names (`alpha-sast`, `bravo-sca` and so on) are not real products. Do not read them as ratings of any real tool.

The licence lists, the 365-day release limit, the weights and the 20% sensitivity are **teaching parameters**. The licence lists represent one fictional organisation's legal policy. They are not legal advice and are not a statement of what any licence permits. Read the licence itself and take legal advice before you embed a tool in a product or offer its function as a service. The licence names are SPDX identifiers.

A real evaluation must fill in scores from your own trials on your own code, record when they were made, and record the release dates and licences from the projects' own pages on that date.

## Prerequisites
- Ubuntu 24.04 (WSL2) with Python 3 (standard library only; tested with Python 3.12.3), or Docker with the `python:3.12-slim` image.

## Usage
```bash
python3 tool_matrix.py matrix_case.json
```
Exit code `0` means no findings; `1` means at least one finding (expected for the sample file); `2` means invalid input. Invalid input includes:

- bad JSON, or a top level that is not an object;
- a missing or mistyped field, or a boolean where a number is expected;
- a date that is not `YYYY-MM-DD`, or a release dated after `as_of`;
- a distribution other than `internal`, `embed` or `service`, or no licence list for the chosen distribution;
- a negative or non-integer release-age limit;
- a sensitivity that is not above 0 and at most 0.9;
- criterion weights that are zero, not between 0 and 1, or do not add up to 1;
- scores outside 0–5, or scores that do not cover exactly the criteria;
- duplicate tool ids, an empty `moved_to`, or no tools or criteria.

### File format
- `title`, `as_of` (`YYYY-MM-DD`).
- `use`: `distribution` (`internal`, `embed` or `service`) and `offline_required` (true/false).
- `policy`: `max_release_age_days` (integer), `sensitivity` (e.g. `0.2`), and `licences_allowed` with a list of SPDX identifiers for each distribution.
- `criteria`: criterion name → weight; weights add up to 1.
- `tools`: each with `id`, `name`, `category`, `licence`, `latest_release`, `archived`, `moved_to` (text or `null`), `offline` (true/false) and `scores` (criterion → 0–5).

## Tests
```bash
python3 -m unittest test_tool_matrix -v
```

## Container Run (no host Python required)
```bash
docker run --rm -v "$PWD":/lab:ro -w /lab -e PYTHONDONTWRITEBYTECODE=1 python:3.12-slim \
  python3 tool_matrix.py matrix_case.json
```
