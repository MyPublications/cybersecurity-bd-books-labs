#!/usr/bin/env python3
"""Check security-test actions against a written authorisation (teaching).

Reads a JSON file holding one written test authorisation and a log of test
actions. The authorisation lists the targets, the assets the signatory
controls, exclusions, a time window, allowed and prohibited techniques, and
data-handling rules. The script:

1. checks the authorisation itself: every listed target must sit inside an
   asset the signatory controls (otherwise the owner's own permission is
   needed);
2. checks every action against the authorisation's conditions:
   TIME        outside the authorised window (timestamps need UTC offsets)
   TARGET      target not listed in the authorisation
   EXCLUDED    target explicitly excluded
   OWNER       target listed, but not controlled by the signatory
   PROHIBITED  technique explicitly prohibited
   TECHNIQUE   technique not listed as allowed
   DATA        more records viewed than allowed, or personal data retained
               when the authorisation forbids it

A clean run means only that the log matches the written conditions. Whether
the signatory had authority to permit the test, and whether the test was
lawful, are legal questions the script cannot answer.

Standard library only. Exit codes: 0 = no findings, 1 = findings,
2 = invalid input.
"""
from __future__ import annotations

import ipaddress
import json
import sys
import textwrap
from datetime import datetime
from pathlib import Path

WIDTH = 78


class ScopeError(ValueError):
    """Raised when the input cannot be checked."""


def need(obj: dict, key: str, kind: type | tuple[type, ...]):
    if not isinstance(obj, dict):
        raise ScopeError(f"expected an object holding {key!r}")
    value = obj.get(key)
    if isinstance(value, bool) and kind is not bool:
        raise ScopeError(f"{key!r} is missing or has the wrong type")
    if not isinstance(value, kind):
        raise ScopeError(f"{key!r} is missing or has the wrong type")
    return value


def text(obj: dict, key: str) -> str:
    value = need(obj, key, str).strip()
    if not value:
        raise ScopeError(f"{key!r} must not be empty")
    return value


def words(obj: dict, key: str) -> list[str]:
    out = []
    for item in need(obj, key, list):
        if not isinstance(item, str) or not item.strip():
            raise ScopeError(f"{key!r} must hold non-empty text items")
        out.append(item.strip().lower())
    return out


def moment(obj: dict, key: str) -> datetime:
    raw = text(obj, key)
    try:
        value = datetime.fromisoformat(raw)
    except ValueError as exc:
        raise ScopeError(f"{key!r} is not an ISO 8601 time: {raw}") from exc
    if value.utcoffset() is None:
        raise ScopeError(f"{key!r} has no UTC offset: {raw}")
    return value


def asset(raw: str):
    """Return an IP network for an address or CIDR block, else a hostname."""
    try:
        return ipaddress.ip_network(raw, strict=True)
    except ValueError:
        pass
    if "/" in raw or raw.replace(".", "").isdigit():
        raise ScopeError(f"not a valid address or network: {raw}")
    return raw


def show(item) -> str:
    """Print a single address without its /32 or /128 suffix."""
    if isinstance(item, str) or item.num_addresses > 1:
        return str(item)
    return str(item.network_address)


def assets(obj: dict, key: str) -> list:
    return [asset(item) for item in words(obj, key)]


def covered(target, pool: list) -> bool:
    for entry in pool:
        if isinstance(target, str) or isinstance(entry, str):
            if target == entry:
                return True
        elif target.version == entry.version and target.subnet_of(entry):
            return True
    return False


def load_authorisation(data: dict) -> dict:
    auth = need(data, "authorisation", dict)
    rules = {"id": text(auth, "id"), "client": text(auth, "client"),
             "signatory": text(auth, "signatory_role"),
             "controls": assets(auth, "signatory_controls"),
             "targets": assets(auth, "targets"),
             "excluded": assets(auth, "excluded"),
             "allowed": set(words(auth, "allowed_techniques")),
             "prohibited": set(words(auth, "prohibited_techniques"))}
    if not rules["targets"]:
        raise ScopeError("'targets' must not be empty")
    if rules["allowed"] & rules["prohibited"]:
        raise ScopeError("a technique cannot be both allowed and prohibited")
    window = need(auth, "window", dict)
    rules["start"] = moment(window, "start")
    rules["end"] = moment(window, "end")
    if rules["start"] >= rules["end"]:
        raise ScopeError("the window must end after it starts")
    data_rules = need(auth, "data_rules", dict)
    rules["max_records"] = need(data_rules, "max_records_viewed", int)
    if rules["max_records"] < 0:
        raise ScopeError("'max_records_viewed' must not be negative")
    rules["may_retain"] = need(data_rules, "may_retain_personal_data", bool)
    return rules


def check_authorisation(rules: dict) -> list[str]:
    return [f"{show(entry)} is listed as a target, but the signatory does not "
            "control it: its owner's permission is needed"
            for entry in rules["targets"]
            if not covered(entry, rules["controls"])]


def check_action(act: dict, rules: dict) -> list[tuple[str, str]]:
    out = []
    when = moment(act, "time")
    if not rules["start"] <= when <= rules["end"]:
        local = when.astimezone(rules["start"].tzinfo).isoformat()
        out.append(("TIME", f"{act['time']} ({local}) is outside the "
                    "authorised window"))
    target = asset(text(act, "target").lower())
    if covered(target, rules["excluded"]):
        out.append(("EXCLUDED", f"{show(target)} is explicitly excluded"))
    elif not covered(target, rules["targets"]):
        out.append(("TARGET", f"{show(target)} is not listed in the "
                    "authorisation"))
    elif not covered(target, rules["controls"]):
        out.append(("OWNER", f"{show(target)} is listed, but the signatory "
                    "does not control it"))
    technique = text(act, "technique").lower()
    if technique in rules["prohibited"]:
        out.append(("PROHIBITED", f"{technique} is prohibited"))
    elif technique not in rules["allowed"]:
        out.append(("TECHNIQUE", f"{technique} is not an allowed "
                    "technique"))
    viewed = need(act, "records_viewed", int)
    if viewed < 0:
        raise ScopeError("'records_viewed' must not be negative")
    if viewed > rules["max_records"]:
        out.append(("DATA", f"{viewed} records viewed; the limit is "
                    f"{rules['max_records']}"))
    if need(act, "personal_data_retained", bool) and not rules["may_retain"]:
        out.append(("DATA", "personal data retained; the authorisation "
                    "forbids it"))
    return out


def evaluate(data: dict) -> tuple[dict, list[str], list[dict]]:
    rules = load_authorisation(data)
    actions = need(data, "actions", list)
    if not actions:
        raise ScopeError("'actions' must not be empty")
    seen = set()
    results = []
    for act in actions:
        aid = text(act, "id")
        if aid in seen:
            raise ScopeError(f"duplicate action id {aid!r}")
        seen.add(aid)
        results.append({"id": aid, "target": text(act, "target"),
                        "technique": text(act, "technique"),
                        "findings": check_action(act, rules)})
    return rules, check_authorisation(rules), results


def wrap(line: str, indent: str = "") -> list[str]:
    return textwrap.wrap(line, WIDTH, initial_indent=indent,
                         subsequent_indent=indent + "    ")


def report(rules: dict, auth_findings: list[str], results: list[dict]) -> str:
    lines = wrap(f"Authorisation {rules['id']}: {rules['client']}")
    start, end = rules["start"].isoformat(), rules["end"].isoformat()
    lines += wrap(f"Signed by: {rules['signatory']}. Window: {start} to {end}")
    lines.append("")
    if auth_findings:
        for finding in auth_findings:
            lines += wrap(f"[AUTH] {finding}", "  ")
    else:
        lines += wrap("Authorisation: every target is controlled by the "
                      "signatory", "  ")
    outside = 0
    for row in results:
        lines.append("")
        lines += wrap(f"{row['id']} {row['technique']} -> {row['target']}")
        if not row["findings"]:
            lines += wrap("within the written conditions", "  ")
            continue
        outside += 1
        for tag, message in row["findings"]:
            lines += wrap(f"[{tag}] {message}", "  ")
    lines.append("")
    lines += wrap(f"Summary: {len(results)} actions; "
                  f"{len(results) - outside} within the written conditions, "
                  f"{outside} outside; {len(auth_findings)} authorisation "
                  "finding(s).")
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: scope_check.py ENGAGEMENT.json", file=sys.stderr)
        return 2
    try:
        data = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
        rules, auth_findings, results = evaluate(data)
    except (OSError, json.JSONDecodeError, ScopeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(report(rules, auth_findings, results))
    if auth_findings or any(row["findings"] for row in results):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
