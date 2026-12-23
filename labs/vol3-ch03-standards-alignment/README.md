# Lab — Volume 3, Chapter 3: Recognising Foreign Security Evidence

## Objective
A country without its own product-certification scheme can still buy on evidence by recognising certificates and test reports issued elsewhere. Recognition has rules:
- **Common Criteria certificates.** Under the Common Criteria Recognition Arrangement (CCRA, 2014), participants recognise certificates authorised by a *certificate-authorising* participant. The Arrangement covers only claims against a collaborative Protection Profile (cPP), or at Evaluation Assurance Level (EAL) 1 or 2 with ALC_FLR (CCRA Article 2 and its scope statement).
- **Test reports.** These are normally trusted when the laboratory is accredited for that standard by an accreditation body that signs the ILAC Mutual Recognition Arrangement for testing (ISO/IEC 17025).

`recognition_check.py` applies those rules to the evidence a supplier offers for each product, and reports which products can be recognised.

| Tag | What it flags |
|---|---|
| `SCHEME` | a Common Criteria certificate from a scheme not on the policy's certificate-authorising list |
| `EXPIRED` | a certificate whose validity ended before the policy date |
| `BEYOND_CCRA` | a certificate at EAL3 or above without a cPP, which is outside CCRA mutual recognition |
| `ACCREDITATION` | a test report from a laboratory whose accreditation body is not on the policy's ILAC MRA testing list |
| `SCOPE` | a test report for a standard outside the laboratory's accredited scope |
| `AGE` | a test report older than the policy allows |
| `NOT_PRODUCT` | an ISO/IEC 27001 certificate, which certifies a management system and not a product |
| `NOT_THIRD_PARTY` | a supplier's self-declaration |

A product is **recognised** when at least one item of its evidence passes every check.

Uses the Python 3 standard library only.

## Data Notice
The schemes (`NORTHLAND-CC`, `EASTMARK-CC`, `SOUTHPORT-CC`), accreditation bodies (`AB-…`), products and dates in `evidence.json` are **fictional**. The 730-day report age limit is a **teaching parameter**, not a rule of any scheme or of Bangladesh.

A real policy would take:
- its scheme list from the CCRA members page (certificate-authorising participants only);
- its accreditation-body list from the ILAC MRA signatory search.

Both lists change, so record the date you read them.

The model is deliberately simple. Real recognition also depends on:
- whether the certified configuration matches what is bought;
- the security target;
- maintenance and assurance-continuity reports;
- CCRA Article 3, which says a participant need not recognise a certificate where doing so would conflict with its national law.

A recognised product is not automatically a secure or suitable one.

## Prerequisites
- Ubuntu 24.04 (WSL2) with Python 3, standard library only (tested with Python 3.12.3); or
- Docker with the `python:3.12-slim` image.

## Usage
```bash
python3 recognition_check.py evidence.json
```

Exit codes:
- `0`: every product recognised;
- `1`: at least one product not recognised (expected for the sample file);
- `2`: invalid input. This includes:
  - bad JSON;
  - a missing or mistyped field;
  - empty text;
  - a date not in `YYYY-MM-DD` form;
  - an unknown evidence kind or certificate basis;
  - an EAL outside 1–7;
  - a report dated after the policy date;
  - a negative age limit;
  - duplicate evidence ids;
  - no evidence.

### File format
- `policy` has:
  - `as_of`;
  - `cc_authorising_schemes`;
  - `ilac_testing_signatories`;
  - `max_report_age_days`.
- `evidence` is a list. Each item has `id`, `product` and `kind`, plus fields that depend on the kind:
  - `cc_certificate`: `scheme`, `basis` (`cpp` or `eal`), `eal` (when the basis is `eal`), `valid_until`;
  - `test_report`: `standard`, `lab_accreditor`, `scope_covers_standard`, `issued`;
  - `isms_certificate` and `self_declaration`: no further fields.

## Tests
```bash
python3 -m unittest test_recognition_check -v
```

## Container Run (no host Python required)
```bash
docker run --rm -v "$PWD":/lab:ro -w /lab -e PYTHONDONTWRITEBYTECODE=1 python:3.12-slim \
  python3 recognition_check.py evidence.json
```
