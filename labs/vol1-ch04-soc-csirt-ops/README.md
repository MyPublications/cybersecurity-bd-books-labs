# Lab — Volume 1, Chapter 4: SOC MTTD/MTTR KPIs, 72-Hour SLA, and 24/7 Staffing Floor

## Objective
Compute Mean Time to Detect (MTTD), Mean Time to Contain (MTTR), Bangladesh Bank CSF v1.0 Clause 8.1.2.1 72-hour critical-incident reporting compliance (measured from time of occurrence), and the minimum FTE floor for continuous 24/7 shift coverage using only the Python standard library.

## Data & Privacy Notice
`sample_incidents.json` contains **fictional** incident timelines for demonstration. When running against real institutional incident logs, store inputs and outputs in restricted security-operations directories.

## Prerequisites
- Ubuntu 24.04 (WSL2) with Python 3 (standard library only; tested with Python 3.12.3).

## Usage
```bash
python3 soc_triage_sla.py sample_incidents.json
```

## Tests
```bash
python3 -m unittest test_soc_triage_sla -v
```
