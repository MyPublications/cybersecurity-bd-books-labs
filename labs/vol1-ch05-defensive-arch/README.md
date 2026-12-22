# Lab — Volume 1, Chapter 5: Firewall Policy, Segmentation, and TLS Compliance Auditor

## Objective
Audit a declarative JSON zone-based firewall policy against NIST SP 800-41 Rev. 1 (deny-by-default), NIST SP 800-52 Rev. 2 (TLS >= 1.2), Bangladesh Bank CSF v1.0 Clause 6.1.3.13 (DMZ separation, business justification, quarterly rule review), and BGD e-GOV CIRT December 2026 guidance (isolating administrative and database interfaces to trusted management networks), and compute the Zone Exposure Ratio ($R_{\text{seg}}$). Uses Python 3 standard library only.

## Data & Privacy Notice
`sample_firewall_policy.json` contains a **fictional** enterprise/bank network rule set for demonstration. Treat real institutional firewall policies as restricted security configuration data.

## Prerequisites
- Ubuntu 24.04 (WSL2) with Python 3 (standard library only; tested with Python 3.12.3).

## Usage
```bash
python3 firewall_policy_audit.py sample_firewall_policy.json
```

## Tests
```bash
python3 -m unittest test_firewall_policy_audit -v
```
