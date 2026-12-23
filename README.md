# Cybersecurity in Bangladesh — Companion Code & Hands-On Labs

Official companion code repository for the 3-volume technical and policy book series:

> ***Cybersecurity in Bangladesh: From Practice and Engineering to Knowledge and Policy for National Development***

This repository contains the reproducible, zero-dependency hands-on labs, sample datasets, audit scripts, and `unittest` suites referenced throughout the series.

---

## Authorized & Educational Use Only

All scripts, configurations, and sample datasets in this repository are provided strictly for **educational, defensive, and authorized security-assessment purposes**:

- Run network or hygiene audit scripts (such as `check_hygiene.sh`) **only** against domains and systems you own or have explicit written authorization to assess, or against documentation domains such as `example.com`.
- Sample datasets and forensic artifacts are **fictional or synthetic** fixtures, or summarise published sources that the lab's `README.md` names. None contains real personal data.

---

## Prerequisites

- **OS:** Ubuntu 22.04 / 24.04 (native Linux or Windows WSL2), or macOS with standard Unix tools.
- **Python:** Python 3.11+ (all suites pass on Python 3.11 and 3.12; two Volume 3 labs need 3.11 or later to parse UTC times ending in `Z`). All Python labs use the **Python 3 standard library only** — no `pip install` or virtual environment is required.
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

## Lab Index

All 33 labs of the three volumes: Volume 1 (Practice & Operations), Volume 2 (Engineering, Product & Knowledge) and Volume 3 (Policy, Governance & Strategy). Each lab directory includes its own `README.md` with objectives, a data notice, prerequisites, exact usage commands, and test instructions. The three Volume 1 appendix labs read `references.bib` from the repository root, so run them from a full clone.

| Volume | Chapter | Lab Directory | Description | Quick Run Command (from inside the lab directory) | Unit Tests |
|---|---|---|---|---|---|
| 1 | **Ch. 1** | [`labs/vol1-ch01-bd-threat-landscape`](./labs/vol1-ch01-bd-threat-landscape/README.md) | Passive domain hygiene audit (SPF, DMARC, TLS, HTTP headers) | `chmod +x check_hygiene.sh && ./check_hygiene.sh example.com` | — |
| 1 | **Ch. 2** | [`labs/vol1-ch02-awareness-outreach`](./labs/vol1-ch02-awareness-outreach/README.md) | NIST Phish Scale template calibration on Bangladesh scenarios | `python3 phish_scale_scorer.py bd_scenarios.json` | — |
| 1 | **Ch. 3** | [`labs/vol1-ch03-sector-baselines`](./labs/vol1-ch03-sector-baselines/README.md) | Read-only Linux baseline hygiene auditor | `python3 baseline_audit.py` | `python3 -m unittest test_baseline_audit -v` |
| 1 | **Ch. 4** | [`labs/vol1-ch04-soc-csirt-ops`](./labs/vol1-ch04-soc-csirt-ops/README.md) | SOC MTTD/MTTR KPIs, 72-hour SLA, and 24/7 staffing floor | `python3 soc_triage_sla.py sample_incidents.json` | `python3 -m unittest test_soc_triage_sla -v` |
| 1 | **Ch. 5** | [`labs/vol1-ch05-defensive-arch`](./labs/vol1-ch05-defensive-arch/README.md) | Firewall policy, segmentation, and TLS compliance auditor | `python3 firewall_policy_audit.py sample_firewall_policy.json` | `python3 -m unittest test_firewall_policy_audit -v` |
| 1 | **Ch. 6** | [`labs/vol1-ch06-detection-telemetry`](./labs/vol1-ch06-detection-telemetry/README.md) | Detection rule quality (Precision/Recall/F1) & telemetry schema auditor | `python3 detection_eval.py rules.json sample_telemetry.jsonl` | `python3 -m unittest test_detection_eval -v` |
| 1 | **Ch. 7** | [`labs/vol1-ch07-ir-digital-forensics`](./labs/vol1-ch07-ir-digital-forensics/README.md) | Evidence integrity (SHA-256), chain of custody, and volatile collection order | `python3 evidence_integrity.py case_file.json` | `python3 -m unittest test_evidence_integrity -v` |
| 1 | **App. A** | [`labs/vol1-app-a-sector-checklists`](./labs/vol1-app-a-sector-checklists/README.md) | Sector checklist verifier & self-assessment scorer | `python3 checklist_verifier.py sector_checklists.json ../../references.bib` | `python3 -m unittest test_checklist_verifier -v` |
| 1 | **App. B** | [`labs/vol1-app-b-ir-playbooks`](./labs/vol1-app-b-ir-playbooks/README.md) | IR playbook linter & regulatory notification-deadline calculator | `python3 playbook_lint.py playbooks.json sample_incidents.json ../../references.bib` | `python3 -m unittest test_playbook_lint -v` |
| 1 | **App. C** | [`labs/vol1-app-c-practitioner-tools-certs`](./labs/vol1-app-c-practitioner-tools-certs/README.md) | Practitioner tool matrix & certification roadmap verifier | `python3 roadmap_matrix.py tools.json certs.json ../../references.bib 2026-12-22` | `python3 -m unittest test_roadmap_matrix -v` |
| 2 | **Ch. 1** | [`labs/vol2-ch01-local-product-landscape`](./labs/vol2-ch01-local-product-landscape/README.md) | Product Readiness and Total Cost of Ownership | `python3 product_readiness.py product_case.json` | `python3 -m unittest test_product_readiness -v` |
| 2 | **Ch. 2** | [`labs/vol2-ch02-threat-modeling-design`](./labs/vol2-ch02-threat-modeling-design/README.md) | STRIDE-per-Element Threat Model for Mobile e-KYC Onboarding | `python3 threat_model.py ekyc_dfd.json` | `python3 -m unittest test_threat_model -v` |
| 2 | **Ch. 3** | [`labs/vol2-ch03-devsecops-testing`](./labs/vol2-ch03-devsecops-testing/README.md) | A Release Security Gate for a CI/CD Pipeline | `python3 security_gate.py release_candidate.json` | `python3 -m unittest test_security_gate -v` |
| 2 | **Ch. 4** | [`labs/vol2-ch04-scaling-infra-mssps`](./labs/vol2-ch04-scaling-infra-mssps/README.md) | Sourcing 24/7 Monitoring, Log Retention and Forensics for a Consortium | `python3 soc_sourcing.py consortium_case.json` | `python3 -m unittest test_soc_sourcing -v` |
| 2 | **Ch. 5** | [`labs/vol2-ch05-school-to-phd-curricula`](./labs/vol2-ch05-school-to-phd-curricula/README.md) | Auditing a Degree Programme Against CSEC2017, CyBOK and the NICE Framework | `python3 curriculum_coverage.py programme_case.json` | `python3 -m unittest test_curriculum_coverage -v` |
| 2 | **Ch. 6** | [`labs/vol2-ch06-industry-academia`](./labs/vol2-ch06-industry-academia/README.md) | A Readiness Gate for University Cybersecurity-Clinic Engagements | `python3 clinic_engagements.py clinic_plan.json` | `python3 -m unittest test_clinic_engagements -v` |
| 2 | **Ch. 7** | [`labs/vol2-ch07-global-cert-tracks`](./labs/vol2-ch07-global-cert-tracks/README.md) | A Certification Currency and Pathway Planner | `python3 cert_pathways.py people_case.json` | `python3 -m unittest test_cert_pathways -v` |
| 2 | **Ch. 8** | [`labs/vol2-ch08-research-trends-bd`](./labs/vol2-ch08-research-trends-bd/README.md) | Checking the Claims in a Detection Paper | `python3 detector_claims.py studies_case.json` | `python3 -m unittest test_detector_claims -v` |
| 2 | **Ch. 9** | [`labs/vol2-ch09-national-rd-roadmap`](./labs/vol2-ch09-national-rd-roadmap/README.md) | Checking a National R&D Funding Round | `python3 rd_portfolio.py round_case.json` | `python3 -m unittest test_rd_portfolio -v` |
| 2 | **App. A** | [`labs/vol2-app-a-course-syllabi`](./labs/vol2-app-a-course-syllabi/README.md) | Checking a Syllabus Before It Is Taught | `python3 syllabus_check.py syllabi_case.json` | `python3 -m unittest test_syllabus_check -v` |
| 2 | **App. B** | [`labs/vol2-app-b-devsecops-eval-matrix`](./labs/vol2-app-b-devsecops-eval-matrix/README.md) | Choosing Security Tools with Gates, Weights and a Sensitivity Check | `python3 tool_matrix.py matrix_case.json` | `python3 -m unittest test_tool_matrix -v` |
| 2 | **App. C** | [`labs/vol2-app-c-grant-writing-primer`](./labs/vol2-app-c-grant-writing-primer/README.md) | Checking a Research Proposal Before Submission | `python3 proposal_check.py proposals_case.json` | `python3 -m unittest test_proposal_check -v` |
| 3 | **Ch. 1** | [`labs/vol3-ch01-policy-principles-rights`](./labs/vol3-ch01-policy-principles-rights/README.md) | Screening Draft Provisions That Restrict Expression | `python3 restriction_screen.py draft_rules.json` | `python3 -m unittest test_restriction_screen -v` |
| 3 | **Ch. 2** | [`labs/vol3-ch02-legal-regulatory-inst`](./labs/vol3-ch02-legal-regulatory-inst/README.md) | Checking Test Actions Against a Written Authorisation | `python3 scope_check.py engagement.json` | `python3 -m unittest test_scope_check -v` |
| 3 | **Ch. 3** | [`labs/vol3-ch03-standards-alignment`](./labs/vol3-ch03-standards-alignment/README.md) | Recognising Foreign Security Evidence | `python3 recognition_check.py evidence.json` | `python3 -m unittest test_recognition_check -v` |
| 3 | **Ch. 4** | [`labs/vol3-ch04-national-strategy-kpis`](./labs/vol3-ch04-national-strategy-kpis/README.md) | Checking a Strategy's Indicators | `python3 kpi_check.py indicators.json` | `python3 -m unittest test_kpi_check -v` |
| 3 | **Ch. 5** | [`labs/vol3-ch05-procurement-local-industry`](./labs/vol3-ch05-procurement-local-industry/README.md) | Preference After Assurance | `python3 preference_check.py tender.json` | `python3 -m unittest test_preference_check -v` |
| 3 | **Ch. 6** | [`labs/vol3-ch06-national-campaigns`](./labs/vol3-ch06-national-campaigns/README.md) | Outputs, Outcomes and Safe Publication | `python3 campaign_check.py campaign.json` | `python3 -m unittest test_campaign_check -v` |
| 3 | **Ch. 7** | [`labs/vol3-ch07-comparative-case-studies`](./labs/vol3-ch07-comparative-case-studies/README.md) | One Incident, Many Clocks | `python3 clock_check.py incident.json` | `python3 -m unittest test_clock_check -v` |
| 3 | **Ch. 8** | [`labs/vol3-ch08-implementation-roadmaps`](./labs/vol3-ch08-implementation-roadmaps/README.md) | Does the Roadmap Hold Together? | `python3 roadmap_check.py roadmap.json` | `python3 -m unittest test_roadmap_check -v` |
| 3 | **App. A** | [`labs/vol3-app-a-policy-procurement-templates`](./labs/vol3-app-a-policy-procurement-templates/README.md) | Checking Clauses Before They Are Issued | `python3 clause_check.py templates.json tender.json` | `python3 -m unittest test_clause_check -v` |
| 3 | **App. B** | [`labs/vol3-app-b-stakeholder-directory`](./labs/vol3-app-b-stakeholder-directory/README.md) | Checking a Stakeholder Directory Before It Is Published | `python3 directory_check.py directory.json` | `python3 -m unittest test_directory_check -v` |
| 3 | **App. C** | [`labs/vol3-app-c-series-glossary`](./labs/vol3-app-c-series-glossary/README.md) | Checking a Glossary Before It Is Published | `python3 glossary_check.py glossary.json` | `python3 -m unittest test_glossary_check -v` |

---

## License

- **Code & Lab Artifacts:** Licensed under the [MIT License](./LICENSE).
- **Book Text:** The accompanying book series manuscript and figures remain under the copyright of the author/publisher and are not covered by the MIT License.
