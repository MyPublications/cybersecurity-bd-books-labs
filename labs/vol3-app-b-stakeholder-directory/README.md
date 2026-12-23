# Lab — Volume 3, Appendix B: Checking a Stakeholder Directory Before It Is Published

## Objective
A directory of public bodies looks simple: a name, an acronym and a role. It still goes wrong in predictable ways:
- an entry with no source behind it;
- a citation key with a typo;
- a phone number or e-mail address pasted in, which will go out of date;
- the same body entered twice by two editors;
- a parent or successor body that is not in the directory;
- a body replaced by another but still marked active;
- a chapter reference that does not exist;
- an entry nobody has checked for over a year.

`directory_check.py` reads one **directory file** (`directory.json`), prints one line per entry and reports:

| Tag | What it flags |
|---|---|
| `NO-BASIS` | an entry cites no source |
| `UNKNOWN-KEY` | a cited key is not in the file's `known_keys` list (the bibliography) |
| `CONTACT` | a name or role holds an e-mail address, a web address or a phone number (seven or more digits; ISO dates are not counted) |
| `DUPLICATE` | two entries share an acronym (case is ignored) |
| `UNKNOWN-LINK` | a `parent` or `replaced_by` acronym is not in the directory |
| `SUPERSEDED` | an entry names a successor but its status is not `historic` |
| `NO-CHAPTER` | an entry is not tied to any chapter |
| `UNKNOWN-CHAPTER` | a chapter id such as `V3C9` does not exist in the series described by `volumes` |
| `STALE` | an entry was last checked before the cut-off: the review date moved back by `max_age_months` |

## Data Notice
- The bodies in `directory.json` are real Bangladeshi public bodies, described in one line each from the sources the book cites. The file is a **draft with planted faults** for teaching, so do not use it as a reference.
- The e-mail address in the file is a reserved example address (`example.org`). It is planted to show the `CONTACT` check.
- The directory deliberately holds **no contact details**. Addresses and web pages live in the cited sources.
- The checker tests the directory's **form**. It does not check that a role is described correctly; that needs the cited source.

## Prerequisites
- Ubuntu 24.04 (WSL2) with Python 3, standard library only (tested with Python 3.12.3); or
- Docker with the `python:3.12-slim` image.

## Usage
```bash
python3 directory_check.py directory.json
```

Exit codes:
- `0`: no findings;
- `1`: at least one finding (expected for the sample draft);
- `2`: invalid input. This includes:
  - bad JSON or an unreadable file;
  - an unknown or missing key, at the top level or in an entry;
  - an empty title, or one longer than 60 characters;
  - a date not in `YYYY-MM-DD` form, or not a real date;
  - `max_age_months` outside 1 to 36;
  - a bad `volumes` entry (a volume must give `chapters`, 1 to 20, and `appendices`, capital letters);
  - a known key that is not a citation key (lower case, digits and `_`);
  - no entries, or more than 80;
  - an acronym that is not 1 to 12 letters, digits or hyphens starting with a letter;
  - a name longer than 60 characters, or a role longer than 200;
  - a `kind` or `status` outside the allowed lists;
  - an entry checked (`as_of`) after the review date.

### File format
- **Top level:** `title`, `reviewed` (date), `max_age_months`, `volumes` (for example `{"3": {"chapters": 8, "appendices": "ABC"}}`), `known_keys` and `entries`.
- **Entry:**
  - `acronym`, `name` and `role` (text);
  - `kind`: one of `council`, `agency`, `ministry`, `cert`, `regulator`, `oversight`, `tribunal`, `planning`, `statistics`, `police`, `local`, `accreditation`, `academic` or `industry`;
  - `status`: `active`, `interim` or `historic`;
  - `parent` and `replaced_by`: an acronym, or `null`;
  - `basis`: citation keys;
  - `chapters`: ids such as `V3C4` (Volume 3, Chapter 4) or `V1A` (Volume 1, Appendix A);
  - `as_of`: the date the entry was last checked against its source.

## Tests
```bash
python3 -m unittest test_directory_check -v
```

## Container Run (no host Python required)
```bash
docker run --rm -v "$PWD":/lab:ro -w /lab -e PYTHONDONTWRITEBYTECODE=1 python:3.12-slim \
  python3 directory_check.py directory.json
```
