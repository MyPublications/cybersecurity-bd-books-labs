# Lab — Volume 1, Chapter 3: Read-Only Linux Baseline Hygiene Auditor

## Objective
Run a non-destructive, read-only local baseline hygiene audit on a Linux host and compute the weighted baseline compliance score ($S_{\text{baseline}}$) using only the Python standard library.

Controls checked:
- **HYG-01:** SSH hardening (`PermitRootLogin`, `PasswordAuthentication`) — Bangladesh Bank CSF v1.0 Clause 4.1.3.13 & BGD e-GOV CIRT Dec 2026 advisory.
- **HYG-02:** No unencrypted Telnet listener (`TCP/23`) — Bangladesh Bank CSF v1.0 Clause 4.1.3.13.
- **HYG-03:** Clock synchronization (`NTP`) — Bangladesh Bank CSF v1.0 Clause 3.1.9.6.
- **HYG-04:** `~/.ssh` and `authorized_keys` permissions — BGD e-GOV CIRT Dec 2026 advisory.
- **HYG-05:** Automated security updates (`unattended-upgrades`) — NIST SP 1300 `PR.PS-02` & Bangladesh Bank CSF v1.0 Clause 4.1.4.12.

## Authorization & Safety Notice
This script is **read-only** and makes no changes to the host. Run it only on systems you own or are authorized to audit.

## Prerequisites
- Ubuntu 24.04 (WSL2) with Python 3 (standard library only; tested with Python 3.12.3; no `sudo` required).

## Usage
```bash
python3 baseline_audit.py
```

## Tests
`test_baseline_audit.py` exercises each check with substituted inputs (temporary config files, simulated `/proc/net/tcp` rows, a replaced `timedatectl` call). It never reads or changes the host's real configuration.

```bash
python3 -m unittest test_baseline_audit -v
```
