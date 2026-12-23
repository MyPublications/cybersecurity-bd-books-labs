#!/usr/bin/env python3
"""Check filled clauses against a library of clause templates.

Lab A.1, Volume 3, Appendix A. The script reads two JSON files:

  templates.json  the library: each template has an id, a title, a
                  status ("usable", or "proposal" when the legal route
                  does not yet exist), a basis (citation keys), a text
                  with {placeholders}, and a rule for every placeholder;
  DOCUMENT.json   a draft that uses the library: its kind ("tender" or
                  "policy-draft"), the profiles it must satisfy, and
                  the clauses it uses, each with its parameter values.

It prints every clause with its values filled in, then reports:

  ABSENT        a clause the document's profiles require is missing;
  REPEATED      the same template is used twice;
  NOT-IN-FORCE  a "proposal" template (no route in force was found)
                is used in a tender;
  MISSING       a parameter has no value;
  EXTRA         a value is given for a parameter the template lacks;
  UNFILLED      a value still holds a drafting placeholder, such as
                "[N]", "{x}", "TBD" or "XXX";
  INVALID       a value of the wrong kind (text where a number is due);
  RANGE         a number, text or list outside the template's limits,
                including a preference margin above its legal cap;
  CHOICE        a value that is not one of the allowed choices;
  ALONE         an evidence type offered alone where the template
                forbids it alone (a supplier declaration, high risk);
  ORDER         two dates or times in the wrong order.

Fictional data only. Standard library only. The templates are the
book's illustrative drafting, not legal advice.

Exit codes:
  0  no findings;
  1  at least one finding;
  2  input error (in either file).
"""
from __future__ import annotations

import json
import re
import sys
import textwrap
from datetime import datetime

TEMPLATE_ID = re.compile(r"[PL]-[A-Z]{2,12}")
KEY = re.compile(r"[a-z][a-z0-9_]{2,40}")
PARAM = re.compile(r"[a-z][a-z0-9_]{0,19}")
SLOT = re.compile(r"\{([^{}]*)\}")
PLACEHOLDER = re.compile(r"\[[^\]]*\]|\{[^}]*\}|\bTBD\b|\bXXX\b")
MONTH = re.compile(r"(\d{4})-(0[1-9]|1[0-2])")
OFFSET = re.compile(r"([+-])(\d\d):(\d\d)")
TYPES = ("int", "percent", "text", "list", "enum", "enum-list", "time",
         "month", "offset")
STATUSES = ("usable", "proposal")
KINDS = ("tender", "policy-draft")
FINDING_TAGS = ("ABSENT", "REPEATED", "NOT-IN-FORCE", "MISSING", "EXTRA",
                "UNFILLED", "INVALID", "RANGE", "CHOICE", "ALONE", "ORDER")
LIST_ITEM_MAX = 60


class InputError(Exception):
    """A file is malformed."""


def read_json(path: str) -> object:
    """Read one JSON file."""
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except OSError as exc:
        raise InputError(f"cannot read {path}: {exc.strerror}") from None
    except json.JSONDecodeError as exc:
        raise InputError(f"{path}: bad JSON: {exc.msg} "
                         f"(line {exc.lineno})") from None


def need_text(obj: dict, key: str, where: str, limit: int) -> str:
    """Return obj[key] as a non-empty string of at most limit chars."""
    value = obj.get(key)
    if not isinstance(value, str) or not value.strip():
        raise InputError(f"{where}: {key} must be a non-empty string")
    if len(value) > limit:
        raise InputError(f"{where}: {key} is longer than {limit} characters")
    return value


def is_number(value: object) -> bool:
    """True for int or float, but not bool."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def check_rule(name: str, rule: object, where: str) -> dict:
    """Validate one parameter rule from the library."""
    if not isinstance(rule, dict) or rule.get("type") not in TYPES:
        raise InputError(f"{where}: parameter {name} needs a known type")
    kind = rule["type"]
    if kind in ("enum", "enum-list"):
        choices = rule.get("choices")
        if (not isinstance(choices, list) or not choices
                or not all(isinstance(c, str) for c in choices)):
            raise InputError(f"{where}: {name} needs a list of choices")
    if kind == "int":
        for bound in ("min", "max"):
            if not isinstance(rule.get(bound), int) or isinstance(
                    rule.get(bound), bool):
                raise InputError(f"{where}: {name} needs an integer {bound}")
        if rule["min"] > rule["max"]:
            raise InputError(f"{where}: {name} has min above max")
    if kind == "percent" and "max" not in rule and "max_by" not in rule:
        raise InputError(f"{where}: {name} needs max or max_by")
    return rule


def load_library(path: str) -> dict:
    """Read and validate the template library."""
    data = read_json(path)
    if not isinstance(data, dict):
        raise InputError("library: top level must be an object")
    raw = data.get("templates")
    if not isinstance(raw, list) or not raw:
        raise InputError("library: templates must be a non-empty list")
    library: dict[str, dict] = {}
    for number, item in enumerate(raw, 1):
        where = f"template {number}"
        if not isinstance(item, dict):
            raise InputError(f"{where}: must be an object")
        tid = item.get("id")
        if not isinstance(tid, str) or not TEMPLATE_ID.fullmatch(tid):
            raise InputError(f"{where}: bad id {tid!r}")
        where = f"template {tid}"
        if tid in library:
            raise InputError(f"{where}: duplicate id")
        if item.get("status") not in STATUSES:
            raise InputError(f"{where}: status must be usable or proposal")
        basis = item.get("basis")
        if (not isinstance(basis, list) or not basis
                or not all(isinstance(k, str) and KEY.fullmatch(k)
                           for k in basis)):
            raise InputError(f"{where}: basis must list citation keys")
        params = item.get("params")
        if not isinstance(params, dict):
            raise InputError(f"{where}: params must be an object")
        for name, rule in params.items():
            if not PARAM.fullmatch(name):
                raise InputError(f"{where}: bad parameter name {name!r}")
            check_rule(name, rule, where)
        text = need_text(item, "text", where, 1200)
        slots = SLOT.findall(text)
        for slot in slots:
            if slot not in params:
                raise InputError(f"{where}: text uses undeclared {{{slot}}}")
        for name in params:
            if name not in slots:
                raise InputError(f"{where}: parameter {name} not in text")
        for pair in item.get("after", []):
            if (not isinstance(pair, list) or len(pair) != 2
                    or any(p not in params for p in pair)):
                raise InputError(f"{where}: bad 'after' pair {pair!r}")
        library[tid] = {
            "id": tid,
            "title": need_text(item, "title", where, 50),
            "status": item["status"],
            "text": text,
            "params": params,
            "after": item.get("after", []),
        }
    profiles = data.get("profiles", {})
    if not isinstance(profiles, dict):
        raise InputError("library: profiles must be an object")
    for name, ids in profiles.items():
        if not isinstance(ids, list) or any(i not in library for i in ids):
            raise InputError(f"library: profile {name} lists an unknown "
                             "template")
    return {"templates": library, "profiles": profiles}


def load_document(path: str, library: dict) -> dict:
    """Read and validate the draft document's structure."""
    data = read_json(path)
    if not isinstance(data, dict):
        raise InputError("document: top level must be an object")
    title = need_text(data, "document", "document", 60)
    if data.get("kind") not in KINDS:
        raise InputError("document: kind must be tender or policy-draft")
    profiles = data.get("profiles")
    if not isinstance(profiles, list):
        raise InputError("document: profiles must be a list")
    for name in profiles:
        if name not in library["profiles"]:
            raise InputError(f"document: unknown profile {name!r}")
    clauses = data.get("clauses")
    if not isinstance(clauses, list) or not clauses:
        raise InputError("document: clauses must be a non-empty list")
    for number, clause in enumerate(clauses, 1):
        if not isinstance(clause, dict):
            raise InputError(f"clause {number}: must be an object")
        if clause.get("template") not in library["templates"]:
            raise InputError(f"clause {number}: unknown template "
                             f"{clause.get('template')!r}")
        if not isinstance(clause.get("params", {}), dict):
            raise InputError(f"clause {number}: params must be an object")
    return {"document": title, "kind": data["kind"], "profiles": profiles,
            "clauses": clauses}


def show(value: object) -> str:
    """Format a value for a clause or a message."""
    if isinstance(value, list):
        items = [str(v) for v in value]
        if len(items) > 1:
            return ", ".join(items[:-1]) + " and " + items[-1]
        return items[0] if items else ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def has_placeholder(value: object) -> bool:
    """True if a string, or any string in a list, is a placeholder."""
    if isinstance(value, str):
        return bool(PLACEHOLDER.search(value))
    if isinstance(value, list):
        return any(isinstance(v, str) and PLACEHOLDER.search(v)
                   for v in value)
    return False


def parse_time(value: str) -> datetime | None:
    """Parse ISO 8601 with a UTC offset, or return None."""
    try:
        moment = datetime.fromisoformat(value)
    except ValueError:
        return None
    return moment if moment.tzinfo is not None else None


def check_value(name: str, rule: dict, value: object,
                params: dict) -> tuple[str, str] | None:
    """Return (tag, detail) for one bad value, or None if it is fine."""
    kind = rule["type"]
    if kind in ("int", "percent"):
        if kind == "int" and (not isinstance(value, int)
                              or isinstance(value, bool)):
            return "INVALID", "must be a whole number"
        if not is_number(value):
            return "INVALID", "must be a number"
        low = rule.get("min", 0)
        high = rule.get("max")
        cap_note = ""
        if "max_by" in rule:
            other = params.get(rule["max_by"]["param"])
            high = rule["max_by"]["values"].get(other)
            if high is None:
                return None
            cap_note = f" for {other}"
        if value < low or (high is not None and value > high):
            return "RANGE", (f"= {show(value)}; allowed {show(low)} to "
                             f"{show(high)}{cap_note}")
        return None
    if kind == "text":
        if not isinstance(value, str) or not value.strip():
            return "INVALID", "must be non-empty text"
        if len(value) > rule.get("max", 120):
            return "RANGE", f"is longer than {rule.get('max', 120)} characters"
        return None
    if kind == "list":
        if (not isinstance(value, list) or not value
                or not all(isinstance(v, str) and v.strip() for v in value)):
            return "INVALID", "must be a non-empty list of text"
        if any(len(v) > LIST_ITEM_MAX for v in value):
            return "RANGE", f"has an item longer than {LIST_ITEM_MAX}"
        return None
    if kind == "enum":
        if value not in rule["choices"]:
            return "CHOICE", (f"= {value!r}; allowed "
                              + " | ".join(rule["choices"]))
        return None
    if kind == "enum-list":
        if not isinstance(value, list) or not value:
            return "INVALID", "must be a non-empty list"
        bad = [v for v in value if v not in rule["choices"]]
        if bad:
            return "CHOICE", (f"includes {bad[0]!r}; allowed "
                              + " | ".join(rule["choices"]))
        alone = rule.get("alone_forbidden")
        if alone and value == [alone["value"]] and all(
                params.get(k) == v for k, v in alone["when"].items()):
            cond = ", ".join(f"{k} {v}" for k, v in alone["when"].items())
            return "ALONE", f"offers only {alone['value']} ({cond})"
        return None
    if kind == "time":
        if not isinstance(value, str) or parse_time(value) is None:
            return "INVALID", "must be an ISO 8601 time with a UTC offset"
        return None
    if kind == "month":
        if not isinstance(value, str) or not MONTH.fullmatch(value):
            return "INVALID", "must be a month YYYY-MM"
        return None
    match = OFFSET.fullmatch(value) if isinstance(value, str) else None
    if not match or int(match.group(2)) > 14 or int(match.group(3)) > 59:
        return "INVALID", "must be an offset +HH:MM or -HH:MM"
    return None


def order_key(rule: dict, value: str) -> object:
    """Return a comparable value for a time or a month."""
    if rule["type"] == "time":
        return parse_time(value)
    return value


def check_clause(number: int, clause: dict, template: dict,
                 kind: str) -> list[tuple[str, str]]:
    """Return the findings for one clause."""
    label = f"[{number}] {template['id']}"
    params = clause.get("params", {})
    found: list[tuple[str, str]] = []
    if template["status"] == "proposal" and kind == "tender":
        found.append(("NOT-IN-FORCE", f"{label} is a proposal (no route "
                      "in force was found), so it cannot go in a tender"))
    for name in params:
        if name not in template["params"]:
            found.append(("EXTRA", f"{label} has no parameter {name}"))
    good: set[str] = set()
    for name, rule in template["params"].items():
        if name not in params:
            found.append(("MISSING", f"{label} {name} has no value"))
            continue
        value = params[name]
        if has_placeholder(value):
            found.append(("UNFILLED", f"{label} {name} still reads "
                          f"{show(value)!r}"))
            continue
        problem = check_value(name, rule, value, params)
        if problem:
            found.append((problem[0], f"{label} {name} {problem[1]}"))
        else:
            good.add(name)
    for first, second in template["after"]:
        if first in good and second in good:
            rules = template["params"]
            if (order_key(rules[second], params[second])
                    <= order_key(rules[first], params[first])):
                found.append(("ORDER", f"{label} {second} is not after "
                              f"{first}"))
    return found


def render(template: dict, params: dict) -> str:
    """Fill the template text; unfilled slots stay as {name}."""
    def fill(match: re.Match) -> str:
        name = match.group(1)
        return show(params[name]) if name in params else match.group(0)
    return SLOT.sub(fill, template["text"])


def report(library: dict, document: dict) -> tuple[list[str], list]:
    """Return the printed lines and the findings."""
    templates = library["templates"]
    clauses = document["clauses"]
    lines = [
        f"Clause check: {document['document']}",
        f"Kind: {document['kind']}; profiles: "
        f"{', '.join(document['profiles']) or '(none)'}; "
        f"{len(clauses)} clauses",
        "",
    ]
    found: list[tuple[str, str]] = []
    used: list[str] = []
    for number, clause in enumerate(clauses, 1):
        template = templates[clause["template"]]
        lines.append(f"[{number}] {template['id']}  {template['title']}")
        lines += textwrap.wrap(render(template, clause.get("params", {})),
                               width=76, initial_indent="    ",
                               subsequent_indent="    ")
        lines.append("")
        if template["id"] in used:
            found.append(("REPEATED", f"[{number}] {template['id']} is "
                          "already used above"))
        used.append(template["id"])
        found += check_clause(number, clause, template, document["kind"])
    required: list[str] = []
    for profile in document["profiles"]:
        for tid in library["profiles"][profile]:
            if tid not in required:
                required.append(tid)
    for tid in required:
        if tid not in used:
            found.append(("ABSENT", f"{tid} ({templates[tid]['title']}) is "
                          "required by the profiles but not used"))
    ranked = [f for tag in FINDING_TAGS for f in found if f[0] == tag]
    if ranked:
        lines.append("Findings:")
        for tag, message in ranked:
            lines += textwrap.wrap(message, width=76,
                                   initial_indent=f"  {tag:<14}",
                                   subsequent_indent=" " * 16)
    else:
        lines.append("Findings: none")
    flagged = len({m.split("]")[0] for t, m in ranked if m.startswith("[")})
    lines.append(f"Summary: {len(clauses)} clauses, {flagged} with "
                 f"findings; {len(ranked)} "
                 f"finding{'' if len(ranked) == 1 else 's'}.")
    return lines, ranked


def main(argv: list[str]) -> int:
    """Run the check and return the exit code."""
    if len(argv) != 3:
        print("usage: clause_check.py TEMPLATES.json DOCUMENT.json",
              file=sys.stderr)
        return 2
    try:
        library = load_library(argv[1])
        document = load_document(argv[2], library)
    except InputError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    lines, findings = report(library, document)
    for line in lines:
        print(line)
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
