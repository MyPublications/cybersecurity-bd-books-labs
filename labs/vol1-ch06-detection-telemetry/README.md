# Lab — Volume 1, Chapter 6: Detection Rule Quality (Precision/Recall/F1) and Telemetry Schema Auditor

## Objective
Evaluate declarative Sigma-inspired detection rules against a labelled JSONL telemetry stream to compute True Positives (TP), False Positives (FP), False Negatives (FN), True Negatives (TN), Precision, Recall, F1-score, and False Positive Rate (FPR), while auditing log completeness against Bangladesh Bank CSF v1.0 Clause 5.1.2.4 required audit fields. Uses Python 3 standard library only.

## Data & Privacy Notice
`sample_telemetry.jsonl` contains **fictional** labelled security events for demonstration. Store real production telemetry and detection test fixtures in restricted security-operations directories.

## Prerequisites
- Ubuntu 24.04 (WSL2) with Python 3 (standard library only; tested with Python 3.12.3).

## Usage
```bash
python3 detection_eval.py rules.json sample_telemetry.jsonl
```

## Tests
```bash
python3 -m unittest test_detection_eval -v
```
