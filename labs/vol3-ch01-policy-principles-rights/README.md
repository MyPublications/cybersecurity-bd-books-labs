# Lab — Volume 3, Chapter 1: Screening Draft Provisions That Restrict Expression

## Objective
Cyber laws often carry content powers and speech offences alongside their security provisions. Under article 19(3) of the International Covenant on Civil and Political Rights (ICCPR), a restriction on expression must be provided by law, must pursue one of the listed aims, and must be necessary and proportionate. `restriction_screen.py` reads a structured description of a draft instrument and runs each provision that restricts expression through seven screens:

| Tag | What it flags | Source |
|---|---|---|
| `LAW` | undefined key terms; unfettered discretion for those applying the provision | Human Rights Committee, General Comment No. 34 (GC34), para 25 |
| `AIM` | an aim outside article 19(3), or no aim stated | ICCPR art. 19(3); GC34 para 22 |
| `SCOPE` | a power aimed at a whole site, service or network rather than specific content | GC34 para 43 |
| `OVERSIGHT` | an executive decision with no independent review, or review later than the policy maximum | OHCHR technical note on Bangladesh's Digital Security Act (June 2022), para 17 |
| `DEFAMATION` | imprisonment for defamation | GC34 para 47 |
| `BLASPHEMY` | an offence of insulting religion that does not require incitement | GC34 para 48; ICCPR art. 20(2) |
| `TRANSPARENCY` | a power whose use is not publicly reported | OECD Recommendation on Digital Security Risk Management (OECD/LEGAL/0479, 2022), principle 3 |

Provisions that restrict other rights (for example privacy) are listed as "not screened". Privacy needs its own tests under ICCPR article 17.

Uses the Python 3 standard library only.

## Legal and Data Notice
The instrument in `draft_rules.json` ("Example Republic Draft Online Harms and Cyber Resilience Rules") and its provisions are **fictional**. They do not describe any Bangladeshi law or any real draft. The seven-day review maximum is a **teaching parameter**, not a legal standard.

The screens turn international guidance into yes/no questions so that a drafter can see where a provision needs work. They are **not a legal opinion** and cannot decide whether a provision is lawful. In particular:
- necessity and proportionality (GC34 paras 33–35) depend on facts and need human judgement;
- the Constitution of Bangladesh (art. 39(2)) lists grounds for restriction that differ from the ICCPR's.

Describe the provisions yourself. Encoding a provision (for example, deciding whether a term is "undefined") is itself a judgement that a reviewer should check.

## Prerequisites
- Ubuntu 24.04 (WSL2) with Python 3, standard library only (tested with Python 3.12.3); or
- Docker with the `python:3.12-slim` image.

## Usage
```bash
python3 restriction_screen.py draft_rules.json
```

Exit codes:
- `0`: no findings;
- `1`: at least one finding (expected for the sample file);
- `2`: invalid input. This includes:
  - bad JSON;
  - a missing or mistyped field;
  - empty text;
  - a value outside the allowed list;
  - a negative or non-integer `review_days`;
  - a negative imprisonment term;
  - duplicate provision ids;
  - no provisions.

### File format
- `instrument`: a label.
- `policy.max_review_days`: the latest acceptable independent review of an executive decision, in days.
- `provisions`, a list. Every provision has:
  - `id` and `title`;
  - `kind` (`offence` or `power`);
  - `right` (`expression`, `privacy` or `other`).
- Expression provisions also need:
  - `aims` (list; permitted: `rights_or_reputations_of_others`, `national_security`, `public_order`, `public_health`, `public_morals`; any other text is flagged);
  - `undefined_terms` (list, may be empty);
  - `discretion` (`bounded` or `unfettered`).
- Powers also need:
  - `scope` (`content`, `site`, `service` or `network`);
  - `decided_by` (`executive`, `court` or `independent_body`);
  - `review_days` (whole number or `null` for none);
  - `public_reporting` (true or false).
- Offences also need:
  - `category` (`defamation`, `religious_insult`, `incitement` or `other`);
  - `imprisonment_max_years`;
  - `requires_incitement` (true or false).

## Tests
```bash
python3 -m unittest test_restriction_screen -v
```

## Container Run (no host Python required)
```bash
docker run --rm -v "$PWD":/lab:ro -w /lab -e PYTHONDONTWRITEBYTECODE=1 python:3.12-slim \
  python3 restriction_screen.py draft_rules.json
```
