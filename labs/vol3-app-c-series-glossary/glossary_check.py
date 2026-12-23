#!/usr/bin/env python3
"""Check a glossary before it is published.

Lab C.1, Volume 3, Appendix C. The script reads one JSON file: a
glossary whose entries each have a term, an expansion (for acronyms),
a definition, "see also" references, the chapters that teach the term
and the citation keys behind the definition. It lists every entry
with a finding:

  ORDER         a term is out of alphabetical order (case, spaces and
                punctuation are ignored);
  DUPLICATE     a term repeats an earlier one under the same rule;
  CIRCULAR      a definition uses the term it defines;
  TOO-LONG      a definition is longer than the word limit;
  UNKNOWN-SEE   a "see also" names a term the glossary lacks;
  SELF-SEE      a "see also" names the entry itself;
  UNDEFINED     a definition or expansion uses an acronym that is not a
                term, not a word of a term, and not on the allow list;
  NO-EXPANSION  an acronym term has no expansion;
  NO-CHAPTER    no chapter is given for the term;
  UNKNOWN-CHAPTER  a chapter id does not exist in the series;
  UNKNOWN-KEY   a cited key is not in the bibliography list.

An acronym is a single word with two or more capital letters, such as
CII, BGD, e-KYC or SY0-701. Standard library only.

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

KEY = re.compile(r"[a-z][a-z0-9_]{2,40}")
CHAPTER = re.compile(r"V(\d)(?:C(\d{1,2})|([A-Z]))")
TOKEN = re.compile(r"(?<![\w-])([A-Z][A-Za-z0-9]*[A-Z][A-Za-z0-9]*"
                   r"(?:-[A-Za-z0-9]+)*)(?![\w-])")
ACRONYM_TERM = re.compile(r"[^\s]*[A-Z][^\s]*[A-Z][^\s]*")
TOP_KEYS = {"title", "max_words", "volumes", "known_keys", "allow",
            "entries"}
ENTRY_KEYS = {"term", "expansion", "definition", "see", "chapters",
              "sources"}
FINDING_TAGS = ("ORDER", "DUPLICATE", "CIRCULAR", "TOO-LONG",
                "UNKNOWN-SEE", "SELF-SEE", "UNDEFINED", "NO-EXPANSION",
                "NO-CHAPTER", "UNKNOWN-CHAPTER", "UNKNOWN-KEY")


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


def need_strings(obj: dict, key: str, where: str) -> list[str]:
    """Return a list of strings (possibly empty)."""
    value = obj.get(key)
    if not isinstance(value, list) or not all(
            isinstance(item, str) for item in value):
        raise InputError(f"{where}: '{key}' must be a list of text")
    return value


def need_count(obj: dict, key: str, low: int, high: int) -> int:
    """Return a whole number between low and high."""
    value = obj.get(key)
    if (not isinstance(value, int) or isinstance(value, bool)
            or not low <= value <= high):
        raise InputError(f"'{key}' must be a whole number, {low} to "
                         f"{high}")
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
    term = need_text(raw, "term", where, 40)
    if term != term.strip() or "  " in term:
        raise InputError(f"{where}: 'term' has stray spaces")
    where = f"entry {number} ({term})"
    expansion = raw["expansion"]
    if expansion is not None:
        expansion = need_text(raw, "expansion", where, 100)
    return {"term": term, "expansion": expansion,
            "definition": need_text(raw, "definition", where, 1000),
            "see": need_strings(raw, "see", where),
            "chapters": need_strings(raw, "chapters", where),
            "sources": need_strings(raw, "sources", where)}


def load(path: str) -> dict:
    """Read and check the glossary file."""
    raw = read_json(path)
    if not isinstance(raw, dict):
        raise InputError("the file must hold a JSON object")
    unknown = sorted(set(raw) - TOP_KEYS)
    if unknown:
        raise InputError(f"unknown key '{unknown[0]}'")
    missing = sorted(TOP_KEYS - set(raw))
    if missing:
        raise InputError(f"missing key '{missing[0]}'")
    keys = need_strings(raw, "known_keys", "glossary")
    bad = [key for key in keys if not KEY.fullmatch(key)]
    if bad:
        raise InputError(f"known key '{bad[0]}' is not a citation key")
    allow = need_strings(raw, "allow", "glossary")
    bad = [word for word in allow if not TOKEN.fullmatch(word)]
    if bad:
        raise InputError(f"allowed word '{bad[0]}' is not an acronym")
    entries = raw["entries"]
    if not isinstance(entries, list) or not 1 <= len(entries) <= 400:
        raise InputError("'entries' must be a list of 1 to 400 entries")
    return {"title": need_text(raw, "title", "glossary", 60),
            "max_words": need_count(raw, "max_words", 10, 120),
            "volumes": load_volumes(raw["volumes"]),
            "known_keys": set(keys), "allow": set(allow),
            "entries": [load_entry(item, number)
                        for number, item in enumerate(entries, 1)]}


def sort_key(term: str) -> str:
    """The alphabetical key: lower case, letters and digits only."""
    return "".join(ch for ch in term.lower() if ch.isalnum())


def is_acronym(term: str) -> bool:
    """A single word with two or more capital letters."""
    return bool(ACRONYM_TERM.fullmatch(term))


def chapter_exists(chapter: str, volumes: dict) -> bool:
    """Say whether a chapter id such as V3C2 or V1B exists."""
    match = CHAPTER.fullmatch(chapter)
    if not match or int(match.group(1)) not in volumes:
        return False
    count, letters = volumes[int(match.group(1))]
    if match.group(2) is not None:
        return 1 <= int(match.group(2)) <= count
    return match.group(3) in letters


def known_words(glossary: dict) -> set[str]:
    """Terms, the words of terms, and the allow list."""
    words = set(glossary["allow"])
    for entry in glossary["entries"]:
        words.add(entry["term"])
        words.update(entry["term"].split())
    return words


def undefined(text: str, words: set[str]) -> list[str]:
    """Acronyms in text that the glossary does not define."""
    missing = []
    for token in TOKEN.findall(text):
        if token in words or (token.endswith("s") and token[:-1] in words):
            continue
        if token not in missing:
            missing.append(token)
    return missing


def check_entry(entry: dict, previous: dict | None, glossary: dict,
                seen: set[str], terms: set[str],
                words: set[str]) -> list[tuple[str, str]]:
    """Return (tag, message) findings for one entry."""
    found = []
    key = sort_key(entry["term"])
    if previous is not None and key < sort_key(previous["term"]):
        found.append(("ORDER", f"should come before "
                      f"'{previous['term']}'."))
    if key in seen:
        found.append(("DUPLICATE", "repeats an earlier term."))
    pattern = r"(?<!\w)" + re.escape(entry["term"]) + r"(?!\w)"
    if re.search(pattern, entry["definition"], re.IGNORECASE):
        found.append(("CIRCULAR", "the definition uses the term itself."))
    length = len(entry["definition"].split())
    if length > glossary["max_words"]:
        found.append(("TOO-LONG", f"{length} words; the limit is "
                      f"{glossary['max_words']}."))
    for target in entry["see"]:
        if target.lower() == entry["term"].lower():
            found.append(("SELF-SEE", "the entry refers to itself."))
        elif target.lower() not in terms:
            found.append(("UNKNOWN-SEE", f"'{target}' is not a term."))
    text = entry["definition"] + " " + (entry["expansion"] or "")
    for token in undefined(text, words):
        found.append(("UNDEFINED", f"'{token}' is used but not "
                      "defined."))
    if is_acronym(entry["term"]) and entry["expansion"] is None:
        found.append(("NO-EXPANSION", "an acronym needs its expansion."))
    if not entry["chapters"]:
        found.append(("NO-CHAPTER", "no chapter teaches this term."))
    for chapter in entry["chapters"]:
        if not chapter_exists(chapter, glossary["volumes"]):
            found.append(("UNKNOWN-CHAPTER", f"'{chapter}' is not a "
                          "chapter of the series."))
    for source in entry["sources"]:
        if source not in glossary["known_keys"]:
            found.append(("UNKNOWN-KEY", f"'{source}' is not in the "
                          "bibliography."))
    return found


def report(glossary: dict) -> tuple[list[str], list]:
    """Return the printed lines and the list of findings."""
    entries = glossary["entries"]
    lines = [f"Glossary: {glossary['title']}",
             f"{len(entries)} terms; definitions of at most "
             f"{glossary['max_words']} words.", ""]
    terms = {entry["term"].lower() for entry in entries}
    words = known_words(glossary)
    seen: set[str] = set()
    findings = []
    flagged = 0
    previous = None
    for number, entry in enumerate(entries, 1):
        found = check_entry(entry, previous, glossary, seen, terms, words)
        seen.add(sort_key(entry["term"]))
        previous = entry
        if not found:
            continue
        flagged += 1
        lines.append(f"[{number:>3}] {entry['term']}")
        for tag, message in found:
            lines.extend(textwrap.wrap(f"[{tag}] {message}", width=72,
                                       initial_indent="      ",
                                       subsequent_indent="          "))
        findings.extend(found)
    if findings:
        lines.append("")
        lines.append(f"Summary: {len(entries)} terms, {flagged} with "
                     f"findings; {len(findings)} "
                     f"finding{'' if len(findings) == 1 else 's'}.")
    else:
        lines.append(f"Summary: {len(entries)} terms. Findings: none.")
    return lines, findings


def main(argv: list[str]) -> int:
    """Run the check and return the exit code."""
    if len(argv) != 2:
        print("usage: glossary_check.py GLOSSARY.json", file=sys.stderr)
        return 2
    try:
        glossary = load(argv[1])
    except InputError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    lines, findings = report(glossary)
    for line in lines:
        print(line)
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
