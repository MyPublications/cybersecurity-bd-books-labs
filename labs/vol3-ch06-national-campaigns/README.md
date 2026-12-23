# Lab — Volume 3, Chapter 6: Outputs, Outcomes and Safe Publication

## Objective
A national awareness campaign is easy to count and hard to judge. Leaflets printed, people reached and workshops held show what the campaign *did*. They do not show whether anything *changed*. The *Bangladesh Cybersecurity Strategy 2021–2025* promised "a corresponding measurement mechanism … to evaluate the effectiveness" of awareness programmes. This lab shows what such a mechanism has to check.

`campaign_check.py` reads a campaign file in which each objective has indicators of three kinds:

| Kind | Meaning | Example |
|---|---|---|
| `activity` | what the campaign did | leaflets distributed |
| `output` | whom it reached | people reached, teachers trained |
| `outcome` | what changed | a survey share, a count of reports |

An outcome comes from one of two sources:
- `survey`: a proportion measured in two rounds (baseline and latest), each with a date, a share `p` and a sample size `n`;
- `reports`: a count, such as reports to a helpline.

The script reports six kinds of finding:

| Tag | What it flags |
|---|---|
| `OUTPUT-ONLY` | an objective has no outcome indicator |
| `NO-BASELINE` | a survey outcome has no baseline, or its baseline was taken on or after the campaign start |
| `NOISE` | a survey change is no larger than its margin of error |
| `UNPAIRED` | a count of reports has no survey outcome under the same objective, so a rise cannot be told apart from a rise in harm |
| `SMALL-CELL` | a published count is below the minimum cell size; it is shown as `<min` |
| `DERIVABLE` | exactly one cell is suppressed and the cells add up to the published total, so subtraction reveals it |

The margin for the change between two survey rounds is:

```
margin = z x sqrt(deff x (p1(1 - p1)/n1 + p2(1 - p2)/n2))
```

Here `z` is 1.96 for 95% confidence and `deff` is the design effect, which allows for clustered samples. A change counts as `IMPROVED` or `WORSE` only when it is larger than the margin, in the direction set by `higher_is_better` (default `true`). Otherwise it is `NO CLEAR CHANGE`.

Uses the Python 3 standard library only.

## Data Notice
The campaign ("Safe Online 2029"), its objectives, the areas ("Northfield", "Eastmere", "Saltmarsh", "Hollin") and every figure in `campaign.json` are **fictional**. No Bangladeshi survey, campaign or report count is reproduced.

The rule values (`z`, the design effect and the minimum cell size) are **teaching parameters**. They are not an official statistical method. A real survey needs a statistician to set its design effect, weights and suppression rules.

The margin formula assumes two independent samples with a simple design effect. It is a screening check, not a full significance test.

## Prerequisites
- Ubuntu 24.04 (WSL2) with Python 3, standard library only (tested with Python 3.12.3); or
- Docker with the `python:3.12-slim` image.

## Usage
```bash
python3 campaign_check.py campaign.json
```

Exit codes:
- `0`: no findings;
- `1`: at least one finding (expected for the sample file);
- `2`: invalid input. This includes:
  - bad JSON, or a missing `campaign`, `start`, `end`, `rules`, `objectives` or `indicators`;
  - a date not in `YYYY-MM-DD` form, or an end date not after the start;
  - `z` outside 0.5 to 4, a design effect outside 1 to 10, or a minimum cell size below 1;
  - no objectives;
  - a missing or duplicate objective or indicator id, or a missing name;
  - an indicator naming an unknown objective, or with an unknown `kind` or `source`;
  - a missing or negative `value` where a count is needed;
  - a survey round with `p` outside 0 to 1, `n` below 1, or a latest round not after its baseline;
  - a `higher_is_better` that is not `true` or `false`;
  - a `published` block naming an unknown indicator or one without a count, with no cells, or with a cell missing its area or count.

  Booleans are not accepted as numbers.

### File format
- **Top level:** `campaign`, `start`, `end`.
- **`rules`:** `z`, `design_effect`, `min_cell`.
- **`objectives`:** a list of `id` and `name`.
- **`indicators`:** a list. Each has:
  - `id`, `objective`, `kind`, `name`;
  - for activities, outputs and `reports` outcomes: `value` (a whole number);
  - for `survey` outcomes:
    - `latest` (`date`, `p`, `n`);
    - optionally `baseline` (same fields);
    - optionally `higher_is_better`.
- **`published`** (optional): the `indicator` whose count is broken down, and `cells`, a list of `area` and `count`.

## Tests
```bash
python3 -m unittest test_campaign_check -v
```

## Container Run (no host Python required)
```bash
docker run --rm -v "$PWD":/lab:ro -w /lab -e PYTHONDONTWRITEBYTECODE=1 python:3.12-slim \
  python3 campaign_check.py campaign.json
```
