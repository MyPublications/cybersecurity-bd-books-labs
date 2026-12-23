# Lab — Volume 2, Appendix C: Checking a Research Proposal Before Submission

## Objective
Good research ideas are often rejected for reasons that have nothing to do with the idea. A budget line breaks a cap. A work package runs past the call's maximum duration. The team has no industry representative where the call requires one. An indicator has no baseline. A security project has no plan for disclosing the vulnerabilities it finds. Each of these can be caught by a checklist before submission.

`proposal_check.py` reads one call profile, the proposals written for it and some worked evaluation marks. For each proposal it checks:

1. **the budget:** the lines add up to the stated total; the total lies inside the call's grant range; capped categories stay under their caps (a percentage of the total, and an amount limit where one is given, whichever is lower); no line uses an ineligible category; and student allowances respect the limits on head count, months and monthly rate and match the student plan;
2. **the timeline:** the duration is within the call's maximum; work packages start and end inside the project; each milestone cites a known objective, falls inside the project and has a verification method; every objective has at least one milestone; and each performance indicator has a calculation, a baseline, a target and a verification method. Not every objective needs an indicator;
3. **the team:** exactly one sub-project manager (SPM), the allowed number of associate SPMs (ASPMs) and members, an industry-partner representative among the ASPMs or members when the call requires one, enough years of service ahead for academic SPMs and ASPMs, and other ongoing projects below the call's limit for academic team members;
4. **research integrity (the book's own rules, not the call's):** an ethics plan when people's data is used, a disclosure plan for vulnerability research, and a data plan that names a persistent identifier, a usage licence and access conditions;
5. **a self-score** against the call's rubric. The rubric must total 100. The script reports the score by section and the three largest gaps, and flags criteria left unscored or a total below the team's own target.

Every finding shows its basis in brackets: a clause of the call document, or `BOOK` for the book's own rules.

The script then works through the evaluation examples. In the source's Window 3 rule, the preliminary score is the mean of three evaluators' marks, and the mean of the presentation panel's marks (out of 10) is added. For other windows, two evaluators' marks that differ by more than 20 call for a third evaluator. The final score is then the mean of "the two closer evaluation marks". The script reports when the third mark is equally close to both, a case the source does not settle.

Uses the Python 3 standard library only.

## Data Notice
The proposals, teams, budgets, self-scores and evaluation marks in `proposals_case.json` are **fictional**. They describe no real project, university, company or person.

The call profile is a teaching snapshot taken from two public documents:
- the September 2024 **draft** *Operations Manual for Academic Transformation Fund (ATFOM)* of the Higher Education Acceleration and Transformation (HEAT) project, University Grants Commission of Bangladesh. It supplies the clause numbers in brackets: caps, ineligible items, student limits, team rules, duration and evaluation rules;
- the HEAT ATF Window-3b evaluation form posted in 2026. It supplies the rubric.

The manual is a draft and may have been revised. Before relying on any limit, check the current manual and call documents and update the profile.

The self-score target of 70 is the fictional team's own choice. The draft manual sets no pass mark. The research-integrity checks are the book's suggestions and are not ATF requirements. Nothing here is legal or financial advice.

## Prerequisites
- Ubuntu 24.04 (WSL2) with Python 3 (standard library only; tested with Python 3.12.3), or Docker with the `python:3.12-slim` image.

## Usage
```bash
python3 proposal_check.py proposals_case.json
```
Exit code `0` means no findings. `1` means at least one finding (expected for the sample file). `2` means invalid input. Invalid input includes:

- bad JSON, a missing or mistyped field, or a boolean where a number is expected;
- money that is not a whole number of taka;
- a grant range with its minimum above its maximum, a cap on an unknown category, or a team range that is not `[low, high]`;
- a rubric that does not total 100, or duplicate rubric or proposal ids;
- an unknown budget category, student level, team role or rubric id;
- a self-score outside 0 and the criterion's maximum;
- evaluation marks outside 0–100 (panel 0–10), a Window 3 example without exactly three marks and one to six panel marks, or a third mark when the first two differ by 20 or less.

### File format
- `call`:
  - `name`, `max_months`, `duration_basis`;
  - `grant_tk` (`min`, `max`) and `grant_basis`;
  - `categories` (allowed budget categories) and `ineligible` (category → basis);
  - `caps` (each with `category`, `max_pct`, optional `max_tk`, and `basis`);
  - `students` (`category`, `basis`, and `levels`, each with `max_count`, `max_months` and `max_monthly_tk`);
  - `team` (`aspm` and `members` as `[low, high]`, `industry_member`, `basis`, `min_service_years`, `service_basis`, `other_projects_limit_tk`, `projects_basis`);
  - `evaluation_basis`, `self_score_target`, and `rubric` (each with `id`, `section`, `max` and `name`).
- `proposals`, each with:
  - `id`, `title`, `months` and `objectives`;
  - `work_packages` (`id`, `start`, `end`);
  - `milestones` (`id`, `objective`, `month`, `verification`);
  - `indicators` (`id`, `objective`, `calculation`, `baseline`, `target`, `verification`);
  - `budget` (`total_tk`, and `lines` with `item`, `category` and `tk`);
  - `students` (`level`, `count`, `months`, `monthly_tk`);
  - `team` (`id`, `role`, `industry`; academics also give `other_projects_tk`, and academic SPMs and ASPMs give `service_years`);
  - `research` (`human_data`, `ethics_plan`, `vulnerability_research`, `disclosure_plan`, and `data_plan` with `identifier`, `licence` and `access`);
  - `self_scores` (rubric id → mark).
- `evaluations`: each with `id`, `window3` (true/false) and `aep`. A Window 3 example has three marks plus `panel`. Any other example has two marks, or two marks and a third evaluator's mark.

## Tests
```bash
python3 -m unittest test_proposal_check -v
```

## Container Run (no host Python required)
```bash
docker run --rm -v "$PWD":/lab:ro -w /lab -e PYTHONDONTWRITEBYTECODE=1 python:3.12-slim \
  python3 proposal_check.py proposals_case.json
```
