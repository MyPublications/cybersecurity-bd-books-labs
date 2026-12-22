# Cybersecurity in Bangladesh — Companion Code & Hands-On Labs

Official companion code repository for the 3-volume technical and policy book series:

> ***Cybersecurity in Bangladesh: From Practice and Engineering to Knowledge and Policy for National Development***

This repository contains the reproducible, zero-dependency hands-on labs, sample datasets, audit scripts, and `unittest` suites referenced throughout the series.

---

## Authorized & Educational Use Only

All scripts, configurations, and sample datasets in this repository are provided strictly for **educational, defensive, and authorized security-assessment purposes**:

- Run network or hygiene audit scripts (such as `check_hygiene.sh`) **only** against domains and systems you own or have explicit written authorization to assess, or against documentation domains such as `example.com`.
- All included JSON/JSONL datasets and forensic artifacts are **fictional/synthetic** fixtures created for demonstration.

---

## Prerequisites

- **OS:** Ubuntu 22.04 / 24.04 (native Linux or Windows WSL2), or macOS with standard Unix tools.
- **Python:** Python 3.10+ (tested on Python 3.12). All Python labs use the **Python 3 standard library only** — no `pip install` or virtual environment is required.
- **Shell lab (`vol1-ch01`):** `dnsutils` (`dig`), `openssl`, and `curl`.

---

## Quickstart

Clone the repository and run every `unittest` suite across all labs:

```bash
git clone https://github.com/MyPublications/cybersecurity-bd-books-labs.git
cd cybersecurity-bd-books-labs

# Run all lab unit tests
for d in labs/vol*; do
  if ls "$d"/test_*.py >/dev/null 2>&1; then
    echo "=== Testing $d ==="
    (cd "$d" && python3 -m unittest discover -p "test_*.py" -v) || exit 1
  fi
done
```

---

## Volume 1: Practice & Operations — Lab Index

Each lab directory includes its own `README.md` with objectives, prerequisites, exact usage commands, and test instructions.

| Chapter / Appendix | Lab Directory | Description | Quick Run (from inside the lab directory) | Unit Tests |
|---|---|---|---|---|
| **Ch. 1** | [`labs/vol1-ch01-bd-threat-landscape`](./labs/vol1-ch01-bd-threat-landscape/README.md) | Passive domain hygiene audit (SPF, DMARC, TLS, HTTP headers) | `chmod +x check_hygiene.sh && ./check_hygiene.sh example.com` | — |
| **Ch. 2** | [`labs/vol1-ch02-awareness-outreach`](./labs/vol1-ch02-awareness-outreach/README.md) | NIST Phish Scale template calibration on Bangladesh scenarios | `python3 phish_scale_scorer.py bd_scenarios.json` | — |
| **Ch. 3** | [`labs/vol1-ch03-sector-baselines`](./labs/vol1-ch03-sector-baselines/README.md) | Read-only Linux baseline hygiene auditor | `python3 baseline_audit.py` | `python3 -m unittest test_baseline_audit -v` |
| **Ch. 4** | [`labs/vol1-ch04-soc-csirt-ops`](./labs/vol1-ch04-soc-csirt-ops/README.md) | SOC MTTD/MTTR KPIs, 72-hour SLA, and 24/7 staffing floor | `python3 soc_triage_sla.py sample_incidents.json` | `python3 -m unittest test_soc_triage_sla -v` |
| **Ch. 5** | [`labs/vol1-ch05-defensive-arch`](./labs/vol1-ch05-defensive-arch/README.md) | Firewall policy, segmentation, and TLS compliance auditor | `python3 firewall_policy_audit.py sample_firewall_policy.json` | `python3 -m unittest test_firewall_policy_audit -v` |
| **Ch. 6** | [`labs/vol1-ch06-detection-telemetry`](./labs/vol1-ch06-detection-telemetry/README.md) | Detection rule quality (Precision/Recall/F1) & telemetry schema auditor | `python3 detection_eval.py rules.json sample_telemetry.jsonl` | `python3 -m unittest test_detection_eval -v` |
| **Ch. 7** | [`labs/vol1-ch07-ir-digital-forensics`](./labs/vol1-ch07-ir-digital-forensics/README.md) | Evidence integrity (SHA-256), chain of custody, and volatile collection order | `python3 evidence_integrity.py case_file.json` | `python3 -m unittest test_evidence_integrity -v` |
| **App. A** | [`labs/vol1-app-a-sector-checklists`](./labs/vol1-app-a-sector-checklists/README.md) | Sector checklist verifier & self-assessment scorer | `python3 checklist_verifier.py sector_checklists.json ../../references.bib` | `python3 -m unittest test_checklist_verifier -v` |
| **App. B** | [`labs/vol1-app-b-ir-playbooks`](./labs/vol1-app-b-ir-playbooks/README.md) | IR playbook linter & regulatory notification-deadline calculator | `python3 playbook_lint.py playbooks.json sample_incidents.json ../../references.bib` | `python3 -m unittest test_playbook_lint -v` |
| **App. C** | [`labs/vol1-app-c-practitioner-tools-certs`](./labs/vol1-app-c-practitioner-tools-certs/README.md) | Practitioner tool matrix & certification roadmap verifier | `python3 roadmap_matrix.py tools.json certs.json ../../references.bib 2026-12-22` | `python3 -m unittest test_roadmap_matrix -v` |

---

## Upcoming Volumes

- **Volume 2 (Engineering, Product & Knowledge):** Labs will be published here as Volume 2 chapters are finalized.
- **Volume 3 (Policy, Governance & Strategy):** Verification scripts and rubric auditors will be published here as Volume 3 chapters are finalized.

---

## License

- **Code & Lab Artifacts:** Licensed under the [MIT License](./LICENSE).
- **Book Text:** The accompanying book series manuscript and figures remain under the copyright of the author/publisher and are not covered by the MIT License.
