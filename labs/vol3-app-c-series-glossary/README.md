# Lab — Volume 3, Appendix C: Checking a Glossary Before It Is Published

## Objective
A glossary is read in pieces, so its faults are easy to miss. A term out of order cannot be found. A definition that uses an acronym defined nowhere leaves the reader stuck. A "see also" can point to an entry that was deleted, and a definition can quietly use the word it defines.

`glossary_check.py` reads one **glossary file** (`glossary.json`) and lists every entry with a finding:

| Tag | What it flags |
|---|---|
| `ORDER` | a term is out of alphabetical order (case, spaces and punctuation are ignored) |
| `DUPLICATE` | a term repeats an earlier one under the same rule (for example "Software bill of materials" and "Software Bill of Materials") |
| `CIRCULAR` | a definition uses the term it defines |
| `TOO-LONG` | a definition has more words than `max_words` |
| `UNKNOWN-SEE` | a "see also" names a term the glossary lacks |
| `SELF-SEE` | a "see also" names the entry itself |
| `UNDEFINED` | a definition or expansion uses an acronym that is not a term, not a word of a term, and not on the `allow` list (a plural such as `CIRTs` counts as defined when `CIRT` is) |
| `NO-EXPANSION` | an acronym term (one word with two or more capitals, such as `CII`, `e-KYC` or `SY0-701`) has no expansion |
| `NO-CHAPTER` | no chapter is given for the term |
| `UNKNOWN-CHAPTER` | a chapter id such as `V2C10` does not exist in the series described by `volumes` |
| `UNKNOWN-KEY` | a cited key is not in `known_keys` (the bibliography) |

Entries without findings are not printed; the summary gives the totals.

## Data Notice
- The terms in `glossary.json` are terms from this book series, defined in a sentence or two. The file is a **draft with planted faults** for teaching; do not use it as a reference.
- A definition with no source key is the book's own wording.
- The checker tests the glossary's **form**. It does not check that a definition is correct; that needs the cited source.

## Prerequisites
- Ubuntu 24.04 (WSL2) with Python 3, standard library only (tested with Python 3.12.3); or
- Docker with the `python:3.12-slim` image.

## Usage
```bash
python3 glossary_check.py glossary.json
```

Exit codes:
- `0`: no findings;
- `1`: at least one finding (expected for the sample draft);
- `2`: invalid input. This includes:
  - bad JSON or an unreadable file;
  - an unknown or missing key, at the top level or in an entry;
  - an empty title, or one longer than 60 characters;
  - `max_words` outside 10 to 120;
  - a bad `volumes` entry (a volume must give `chapters`, 1 to 20, and `appendices`, capital letters);
  - a known key that is not a citation key, or an allowed word that is not an acronym;
  - no entries, or more than 400;
  - a term that is empty, longer than 40 characters, or has stray spaces;
  - an empty expansion (use `null` for none), or one longer than 100 characters;
  - a definition longer than 1,000 characters;
  - `see`, `chapters` or `sources` not given as a list of text.

### File format
- **Top level:**
  - `title`;
  - `max_words`;
  - `volumes` (for example `{"3": {"chapters": 8, "appendices": "ABC"}}`);
  - `known_keys`;
  - `allow`: acronyms that need no entry, such as `ICT`;
  - `entries`.
- **Entry:**
  - `term`;
  - `expansion`: text or `null`;
  - `definition`;
  - `see`: other terms;
  - `chapters`: ids such as `V3C4` (Volume 3, Chapter 4) or `V1A` (Volume 1, Appendix A);
  - `sources`: citation keys, possibly none.

## Tests
```bash
python3 -m unittest test_glossary_check -v
```

## Container Run (no host Python required)
```bash
docker run --rm -v "$PWD":/lab:ro -w /lab -e PYTHONDONTWRITEBYTECODE=1 python:3.12-slim \
  python3 glossary_check.py glossary.json
```
