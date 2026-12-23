# Lab — Volume 2, Chapter 9: Checking a National R&D Funding Round

## Objective
A national research agenda becomes real when a funding round turns priorities into funded projects. Ranking proposals by panel score alone can quietly undo the agenda: a priority area loses its share, the portfolio drifts towards one type of work, one institution takes most of the money, or a project promises an operational result with no organisation willing to host it. `rd_portfolio.py` reads a budget, priority areas, portfolio rules and candidate projects, and:

1. drops projects below the minimum panel score;
2. funds the rest in score order (ties: lower cost, then id) while they fit the remaining budget, and lists those that did not fit with the budget left at that point;
3. checks that each priority area receives at least its minimum share of the **budget**;
4. checks the funded mix of basic research, applied research and experimental development (the three types of R&D in the OECD *Frascati Manual 2015*) against policy bounds;
5. checks that no institution receives more than the maximum share of the **funded total**;
6. checks every funded project: a project that ends at or above the partner threshold (TRL 7, "system prototype demonstration in operational environment", in the EU Horizon 2020 TRL scale) must name a deployment partner, and every indicator must state a baseline, a target and a data source.

Uses the Python 3 standard library only.

## Data Notice
The funding round, projects, institutions, partners, scores and amounts in `round_case.json` are **fictional**. Amounts are teaching units, not taka. The rules (minimum score 60, priority minimums, type-mix bounds, a 40% institution cap and the TRL 7 partner threshold) are **teaching parameters** chosen to exercise each check. They are not a Bangladeshi policy or any funder's rule. The greedy score-order selection is a simple model; real panels use more judgement than this. Selection by score is used here because it shows how a portfolio can drift away from an agenda without anyone choosing that outcome.

Frascati types and TRLs are separate scales. The lab checks them separately and does not infer one from the other.

## Prerequisites
- Ubuntu 24.04 (WSL2) with Python 3 (standard library only; tested with Python 3.12.3), or Docker with the `python:3.12-slim` image.

## Usage
```bash
python3 rd_portfolio.py round_case.json
```
Exit code `0` means no findings; `1` means at least one finding (expected for the sample file); `2` means invalid input. Invalid input includes bad JSON, a missing or mistyped field, a non-positive budget or cost, a share outside 0–1, type-mix bounds that are not `[low, high]` with low ≤ high, an unknown priority or R&D type, TRLs outside `1 <= start <= end <= 9`, a partner that is neither text nor `null`, an indicator without a name, duplicate project ids, or no priorities or projects.

### File format
- `round`: a label.
- `policy`: `budget`, `min_score`, `max_institution_share`, `partner_from_trl`, and `type_mix` with `basic`, `applied` and `experimental` as `[low, high]` shares.
- `priorities`: `id`, `name` and `min_share` of the budget.
- `projects`: `id`, `title`, `priority`, `type`, `trl_start`, `trl_end`, `cost`, `score`, `institution`, `partner` (text or `null`) and `kpis` (each with `name`, `baseline`, `target`, `source`; a baseline of `0` counts as stated, `null` or `""` does not).

## Tests
```bash
python3 -m unittest test_rd_portfolio -v
```

## Container Run (no host Python required)
```bash
docker run --rm -v "$PWD":/lab:ro -w /lab -e PYTHONDONTWRITEBYTECODE=1 python:3.12-slim \
  python3 rd_portfolio.py round_case.json
```
