# Lab — Volume 3, Chapter 5: Preference After Assurance

## Objective
The *Bangladesh Cybersecurity Strategy 2021–2025* asked for two things at once: to "promote the use of local ICT security products and services" and to "promote the use of certified ICT security products". A procurement rule that does only the first can shelter weak products. A rule that does only the second can price small local firms out.

`preference_check.py` evaluates a tender for a security product in two stages.

1. **An assurance floor.** Every bidder, local or foreign, faces the same floor. A bid that fails any item is not compared on price at all.

   | Tag | What it flags |
   |---|---|
   | `SBOM` | no software bill of materials |
   | `SUPPORT` | no stated security-update period, or one shorter than the minimum |
   | `VULN-POLICY` | no published vulnerability policy |
   | `TEST` | no independent test report |
   | `TEST-AGE` | a test report older than the age limit on the bid date |
   | `LOG-EXPORT` | no documented log export |
   | `PATCH` | no critical-patch commitment, or one longer than the maximum |

2. **A domestic preference.** It applies only among bids that cleared the floor. A bid is eligible when:
   - it is not from a foreign bidder;
   - its local share (Bangladeshi ownership or joint-venture share) is **at least** the minimum; and
   - its local content is **above** the minimum.

   Bids that are not eligible have the preference margin added to their price before comparison:

   ```
   evaluated = price                     (eligible bid)
   evaluated = price x (1 + margin)      (any other bid), rounded half up
   ```

The report gives:
- the award with the preference (lowest evaluated price);
- the award without it (lowest price);
- the **cost of preference**: the difference between the two winning prices, as an amount and as a percentage of the lowest responsive price.

Ties are broken by the lower actual price, then by bid id.

Uses the Python 3 standard library only.

## Data Notice
The tender, the buyer, the bidders ("Kestrel", "Arden", "Larch", "Osprey", "Quill", "Tamarind") and every price and date in `tender.json` are **fictional**. Prices are in illustrative "price units", not taka.

The rule values are **teaching parameters** set in the JSON file. The shape of the rules echoes Bangladesh's Public Procurement Rules 2025, where:
- domestic preference is capped (not more than 15% of the delivered price for goods);
- goods need more than 30% local value;
- a joint venture needs a Bangladeshi share of 50% or more.

The lab is still **not a legal calculator**. The real rules apply only in the cases and by the methods the Rules set out; they are not written for software or services in these terms; and they change. The assurance-floor items are this book's proposal, not requirements of any Bangladeshi rule.

A bid that clears the floor is not thereby secure. The floor checks that evidence was supplied, not that it is true.

## Prerequisites
- Ubuntu 24.04 (WSL2) with Python 3, standard library only (tested with Python 3.12.3); or
- Docker with the `python:3.12-slim` image.

## Usage
```bash
python3 preference_check.py tender.json
```

Exit codes:
- `0`: every bid cleared the assurance floor;
- `1`: at least one bid failed the floor (expected for the sample file). This includes the case where no bid cleared it, which is reported as "Award: none";
- `2`: invalid input. This includes:
  - bad JSON, or a missing `tender`, `rules` or `bids`;
  - an empty bid list;
  - a missing or duplicate bid id;
  - an unknown `origin`;
  - a non-numeric or out-of-range rule, price, share or content (booleans are not numbers; shares, content and the margin must lie between 0 and 1; prices must be at least 1);
  - a date not in `YYYY-MM-DD` form;
  - a test report dated after the bid date.

### File format
- **`tender`:** `id`, `title`, `bid_date`.
- **`rules`:** `preference_margin`, `local_content_min`, `local_share_min`, `min_support_years`, `max_test_age_days`, `patch_days_max`.
- **Each bid:**
  - `id`, `bidder`;
  - `origin` (`local`, `jv` or `foreign`);
  - `local_share`, `local_content` (fractions from 0 to 1);
  - `price`;
  - `evidence`:
    - `sbom`, `vuln_policy` and `log_export` (each must be `true`);
    - `support_years` and `patch_days` (numbers);
    - `test_report_date` (a date, or empty for none).

  A missing evidence field counts as not supplied.

## Tests
```bash
python3 -m unittest test_preference_check -v
```

## Container Run (no host Python required)
```bash
docker run --rm -v "$PWD":/lab:ro -w /lab -e PYTHONDONTWRITEBYTECODE=1 python:3.12-slim \
  python3 preference_check.py tender.json
```
