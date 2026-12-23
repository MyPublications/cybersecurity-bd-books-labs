# Lab — Volume 1, Appendix B: Playbook Linter and Notification-Deadline Calculator

## Objective
Keep incident response playbooks honest and executable:

1. **Lint** every playbook in `playbooks.json`: all nine required phases present and in order, an owner and a `references.bib` source key on every step, and **evidence preservation before eradication**.
2. **Calculate notification deadlines** for sample incidents across every applicable regime — Bangladesh Bank's 72 hours from occurrence (CSF Clause 8.1.2.1), BGD e-GOV CIRT's 6 hours from noticing for government entities (Guidelines §15.2), and the PDPA s.20(1) notice whose timing is set by regulations.

Uses the Python 3 standard library only.

## Files
- `playbooks.json` — four playbooks (web shell/server compromise, ransomware, cloud identity attack, holiday-period phishing) and three notification regimes.
- `sample_incidents.json` — two **fictional** incidents (teaching data only). Timestamps use the Bangladesh Standard Time offset `+06:00`.
- `playbook_lint.py` — the linter and calculator.
- `test_playbook_lint.py` — unit tests.

## Data Notice
`sample_incidents.json` holds two fictional incidents. Each playbook step and notification regime cites a source key in `references.bib`; check the current text of each source before relying on a deadline. The linter reads only local files and contacts no system.

## Prerequisites
- Python 3, standard library only (tested with Python 3.12).
- The book's `references.bib` two directories above this folder (`../../references.bib`). The companion repository has the same layout, with a copy of `references.bib` at its root, so the commands below work from a clone of either repository.

## Usage
```bash
python3 playbook_lint.py playbooks.json sample_incidents.json ../../references.bib
```
Exit code `0` means no findings; exit code `1` means lint findings.

## Tests
```bash
python3 -m unittest test_playbook_lint -v
```

## Container Run (no host Python required)
```bash
docker run --rm -v "$PWD/../..":/book:ro -w /book/labs/vol1-app-b-ir-playbooks \
  -e PYTHONDONTWRITEBYTECODE=1 python:3.12-slim \
  python3 playbook_lint.py playbooks.json sample_incidents.json ../../references.bib
```
