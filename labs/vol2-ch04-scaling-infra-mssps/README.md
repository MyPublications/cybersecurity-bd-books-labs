# Lab — Volume 2, Chapter 4: Sourcing 24/7 Monitoring, Log Retention and Forensics for a Consortium

## Objective
Put numbers on three decisions Volume 1 left open for small institutions. `soc_sourcing.py` reads a case file describing five fictional small finance companies and compares, per member and per year:

1. **24/7 monitoring:** an in-house SOC, a managed security services provider (MSSP), and a SOC shared by the consortium, with the shared cost split by endpoints or equally. Shift staffing uses the 24/7 FTE floor from Volume 1, Chapter 4: `ceil(168 × seats / (hours_per_week × (1 − leave_fraction)))`.
2. **Log retention:** a tiered policy (hot days + compressed cold days) against keeping every day in hot storage, and whether each member's policy meets the required retention. The tiering idea follows NIST SP 800-92's log archival and the active/cold storage split in U.S. OMB memorandum M-21-31; the 730-day requirement in the sample case mirrors Bangladesh Bank's cloud guideline clause 4.6.3 for CSP-held logs.
3. **Forensics:** an in-house examiner against an external DFIR retainer, with the break-even number of incidents per year: `(in_house − retainer_fee) / cost_per_incident_external`.

It reports a finding when a member's retention falls short, or when a sourced option keeps no internal staff to oversee the provider. Uses the Python 3 standard library only.

## Data & Cost Notice
`consortium_case.json` describes **fictional** institutions. Every cost is in **illustrative cost units (CU)**, not Bangladeshi taka: this book's sources contain no verified local salary bands, MSSP prices, storage prices or DFIR retainer rates. Replace the inputs with real quotes before using the model for a decision. The file contains no personal data.

## Prerequisites
- Ubuntu 24.04 (WSL2) with Python 3 (standard library only; tested with Python 3.12.3), or Docker with the `python:3.12-slim` image.

## Usage
```bash
python3 soc_sourcing.py consortium_case.json
```
Exit code `0` means no findings; `1` means findings were reported (expected for the sample case, where FinCo-E keeps logs for 365 of the required 730 days); `2` means the case file is invalid (bad JSON, a missing key, a non-numeric or out-of-range value, duplicate member names, fewer than two members, or an unknown split rule).

### Case format
- `cost_per_fte` (CU per FTE-year); `staffing`: `hours_per_week`, `leave_fraction`.
- `members`: `name`, `endpoints`, `log_gb_per_day`, `expected_incidents_per_year`, optional `log_policy_override`.
- `options.in_house`: `seats`, `lead_fte`, `tooling_per_member`; `options.mssp`: `fee_per_endpoint` (per year), `onboarding`, `contract_years`, `liaison_fte`; `options.shared_soc`: `seats`, `lead_fte`, `tooling`, `liaison_fte_per_member`, `split` (`endpoints` or `equal`).
- `log_policy`: `required_days`, `hot_days`, `cold_days`, `cold_compression_ratio`, `hot_price_per_gb_month`, `cold_price_per_gb_month`.
- `dfir`: `examiner_fte`, `lab_tooling`, `retainer_fee`, `cost_per_incident_external`.

## Tests
```bash
python3 -m unittest test_soc_sourcing -v
```

## Container Run (no host Python required)
```bash
docker run --rm -v "$PWD":/lab:ro -w /lab -e PYTHONDONTWRITEBYTECODE=1 python:3.12-slim \
  python3 soc_sourcing.py consortium_case.json
```
