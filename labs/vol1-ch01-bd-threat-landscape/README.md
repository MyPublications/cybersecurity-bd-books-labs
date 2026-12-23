# Lab — Volume 1, Chapter 1: Passive Domain Hygiene Audit

## Objective
Run a non-intrusive, passive external hygiene audit (SPF, DMARC, TLS certificate validity, and core HTTP security headers) against an authorized domain using zero-cost Linux CLI tools.

This lab directly supports:
- **Bangladesh Bank Cybersecurity Framework v1.0 (2026)**, Clauses 4.1.3.19–4.1.3.20 (DNS protection and SPF/DKIM/DMARC enforcement).
- Closing the empirical DMARC enforcement gap documented in Bangladesh's 2026 threat landscape.

## Legal & Authorization Notice
Run `check_hygiene.sh` **only** against domains your organization owns or has written authorization to assess, or against the IANA documentation domain `example.com`. Do not run active port scans (`nmap`) without written scope approval.

## Prerequisites (Ubuntu 22.04 / 24.04 or WSL2)
```bash
sudo apt update && sudo apt install -y dnsutils openssl curl
```

## Usage
```bash
chmod +x check_hygiene.sh
./check_hygiene.sh example.com
```

## Tests
There is no automated test suite: the script queries live DNS, TLS and HTTP for the domain you name, so its output depends on that domain. Check it by hand against `example.com`: it should print the four numbered sections ([1] SPF, [2] DMARC, [3] TLS certificate, [4] security headers), each with the record found or a `MISSING` or `NO ...` line.
