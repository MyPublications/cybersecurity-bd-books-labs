# Lab — Volume 3, Appendix A: Checking Clauses Before They Are Issued

## Objective
A clause library saves drafting time, but a library is only as safe as the way it is filled. Common faults when a template is copied into a tender or a policy draft:
- a placeholder left in (`[N]`, `TBD`);
- a parameter misspelt, so the real one is never set;
- a number outside sensible or legal limits (for example, a domestic-preference margin above the cap in the Public Procurement Rules 2025);
- a choice the template does not allow;
- a clause the document type needs, but which is missing;
- a clause drafted for a route that does not yet exist.

`clause_check.py` reads a **template library** (`templates.json`) and a **draft document** (`tender.json`). It prints every clause with its values filled in, so holes stay visible as `{name}`, and reports:

| Tag | What it flags |
|---|---|
| `ABSENT` | a template the document's profiles require is not used |
| `REPEATED` | the same template is used twice |
| `NOT-IN-FORCE` | a template marked `proposal` (no route in force was found) is used in a tender |
| `MISSING` | a parameter has no value |
| `EXTRA` | a value is given for a parameter the template does not have (often a typo) |
| `UNFILLED` | a value still holds a drafting placeholder: `[...]`, `{...}`, `TBD` or `XXX` |
| `INVALID` | a value of the wrong kind (text where a whole number is due, a time without a UTC offset) |
| `RANGE` | a number, text or list outside the template's limits |
| `CHOICE` | a value that is not one of the template's choices |
| `ALONE` | an evidence type offered alone where the template forbids it alone (a supplier declaration, at high risk) |
| `ORDER` | two dates or times in the wrong order (for example, a test window that ends before it starts) |

The library holds 15 templates: nine for procurement (`P-…`) and six for policy (`L-…`). Each template lists its **basis**: the citation keys of the sources it rests on, as given in Volume 3 of the book.

## Data Notice
- The tender in `tender.json`, the "Osprey Water Board" and every value in it are **fictional**.
- The templates are the book's **illustrative drafting**, written to show a method. They are not text from any standard tender document of the Bangladesh Public Procurement Authority, or from any law or regulator.
- Limits are of two kinds:
  - **legal caps**, where the book cites a source. The domestic-preference margin is capped at 15% for goods and 7.5% for works under Schedule 2 of the Public Procurement Rules 2025.
  - **sanity bounds**, where the book has no verified figure. Examples: support of 1 to 10 years; incident notice to the buyer within 1 to 168 hours. These are teaching values for the drafter to set, **not** Bangladeshi requirements.
- `P-PILOT` is marked `proposal`: no pre-commercial or pilot-purchase route in force was found.

**This is not legal advice.** Check the current law, rules and standard documents before issuing any clause.

## Prerequisites
- Ubuntu 24.04 (WSL2) with Python 3, standard library only (tested with Python 3.12.3); or
- Docker with the `python:3.12-slim` image.

## Usage
```bash
python3 clause_check.py templates.json tender.json
```

Exit codes:
- `0`: no findings;
- `1`: at least one finding (expected for the sample tender);
- `2`: invalid input in either file. This includes:
  - bad JSON or an unreadable file;
  - **library:**
    - a template id not matching `P-` or `L-` and 2 to 12 capitals;
    - a duplicate id;
    - a status other than `usable` or `proposal`;
    - an empty basis;
    - a parameter of unknown type;
    - an integer rule without whole-number `min` and `max`, or with `min` above `max`;
    - a choice list that is empty;
    - a text that uses an undeclared `{slot}`, or a parameter the text never uses;
    - a bad `after` pair;
    - a profile naming an unknown template;
  - **document:**
    - an empty title, or one longer than 60 characters;
    - a kind other than `tender` or `policy-draft`;
    - an unknown profile;
    - no clauses;
    - a clause naming an unknown template.

### File format
- **Library (`templates.json`):** `templates`, a list in which each entry has:
  - `id`, `title`, `status`, `basis` (citation keys) and `text` (with `{slots}`);
  - `params`: one rule per slot. The `type` is one of `int`, `percent`, `text`, `list`, `enum`, `enum-list`, `time`, `month` or `offset`, with `min`/`max`, `max_by`, `choices` or `alone_forbidden` as needed;
  - optional `after` pairs.

  `profiles` maps a document type to the templates it requires.
- **Document:** `document` (title), `kind`, `profiles`, and `clauses`: a list of `template` and `params`.

## Tests
```bash
python3 -m unittest test_clause_check -v
```

## Container Run (no host Python required)
```bash
docker run --rm -v "$PWD":/lab:ro -w /lab -e PYTHONDONTWRITEBYTECODE=1 python:3.12-slim \
  python3 clause_check.py templates.json tender.json
```
