#!/usr/bin/env python3
"""Check a national stakeholder directory before it is published.

Lab B.1, Volume 3, Appendix B. The script reads one JSON file: a
directory of public bodies, each with an acronym, a name, a kind, a
status, the citation keys its entry rests on, a short role, the
chapters of the series that discuss it, and the date the entry was
last checked against its source. It prints one line per entry and
reports:

  NO-BASIS         an entry cites no source at all;
  UNKNOWN-KEY      a cited key is not in the bibliography list;
  CONTACT          a name or role holds an e-mail address, a phone
                   number (seven or more digits; ISO dates are not
                   counted) or a web address (the directory gives no
                   contact details; addresses live in the sources);
  DUPLICATE        two entries share an acronym;
  UNKNOWN-LINK     a parent or successor is not in the directory;
  SUPERSEDED       an entry names a successor but is not "historic";
  NO-CHAPTER       an entry is not tied to any chapter;
  UNKNOWN-CHAPTER  a chapter id does not exist in the series;
  STALE            an entry was last checked before the cut-off: the
                   review date moved back by the maximum age in
                   months.

Standard library only. The checker tests the directory's form, not
whether a role is described correctly.

Exit codes:
  0  no findings;
  1  at least one finding;
  2  input error.
"""
from __future__ import annotations

import json
import re
import sys
import textwrap
from datetime import date

ACRONYM = re.compile(r"[A-Za-z][A-Za-z0-9-]{0,11}")
KEY = re.compile(r"[a-z][a-z0-9_]{2,40}")
CHAPTER = re.compile(r"V(\d)(?:C(\d{1,2})|([A-Z]))")
DAY = re.compile(r"(\d{4})-(\d\d)-(\d\d)")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
PHONE = re.compile(r"\+?\d(?:[ -]?\d){6,}")
WEB = re.compile(r"https?://|www\.", re.IGNORECASE)
KINDS = ("council", "agency", "ministry", "cert", "regulator", "oversight",
         "tribunal", "planning", "statistics", "police", "local",
         "accreditation", "academic", "industry")
STATUSES = ("active", "interim", "historic")
TOP_KEYS = {"title", "reviewed", "max_age_months", "volumes", "known_keys",
            "entries"}
ENTRY_KEYS = {"acronym", "name", "kind", "status", "parent", "replaced_by",
              "basis", "role", "chapters", "as_of"}
FINDING_TAGS = ("NO-BASIS", "UNKNOWN-KEY", "CONTACT", "DUPLICATE",
                "UNKNOWN-LINK", "SUPERSEDED", "NO-CHAPTER",
                "UNKNOWN-CHAPTER", "STALE")


class InputError(Exception):
    """The file is malformed."""


def read_json(path: str) -> object:
    """Read the JSON file."""
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except OSError as exc:
        raise InputError(f"cannot read {path}: {exc.strerror}") from None
    except json.JSONDecodeError as exc:
        raise InputError(f"{path}: bad JSON: {exc.msg} "
                         f"(line {exc.lineno})") from None


def need_text(obj: dict, key: str, where: str, limit: int) -> str:
    """Return a non-empty string of at most limit characters."""
    value = obj.get(key)
    if not isinstance(value, str) or not value.strip():
        raise InputError(f"{where}: '{key}' must be non-empty text")
    if len(value) > limit:
        raise InputError(f"{where}: '{key}' is longer than {limit}")
    return value


def need_day(obj: dict, key: str, where: str) -> date:
    """Return a YYYY-MM-DD date."""
    value = obj.get(key)
    match = DAY.fullmatch(value) if isinstance(value, str) else None
    if not match:
        raise InputError(f"{where}: '{key}' must be YYYY-MM-DD")
    try:
        return date(*(int(part) for part in match.groups()))
    except ValueError:
        raise InputError(f"{where}: '{key}' is not a real date") from None


def need_link(obj: dict, key: str, where: str) -> str | None:
    """Return an acronym or None."""
    value = obj.get(key)
    if value is None:
        return None
    if not isinstance(value, str) or not ACRONYM.fullmatch(value):
        raise InputError(f"{where}: '{key}' must be an acronym or null")
    return value


def need_strings(obj: dict, key: str, where: str) -> list[str]:
    """Return a list of strings (possibly empty)."""
    value = obj.get(key)
    if not isinstance(value, list) or not all(
            isinstance(item, str) for item in value):
        raise InputError(f"{where}: '{key}' must be a list of text")
    return value


def load_volumes(raw: object) -> dict[int, tuple[int, str]]:
    """Return {volume: (number of chapters, appendix letters)}."""
    if not isinstance(raw, dict) or not raw:
        raise InputError("'volumes' must be a non-empty object")
    volumes = {}
    for name, spec in raw.items():
        where = f"volume {name}"
        if not re.fullmatch(r"[1-9]", name) or not isinstance(spec, dict):
            raise InputError(f"{where}: bad volume entry")
        if set(spec) != {"chapters", "appendices"}:
            raise InputError(f"{where}: needs 'chapters' and 'appendices'")
        count, letters = spec["chapters"], spec["appendices"]
        if (not isinstance(count, int) or isinstance(count, bool)
                or not 1 <= count <= 20):
            raise InputError(f"{where}: 'chapters' must be 1 to 20")
        if not isinstance(letters, str) or not re.fullmatch(r"[A-Z]{0,5}",
                                                            letters):
            raise InputError(f"{where}: 'appendices' must be capitals")
        volumes[int(name)] = (count, letters)
    return volumes


def load_entry(raw: object, number: int) -> dict:
    """Check one entry's form and return it."""
    where = f"entry {number}"
    if not isinstance(raw, dict):
        raise InputError(f"{where}: must be an object")
    unknown = sorted(set(raw) - ENTRY_KEYS)
    if unknown:
        raise InputError(f"{where}: unknown key '{unknown[0]}'")
    missing = sorted(ENTRY_KEYS - set(raw))
    if missing:
        raise InputError(f"{where}: missing key '{missing[0]}'")
    acronym = raw["acronym"]
    if not isinstance(acronym, str) or not ACRONYM.fullmatch(acronym):
        raise InputError(f"{where}: 'acronym' must be 1 to 12 letters, "
                         "digits or hyphens, starting with a letter")
    where = f"entry {number} ({acronym})"
    entry = {
        "acronym": acronym,
        "name": need_text(raw, "name", where, 60),
        "role": need_text(raw, "role", where, 200),
        "parent": need_link(raw, "parent", where),
        "replaced_by": need_link(raw, "replaced_by", where),
        "basis": need_strings(raw, "basis", where),
        "chapters": need_strings(raw, "chapters", where),
        "as_of": need_day(raw, "as_of", where),
    }
    for key, allowed in (("kind", KINDS), ("status", STATUSES)):
        if raw[key] not in allowed:
            raise InputError(f"{where}: '{key}' must be one of "
                             + ", ".join(allowed))
        entry[key] = raw[key]
    return entry


def load(path: str) -> dict:
    """Read and check the directory file."""
    raw = read_json(path)
    if not isinstance(raw, dict):
        raise InputError("the file must hold a JSON object")
    unknown = sorted(set(raw) - TOP_KEYS)
    if unknown:
        raise InputError(f"unknown key '{unknown[0]}'")
    missing = sorted(TOP_KEYS - set(raw))
    if missing:
        raise InputError(f"missing key '{missing[0]}'")
    months = raw["max_age_months"]
    if (not isinstance(months, int) or isinstance(months, bool)
            or not 1 <= months <= 36):
        raise InputError("'max_age_months' must be a whole number, 1 to 36")
    keys = need_strings(raw, "known_keys", "directory")
    bad = [key for key in keys if not KEY.fullmatch(key)]
    if bad:
        raise InputError(f"known key '{bad[0]}' is not a citation key")
    entries = raw["entries"]
    if not isinstance(entries, list) or not 1 <= len(entries) <= 80:
        raise InputError("'entries' must be a list of 1 to 80 entries")
    directory = {
        "title": need_text(raw, "title", "directory", 60),
        "reviewed": need_day(raw, "reviewed", "directory"),
        "max_age_months": months,
        "volumes": load_volumes(raw["volumes"]),
        "known_keys": set(keys),
        "entries": [load_entry(item, number)
                    for number, item in enumerate(entries, 1)],
    }
    for number, entry in enumerate(directory["entries"], 1):
        if entry["as_of"] > directory["reviewed"]:
            raise InputError(f"entry {number} ({entry['acronym']}): "
                             "'as_of' is after the review date")
    return directory


def chapter_exists(chapter: str, volumes: dict) -> bool:
    """Say whether a chapter id such as V3C2 or V1B exists."""
    match = CHAPTER.fullmatch(chapter)
    if not match or int(match.group(1)) not in volumes:
        return False
    count, letters = volumes[int(match.group(1))]
    if match.group(2) is not None:
        return 1 <= int(match.group(2)) <= count
    return match.group(3) in letters


def cut_off(reviewed: date, months: int) -> date:
    """The review date moved back by whole months (day clamped)."""
    index = reviewed.year * 12 + reviewed.month - 1 - months
    year, month = divmod(index, 12)
    month += 1
    last = (date(year + month // 12, month % 12 + 1, 1)
            - date(year, month, 1)).days
    return date(year, month, min(reviewed.day, last))


def contact_in(text: str) -> str | None:
    """Return the kind of contact detail found in text, if any."""
    if EMAIL.search(text):
        return "an e-mail address"
    if WEB.search(text):
        return "a web address"
    if PHONE.search(DAY.sub(" ", text)):
        return "a phone number"
    return None


def check_entry(entry: dict, directory: dict, seen: set[str],
                acronyms: set[str]) -> list[tuple[str, str]]:
    """Return (tag, message) findings for one entry."""
    found = []
    if not entry["basis"]:
        found.append(("NO-BASIS", "the entry cites no source."))
    for key in entry["basis"]:
        if key not in directory["known_keys"]:
            found.append(("UNKNOWN-KEY", f"'{key}' is not in the "
                          "bibliography."))
    for field in ("name", "role"):
        kind = contact_in(entry[field])
        if kind:
            found.append(("CONTACT", f"the {field} holds {kind}; the "
                          "directory gives no contact details."))
    if entry["acronym"].upper() in seen:
        found.append(("DUPLICATE", f"'{entry['acronym']}' is used by an "
                      "earlier entry."))
    for field in ("parent", "replaced_by"):
        link = entry[field]
        if link is not None and link.upper() not in acronyms:
            found.append(("UNKNOWN-LINK", f"{field} '{link}' is not in "
                          "the directory."))
    if entry["replaced_by"] is not None and entry["status"] != "historic":
        found.append(("SUPERSEDED", f"replaced by "
                      f"'{entry['replaced_by']}' but marked "
                      f"'{entry['status']}'."))
    if not entry["chapters"]:
        found.append(("NO-CHAPTER", "no chapter discusses this body."))
    for chapter in entry["chapters"]:
        if not chapter_exists(chapter, directory["volumes"]):
            found.append(("UNKNOWN-CHAPTER", f"'{chapter}' is not a "
                          "chapter of the series."))
    limit = cut_off(directory["reviewed"], directory["max_age_months"])
    if entry["as_of"] < limit:
        found.append(("STALE", f"last checked {entry['as_of']}, before "
                      f"the cut-off {limit}."))
    return found


def report(directory: dict) -> tuple[list[str], list]:
    """Return the printed lines and the list of findings."""
    limit = cut_off(directory["reviewed"], directory["max_age_months"])
    lines = [f"Directory: {directory['title']}",
             f"Reviewed {directory['reviewed']}; maximum age "
             f"{directory['max_age_months']} months.",
             f"Entries last checked before {limit} are stale.", ""]
    acronyms = {entry["acronym"].upper() for entry in directory["entries"]}
    seen: set[str] = set()
    findings = []
    flagged = 0
    for number, entry in enumerate(directory["entries"], 1):
        found = check_entry(entry, directory, seen, acronyms)
        seen.add(entry["acronym"].upper())
        cited = len(entry["chapters"])
        lines.append(f"[{number:>2}] {entry['acronym']:<12} "
                     f"{entry['kind']:<13} {entry['status']:<9} "
                     f"{cited} chapter{'' if cited == 1 else 's'}")
        for tag, message in found:
            lines.extend(textwrap.wrap(f"[{tag}] {message}", width=72,
                                       initial_indent="     ",
                                       subsequent_indent="         "))
        if found:
            flagged += 1
        findings.extend(found)
    lines.append("")
    if findings:
        lines.append(f"Summary: {len(directory['entries'])} entries, "
                     f"{flagged} with findings; {len(findings)} "
                     f"finding{'' if len(findings) == 1 else 's'}.")
    else:
        lines.append(f"Summary: {len(directory['entries'])} entries. "
                     "Findings: none.")
    return lines, findings


def main(argv: list[str]) -> int:
    """Run the check and return the exit code."""
    if len(argv) != 2:
        print("usage: directory_check.py DIRECTORY.json", file=sys.stderr)
        return 2
    try:
        directory = load(argv[1])
    except InputError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    lines, findings = report(directory)
    for line in lines:
        print(line)
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
