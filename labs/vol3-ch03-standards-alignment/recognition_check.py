#!/usr/bin/env python3
"""Decide which foreign security evidence a buyer can recognise (teaching).

Reads a JSON file holding a recognition policy and the evidence offered for
each product, and checks every item:

cc_certificate  a Common Criteria certificate. Recognised only if the
                issuing scheme is on the policy's list of certificate-
                authorising schemes, the certificate is in date, and its
                claim is one the Common Criteria Recognition Arrangement
                (CCRA, 2014) covers: a collaborative Protection Profile
                (cPP), or Evaluation Assurance Level (EAL) 1 or 2.
test_report     a laboratory test report against a named standard.
                Recognised only if the laboratory's accreditation body is on
                the policy's list of ILAC MRA testing signatories, the
                accreditation scope covers the standard, and the report is
                not older than the policy allows.
isms_certificate
                an ISO/IEC 27001 certificate. It certifies an organisation's
                management system, not a product, so it never counts as
                product evidence.
self_declaration
                a supplier's own statement. It is not third-party evidence.

A product is recognised when at least one item of its evidence passes.

Standard library only. Exit codes: 0 = every product recognised,
1 = at least one product not recognised, 2 = invalid input.
"""
from __future__ import annotations

import json
import sys
import textwrap
from datetime import date
from pathlib import Path

WIDTH = 78
KINDS = ("cc_certificate", "test_report", "isms_certificate",
         "self_declaration")
CCRA_MAX_EAL = 2


class RecognitionError(ValueError):
    """Raised when the input cannot be checked."""


def need(obj: dict, key: str, kind: type | tuple[type, ...]):
    if not isinstance(obj, dict):
        raise RecognitionError(f"expected an object holding {key!r}")
    value = obj.get(key)
    if isinstance(value, bool) and kind is not bool:
        raise RecognitionError(f"{key!r} is missing or has the wrong type")
    if not isinstance(value, kind):
        raise RecognitionError(f"{key!r} is missing or has the wrong type")
    return value


def text(obj: dict, key: str) -> str:
    value = need(obj, key, str).strip()
    if not value:
        raise RecognitionError(f"{key!r} must not be empty")
    return value


def day(obj: dict, key: str) -> date:
    raw = text(obj, key)
    try:
        return date.fromisoformat(raw)
    except ValueError as exc:
        raise RecognitionError(f"{key!r} is not a date (YYYY-MM-DD): "
                               f"{raw}") from exc


def names(obj: dict, key: str) -> set[str]:
    out = set()
    for item in need(obj, key, list):
        if not isinstance(item, str) or not item.strip():
            raise RecognitionError(f"{key!r} must hold non-empty text items")
        out.add(item.strip())
    return out


def load_policy(data: dict) -> dict:
    policy = need(data, "policy", dict)
    rules = {"as_of": day(policy, "as_of"),
             "cc_authorising": names(policy, "cc_authorising_schemes"),
             "ilac_testing": names(policy, "ilac_testing_signatories"),
             "max_age": need(policy, "max_report_age_days", int)}
    if rules["max_age"] < 0:
        raise RecognitionError("'max_report_age_days' must not be negative")
    return rules


def check_cc(item: dict, rules: dict) -> list[tuple[str, str]]:
    out = []
    scheme = text(item, "scheme")
    basis = text(item, "basis")
    if basis not in ("cpp", "eal"):
        raise RecognitionError("'basis' must be 'cpp' or 'eal'")
    eal = None
    if basis == "eal":
        eal = need(item, "eal", int)
        if not 1 <= eal <= 7:
            raise RecognitionError("'eal' must be between 1 and 7")
    valid_until = day(item, "valid_until")
    if scheme not in rules["cc_authorising"]:
        out.append(("SCHEME", f"{scheme} is not a certificate-authorising "
                    "scheme on the policy list"))
    if valid_until < rules["as_of"]:
        out.append(("EXPIRED", f"certificate expired on {valid_until}"))
    if eal is not None and eal > CCRA_MAX_EAL:
        out.append(("BEYOND_CCRA", f"EAL{eal} without a cPP is outside "
                    "CCRA mutual recognition (cPP or EAL1-2 only)"))
    return out


def check_report(item: dict, rules: dict) -> list[tuple[str, str]]:
    out = []
    standard = text(item, "standard")
    accreditor = text(item, "lab_accreditor")
    covers = need(item, "scope_covers_standard", bool)
    issued = day(item, "issued")
    if issued > rules["as_of"]:
        raise RecognitionError("'issued' is later than the policy date")
    if accreditor not in rules["ilac_testing"]:
        out.append(("ACCREDITATION", f"{accreditor} is not an ILAC MRA "
                    "testing signatory on the policy list"))
    if not covers:
        out.append(("SCOPE", f"the laboratory's accredited scope does not "
                    f"cover {standard}"))
    age = (rules["as_of"] - issued).days
    if age > rules["max_age"]:
        out.append(("AGE", f"report is {age} days old; the limit is "
                    f"{rules['max_age']}"))
    return out


def check_item(item: dict, rules: dict) -> list[tuple[str, str]]:
    kind = text(item, "kind")
    if kind == "cc_certificate":
        return check_cc(item, rules)
    if kind == "test_report":
        return check_report(item, rules)
    if kind == "isms_certificate":
        return [("NOT_PRODUCT", "ISO/IEC 27001 certifies a management "
                 "system, not this product")]
    if kind == "self_declaration":
        return [("NOT_THIRD_PARTY", "a supplier's own statement is not "
                 "third-party evidence")]
    raise RecognitionError(f"'kind' must be one of {', '.join(KINDS)}")


def evaluate(data: dict) -> tuple[dict, dict]:
    rules = load_policy(data)
    evidence = need(data, "evidence", list)
    if not evidence:
        raise RecognitionError("'evidence' must not be empty")
    products: dict[str, list[dict]] = {}
    seen = set()
    for item in evidence:
        eid = text(item, "id")
        if eid in seen:
            raise RecognitionError(f"duplicate evidence id {eid!r}")
        seen.add(eid)
        product = text(item, "product")
        row = {"id": eid, "kind": text(item, "kind"),
               "findings": check_item(item, rules)}
        products.setdefault(product, []).append(row)
    return rules, products


def wrap(line: str, indent: str = "") -> list[str]:
    return textwrap.wrap(line, WIDTH, initial_indent=indent,
                         subsequent_indent=indent + "    ")


def report(rules: dict, products: dict) -> tuple[str, int]:
    lines = wrap(f"Recognition check as of {rules['as_of']}")
    refused = 0
    for product, rows in products.items():
        ok = any(not r["findings"] for r in rows)
        refused += not ok
        lines.append("")
        lines += wrap(f"{product}: {'RECOGNISED' if ok else 'NOT RECOGNISED'}")
        for r in rows:
            if not r["findings"]:
                lines += wrap(f"{r['id']} {r['kind']}: accepted", "  ")
                continue
            lines += wrap(f"{r['id']} {r['kind']}:", "  ")
            for tag, message in r["findings"]:
                lines += wrap(f"[{tag}] {message}", "    ")
    lines.append("")
    lines += wrap(f"Summary: {len(products)} products; "
                  f"{len(products) - refused} recognised, {refused} not "
                  "recognised.")
    return "\n".join(lines), refused


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: recognition_check.py EVIDENCE.json", file=sys.stderr)
        return 2
    try:
        data = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
        rules, products = evaluate(data)
    except (OSError, json.JSONDecodeError, RecognitionError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    output, refused = report(rules, products)
    print(output)
    return 1 if refused else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
