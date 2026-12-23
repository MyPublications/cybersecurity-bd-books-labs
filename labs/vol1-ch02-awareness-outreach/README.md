# Lab — Volume 1, Chapter 2: NIST Phish Scale Template Calibration

## Objective
Score and calibrate simulated phishing-awareness templates before launching an internal exercise, implementing **NIST Technical Note 2276** (*NIST Phish Scale User Guide*, Tables 3–7 and Equation 1) with zero external dependencies.

## Ethics & Authorization Notice
Use this scorer only for **authorised, non-punitive** awareness training and post-exercise calibration. Never launch live phishing simulations without written leadership approval, defined scope, and a clear reporting channel for employees.

## Prerequisites
- Ubuntu 24.04 (WSL2) with Python 3 (standard library only; no `pip` installs needed). Tested with Python 3.12.3.

## Usage
```bash
python3 phish_scale_scorer.py bd_scenarios.json
```

## Tests
There is no automated test suite. Check the scorer by hand: run the usage command, confirm that it exits with code 0 and rates all three scenarios in `bd_scenarios.json`, and compare the ratings with Lab 2.1 in Volume 1, Chapter 2 ("Very difficult", "Moderately difficult" and "Least difficult").
