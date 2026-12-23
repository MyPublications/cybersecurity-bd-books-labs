# Lab — Volume 3, Chapter 2: Checking Test Actions Against a Written Authorisation

## Objective
Bangladesh's Cyber Security Act 2026 defines unlawful access as access without the permission of a person or authority, **or in breach of the conditions of such permission** (section 2(ফ), the authors' translation of the Bangla text). For a penetration tester, a university security clinic or a bug-bounty researcher, the written authorisation and its conditions therefore matter as much as the permission itself.

`scope_check.py` reads one written test authorisation and a log of test actions. It reports where the work stepped outside the written conditions:

| Tag | What it flags |
|---|---|
| `AUTH` | a listed target that is not inside an asset the signatory controls (its owner's permission is needed) |
| `TIME` | an action outside the authorised window (each timestamp is also shown in the window's own UTC offset) |
| `TARGET` | a target not listed in the authorisation |
| `EXCLUDED` | a target the authorisation explicitly excludes |
| `OWNER` | a listed target that the signatory does not control |
| `PROHIBITED` | a technique the authorisation prohibits |
| `TECHNIQUE` | a technique not listed as allowed |
| `DATA` | more records viewed than allowed, or personal data retained when the authorisation forbids it |

Uses the Python 3 standard library only (`ipaddress`, `datetime`, `json`).

## Legal and Data Notice
The authorisation, client, addresses and actions in `engagement.json` are **fictional**:
- the addresses come from the documentation ranges 203.0.113.0/24 and 198.51.100.0/24;
- the host names use the reserved `.test` domain.

Do not point any tool at real systems because of this file.

The script compares a log with a document. It **cannot** decide:
- whether the signatory had authority to permit the test;
- whether the permission was valid;
- whether a test was lawful under the Cyber Security Act 2026 or any other law;
- whether a third party (a hosting provider, a cloud platform or a customer) also had to consent.

A clean run means only that the log matches the written conditions. It is not legal advice and gives no safe harbour.

## Prerequisites
- Ubuntu 24.04 (WSL2) with Python 3, standard library only (tested with Python 3.12.3); or
- Docker with the `python:3.12-slim` image.

## Usage
```bash
python3 scope_check.py engagement.json
```

Exit codes:
- `0`: no findings;
- `1`: at least one finding (expected for the sample file);
- `2`: invalid input. This includes:
  - bad JSON;
  - a missing or mistyped field;
  - empty text;
  - a timestamp without a UTC offset;
  - a window that does not end after it starts;
  - an invalid address, or a network with host bits set;
  - a technique that is both allowed and prohibited;
  - a negative record count;
  - duplicate action ids;
  - no targets or no actions.

### File format
- `authorisation` has:
  - `id`, `client`, `signatory_role`;
  - `signatory_controls`, `targets` and `excluded`: lists of IPv4/IPv6 addresses, CIDR networks or exact host names;
  - `window` with `start` and `end`: ISO 8601 with UTC offset; both ends inclusive;
  - `allowed_techniques` and `prohibited_techniques`;
  - `data_rules` with `max_records_viewed` and `may_retain_personal_data`.
- `actions` is a list. Each action has `id`, `time`, `target`, `technique`, `records_viewed` and `personal_data_retained`.

Matching rules:
- Host names and techniques are compared without regard to case.
- Host names must match exactly; there are no wildcards.
- An exclusion overrides a listed target.

## Tests
```bash
python3 -m unittest test_scope_check -v
```

## Container Run (no host Python required)
```bash
docker run --rm -v "$PWD":/lab:ro -w /lab -e PYTHONDONTWRITEBYTECODE=1 python:3.12-slim \
  python3 scope_check.py engagement.json
```
