# Lab — Volume 2, Chapter 1: Product Readiness and Total Cost of Ownership

## Objective
Work through two questions a Bangladeshi security-product company and its customers both face:

1. **Is "free" cheaper?** Compare the discounted total cost of ownership (TCO) of three ways to acquire the same capability: an imported commercial licence, self-hosted open source, and a local vendor subscription. The script reports each option's licence, staff and other costs, the licence share of TCO, and the staff-cost multiplier at which the open-source option costs as much as the imported licence.
2. **Is the product ready for demanding buyers?** Score a vendor's evidence against the 19 active practices of the NIST Secure Software Development Framework (SSDF) v1.1 (NIST SP 800-218), and check four buyer-side clauses from the Bangladesh Bank Cybersecurity Framework v1.0 (3.1.6.3, 3.1.6.4, 4.1.4.9, 4.1.4.12).

Uses the Python 3 standard library only.

## Data & Privacy Notice
`product_case.json` is entirely **fictional**. "NodiGuard" is an invented product. All money values are **illustrative cost units (CU)**, not Bangladeshi market prices, salaries or quotes; replace them with your own figures before drawing conclusions. No personal data is used.

## Prerequisites
- Ubuntu 24.04 (WSL2) with Python 3 (standard library only; tested with Python 3.12.3), or Docker with the `python:3.12-slim` image.

## Usage
```bash
python3 product_readiness.py product_case.json
```
Exit code `0` means no gaps; `1` means gaps were reported (expected for the sample case); `2` means the case file is invalid.

### Model
- Payments are made at the start of each year `t = 0 .. N-1`, discounted at rate `r`: `TCO = one_time + Σ annual_t / (1 + r)^t`.
- Staff cost = `staff_fte × cost_per_fte` per year.
- Break-even multiplier `m* = (TCO_reference − licence_candidate − other_candidate) / staff_candidate`.
- SSDF evidence scores: `none = 0`, `partial = 0.5`, `documented = 1`; group and overall coverage are means.

## Tests
```bash
python3 -m unittest test_product_readiness -v
```

## Container Run (no host Python required)
```bash
docker run --rm -v "$PWD":/lab:ro -w /lab -e PYTHONDONTWRITEBYTECODE=1 python:3.12-slim \
  python3 product_readiness.py product_case.json
```
