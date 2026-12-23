# Lab — Volume 2, Chapter 8: Checking the Claims in a Detection Paper

## Objective
A paper that reports "98% accuracy" for a Bangla smishing or fake-news detector tells a practitioner very little until four questions are answered. Do the reported figures match the confusion matrix? Was the test set large, clean and split in a way that resembles deployment? How uncertain is the recall? And what share of alerts would be true once the detector meets real traffic, where the harmful class is rare? `detector_claims.py` reads a list of studies and, for each one:

1. recomputes accuracy, precision, recall and false-positive rate (FPR) from the test-set confusion matrix and flags any reported figure that differs by more than the tolerance;
2. flags a test set smaller than the policy minimum;
3. flags test items that also appear in the training data;
4. flags a random split of time-ordered data, which gives no evidence of performance on future messages;
5. gives a Wilson score interval for recall and flags one wider than the policy maximum;
6. estimates the positive predictive value (the share of alerts that are true) at each assumed deployment prevalence and flags any below the policy minimum. With no false positives in the test set it cannot make that estimate, so it reports the upper end of the interval for the false-positive rate instead.

Uses the Python 3 standard library only.

## Data Notice
The four studies in `studies_case.json` are **fictional**. Their confusion matrices, reported figures, duplicate counts and split descriptions were made up to exercise each check, and they do not describe any published paper, dataset, operator or product. The policy values (a tolerance of 0.005, a minimum test set of 300, a maximum recall-interval width of 0.1, a minimum positive predictive value of 50%, and deployment prevalences of 10% and 1%) are **teaching parameters**, not a standard. Choose your own from the deployment you have in mind: the prevalence of smishing in a bank's inbound SMS is an empirical question that this lab does not answer.

The positive predictive value assumes that the recall and false-positive rate measured on the test set carry over unchanged to deployment traffic. That is the assumption a temporal or by-source split is meant to test, and it often fails.

## Prerequisites
- Ubuntu 24.04 (WSL2) with Python 3 (standard library only; tested with Python 3.12.3), or Docker with the `python:3.12-slim` image.

## Usage
```bash
python3 detector_claims.py studies_case.json
```
Exit code `0` means no findings; `1` means at least one finding (expected for the sample file); `2` means invalid input. Invalid input includes bad JSON, a missing or mistyped field, a negative count, a matrix without both classes, a reported figure outside 0–1, an unknown split, a negative duplicate count, a policy share not strictly between 0 and 1, a non-positive `min_test_size` or `z`, an empty or out-of-range prevalence list, or no studies.

### File format
- `policy`: `tolerance`, `min_test_size`, `min_ppv`, `max_ci_width` and `z` (1.96 for a 95% interval).
- `deployment_prevalence`: a list of shares strictly between 0 and 1.
- `studies`: per study, `id`, `title`, `matrix` (`tp`, `fp`, `fn`, `tn` as integers), `reported` (`accuracy`, `precision`, `recall`), `split` (`random`, `temporal` or `by_source`), `time_ordered` (true or false) and `test_duplicates`.

## Tests
```bash
python3 -m unittest test_detector_claims -v
```

## Container Run (no host Python required)
```bash
docker run --rm -v "$PWD":/lab:ro -w /lab -e PYTHONDONTWRITEBYTECODE=1 python:3.12-slim \
  python3 detector_claims.py studies_case.json
```
