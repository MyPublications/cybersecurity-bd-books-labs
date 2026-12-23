# Lab — Volume 2, Chapter 3: A Release Security Gate for a CI/CD Pipeline

## Objective
Turn scanner output into a release decision you can audit. `security_gate.py` reads a fictional release candidate of the e-KYC service from Chapter 2 and:

1. computes CVSS v3.1 Base scores from vector strings using the equations (Section 7.1), metric values (Table 16) and Roundup function (Appendix A) of the FIRST *CVSS v3.1 Specification Document, Revision 1*, and maps them to the optional qualitative scale (Table 14);
2. checks each SBOM component against the NTIA minimum data fields (*The Minimum Elements for a Software Bill of Materials*, 12 July 2021) — supplier, component name, version, other unique identifier, dependency relationship — plus SBOM author and timestamp, and lists "known unknowns" (components whose dependencies are not affirmed complete, which NTIA says must be read as incomplete);
3. derives an **indicative** SLSA v1.2 Build level (L0–L3) from three build facts — not a conformance assessment;
4. applies the gate policy in the input file and prints `Gate: PASS` or `Gate: FAIL` with reasons.

Uses the Python 3 standard library only. The scoring was cross-checked against all 2,592 CVSS v3.1 Base vectors with the independent `cvss` Python package (version 3.6): 0 mismatches in score or severity.

### Gate policy (the input's own choices)
FIRST, NTIA, CISA and SLSA do not set release thresholds. The sample policy in `release_candidate.json` is a teaching choice:
- a committed secret blocks, with no exception (the secret must be rotated);
- a CVE listed in the local `kev_catalog` blocks, with no exception, whatever its CVSS score;
- CVSS ≥ `block_cvss_at_or_above` (9.0) blocks unless a named approver granted an exception that has not expired on `as_of`;
- CVSS ≥ `epss_rule_min_cvss` (7.0) **and** EPSS ≥ `block_epss_at_or_above` (0.10) blocks, under the same exception rule;
- other findings ≥ `warn_cvss_at_or_above` warn; the rest are tracked;
- an incomplete SBOM blocks when `require_complete_sbom` is true; an SLSA Build level below `min_slsa_build_level` blocks.

## Data & Privacy Notice
`release_candidate.json` describes a **fictional** release. CVE identifiers use the year 2099 and are synthetic; component names, suppliers and EPSS values are invented. The `kev_catalog` entries follow the field names of CISA's KEV JSON schema (`cveID`, `dateAdded`, `dueDate`) but are not CISA data. The file contains no personal data, real endpoints or credentials.

## Prerequisites
- Ubuntu 24.04 (WSL2) with Python 3 (standard library only; tested with Python 3.12.3), or Docker with the `python:3.12-slim` image.

## Usage
```bash
python3 security_gate.py release_candidate.json
```
Exit code `0` means the gate passed; `1` means it failed (expected for the sample release); `2` means the input file is invalid (bad JSON, missing keys, malformed CVSS vector or date, duplicate finding id, unknown tool, or an exception for a finding that does not exist).

### Input format
- `release` (`name`, `version`), `as_of` (ISO date used to test exception expiry), `policy` (thresholds above).
- `build`: `provenance` (`none`, `unsigned`, `signed`), `hosted_platform`, `isolated_runs`, `signing_key_isolated` (booleans).
- `kev_catalog`: list of `{cveID, dateAdded, dueDate}`.
- `findings`: `id`, `tool` (`sast`, `dast`, `sca`, `secrets`), optional `cve`, `cvss` (a `CVSS:3.1/...` vector, required except for `secrets`), optional `epss` (0–1).
- `exceptions`: `finding`, `expires` (ISO date), `approver`, optional `compensating_control`.
- `sbom`: `author`, `timestamp`, `components` (`supplier`, `name`, `version`, `unique_id`, `depends_on` list, optional `dependencies_complete`).

## Tests
```bash
python3 -m unittest test_security_gate -v
```

## Container Run (no host Python required)
```bash
docker run --rm -v "$PWD":/lab:ro -w /lab -e PYTHONDONTWRITEBYTECODE=1 python:3.12-slim \
  python3 security_gate.py release_candidate.json
```
