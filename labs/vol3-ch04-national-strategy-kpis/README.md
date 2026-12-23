# Lab — Volume 3, Chapter 4: Checking a Strategy's Indicators

## Objective
A national strategy is held to account through its indicators. ITU's *Guide to Developing a National Cybersecurity Strategy* (3rd edition, 2025) sets out what an indicator needs:
- it should be SMART (Specific, Measurable, Achievable, Relevant, Time-related);
- it needs a baseline ("Baseline metrics are essential for effective monitoring");
- it should be monitored by an entity able to report on progress.

`kpi_check.py` reads a register of strategy indicators. It flags those that cannot hold anyone to account. For the rest, it compares measured progress with the straight-line path from baseline to target:

```
done     = (latest - baseline) / (target - baseline)
expected = min(1, days(baseline date -> latest date)
                  / days(baseline date -> target date))
```

The status is decided as follows:
- **ACHIEVED** when `done >= 1`;
- **ON TRACK** when `done >= expected - tolerance`;
- **BEHIND** otherwise;
- **NOT TRACKABLE** when the baseline, the target or the latest value is missing.

The formula works for falling targets too (for example, days to patch), because the signs cancel.

| Tag | What it flags |
|---|---|
| `OWNER` | no accountable owner named |
| `SOURCE` | no data source named |
| `BASELINE` | no dated baseline value |
| `TARGET` | no dated target value |
| `DEADLINE` | a target date after the strategy period ends |
| `RANK` | a rank in an external index, which also moves when other countries change |
| `OUTPUT` | an activity count (an "output") with no paired outcome indicator |
| `STALE` | a latest value older than the register's age limit |

Uses the Python 3 standard library only.

## Data Notice
The strategy ("Riveria"), indicators, owners and all values in `indicators.json` are **fictional**. They do not describe Bangladesh or any real strategy. The 10-point tolerance and the 400-day age limit are **teaching parameters**.

The straight-line path is a simplification: many programmes start slowly and speed up, so "behind" is a prompt for a question, not a verdict. The script checks form, not whether a target is ambitious, affordable or the right thing to measure.

## Prerequisites
- Ubuntu 24.04 (WSL2) with Python 3, standard library only (tested with Python 3.12.3); or
- Docker with the `python:3.12-slim` image.

## Usage
```bash
python3 kpi_check.py indicators.json
```

Exit codes:
- `0`: every indicator well formed and achieved or on track;
- `1`: at least one finding, or an indicator behind or not trackable (expected for the sample file);
- `2`: invalid input. This includes:
  - bad JSON;
  - a missing top-level key;
  - a date not in `YYYY-MM-DD` form;
  - an end date not after the start;
  - a tolerance outside 0 to below 1;
  - a non-positive age limit;
  - an empty indicator list;
  - a missing or duplicate id;
  - a missing name;
  - an unknown kind;
  - a `pairs_with` naming an unknown indicator;
  - a non-numeric value;
  - a target equal to the baseline;
  - a target date not after the baseline date;
  - a latest date before the baseline date.

### File format
- **Top level:**
  - `strategy`, `start`, `end`, `as_of`;
  - optional `tolerance` (default 0.10) and `max_age_days` (default 400);
  - `indicators`.
- **Each indicator:**
  - `id`, `name`, `kind` (`outcome`, `output` or `rank`);
  - optional `pairs_with` (the id of the outcome an output supports);
  - `owner`, `source`;
  - `baseline`, `target` and `latest`, each `{"value": number, "date": "YYYY-MM-DD"}`.

  A value without a date counts as missing.

## Tests
```bash
python3 -m unittest test_kpi_check -v
```

## Container Run (no host Python required)
```bash
docker run --rm -v "$PWD":/lab:ro -w /lab -e PYTHONDONTWRITEBYTECODE=1 python:3.12-slim \
  python3 kpi_check.py indicators.json
```
