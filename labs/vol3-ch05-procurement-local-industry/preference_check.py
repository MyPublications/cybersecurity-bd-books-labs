#!/usr/bin/env python3
"""Evaluate a tender with an assurance floor and a domestic preference.

Lab 5.1, Volume 3, Chapter 5. The script reads a JSON tender for a
security product. Every bid must first clear the same assurance floor:
a software bill of materials, a stated security-update period, a
published vulnerability policy, a recent independent test report, log
export and a critical-patch commitment. Only bids that clear the floor
are compared on price. Eligible domestic bids then receive a price
preference: other bids have the margin added before comparison.

The report shows each bid's findings, its eligibility, the award with
and without the preference, and what the preference costs the buyer.

Fictional data only. Standard library only. Not a legal calculator:
the rules are teaching parameters set in the JSON file.

Exit codes:
  0  every bid cleared the assurance floor and an award was made;
  1  at least one bid failed the floor, or no bid was responsive;
  2  input error.
"""
from __future__ import annotations

import json
import sys
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

ORIGINS = ("local", "jv", "foreign")


class InputError(Exception):
    """The tender file is malformed."""


def number(obj: dict, key: str, where: str, low: float = 0.0,
           high: float | None = None) -> float:
    """Return obj[key] as a number within [low, high] or raise."""
    value = obj.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise InputError(f"{where}: {key} must be a number")
    if value < low or (high is not None and value > high):
        raise InputError(f"{where}: {key} out of range: {value}")
    return float(value)


def parse_date(text: object, where: str) -> date:
    """Parse an ISO date or raise InputError naming the field."""
    try:
        return date.fromisoformat(str(text))
    except ValueError:
        raise InputError(f"{where}: not an ISO date: {text!r}") from None


def load(path: str) -> dict:
    """Read and validate the tender file."""
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise InputError(str(exc)) from None
    if not isinstance(data, dict):
        raise InputError("top level must be an object")
    tender, rules, bids = (data.get(k) for k in ("tender", "rules", "bids"))
    if not isinstance(tender, dict) or not isinstance(rules, dict):
        raise InputError("tender and rules must be objects")
    if not isinstance(bids, list) or not bids:
        raise InputError("bids must be a non-empty list")
    for key in ("id", "title"):
        if not isinstance(tender.get(key), str) or not tender[key]:
            raise InputError(f"tender: {key} must be a non-empty string")
    tender["bid_date"] = parse_date(tender.get("bid_date"), "tender")
    number(rules, "preference_margin", "rules", 0.0, 1.0)
    number(rules, "local_content_min", "rules", 0.0, 1.0)
    number(rules, "local_share_min", "rules", 0.0, 1.0)
    number(rules, "min_support_years", "rules")
    number(rules, "max_test_age_days", "rules")
    number(rules, "patch_days_max", "rules")
    seen = set()
    for bid in bids:
        if not isinstance(bid, dict):
            raise InputError("each bid must be an object")
        ident = bid.get("id")
        if not isinstance(ident, str) or not ident:
            raise InputError("bid: id must be a non-empty string")
        if ident in seen:
            raise InputError(f"duplicate bid id: {ident}")
        seen.add(ident)
        if not isinstance(bid.get("bidder"), str):
            raise InputError(f"{ident}: bidder must be a string")
        if bid.get("origin") not in ORIGINS:
            raise InputError(f"{ident}: origin must be one of {ORIGINS}")
        number(bid, "price", ident, 1.0)
        number(bid, "local_share", ident, 0.0, 1.0)
        number(bid, "local_content", ident, 0.0, 1.0)
        if not isinstance(bid.get("evidence"), dict):
            raise InputError(f"{ident}: evidence must be an object")
    return data


def floor_findings(bid: dict, rules: dict, bid_date: date) -> list[str]:
    """Return the assurance-floor findings for one bid."""
    ev, out = bid["evidence"], []
    if ev.get("sbom") is not True:
        out.append("[SBOM] no software bill of materials")
    years = ev.get("support_years")
    if isinstance(years, bool) or not isinstance(years, (int, float)):
        out.append("[SUPPORT] no stated security-update period")
    elif years < rules["min_support_years"]:
        out.append(f"[SUPPORT] {years:g} years of security updates, "
                   f"{rules['min_support_years']:g} required")
    if ev.get("vuln_policy") is not True:
        out.append("[VULN-POLICY] no published vulnerability policy")
    tested = ev.get("test_report_date")
    if not tested:
        out.append("[TEST] no independent test report")
    else:
        age = (bid_date - parse_date(tested, bid["id"])).days
        if age < 0:
            raise InputError(f"{bid['id']}: test report after bid date")
        if age > rules["max_test_age_days"]:
            out.append(f"[TEST-AGE] test report {age} days old, limit "
                       f"{rules['max_test_age_days']:g}")
    if ev.get("log_export") is not True:
        out.append("[LOG-EXPORT] no documented log export")
    days = ev.get("patch_days")
    if isinstance(days, bool) or not isinstance(days, (int, float)):
        out.append("[PATCH] no critical-patch commitment")
    elif days > rules["patch_days_max"]:
        out.append(f"[PATCH] critical patches in {days:g} days, limit "
                   f"{rules['patch_days_max']:g}")
    return out


def eligibility(bid: dict, rules: dict) -> list[str]:
    """Return the reasons a bid is not eligible; empty means eligible."""
    if bid["origin"] == "foreign":
        return ["foreign bidder"]
    reasons = []
    if bid["local_share"] < rules["local_share_min"]:
        reasons.append(f"local share {bid['local_share']:.0%} below "
                       f"{rules['local_share_min']:.0%}")
    if bid["local_content"] <= rules["local_content_min"]:
        reasons.append(f"local content {bid['local_content']:.0%} not "
                       f"above {rules['local_content_min']:.0%}")
    return reasons


def adjusted(price: float, margin: float) -> int:
    """Return price plus margin, rounded half up to a whole unit."""
    value = Decimal(str(price)) * (1 + Decimal(str(margin)))
    return int(value.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def evaluate(data: dict) -> list[dict]:
    """Return one result per bid, in input order."""
    rules, bid_date = data["rules"], data["tender"]["bid_date"]
    results = []
    for bid in data["bids"]:
        findings = floor_findings(bid, rules, bid_date)
        reasons = eligibility(bid, rules)
        price = int(Decimal(str(bid["price"])).quantize(
            Decimal(1), rounding=ROUND_HALF_UP))
        results.append({
            "bid": bid, "findings": findings, "reasons": reasons,
            "price": price,
            "evaluated": None if findings else (
                price if not reasons
                else adjusted(bid["price"], rules["preference_margin"])),
        })
    return results


def award(results: list[dict], key: str) -> dict | None:
    """Return the responsive result with the lowest value of key."""
    live = [r for r in results if not r["findings"]]
    if not live:
        return None
    return min(live, key=lambda r: (r[key], r["price"], r["bid"]["id"]))


def report(data: dict, results: list[dict]) -> list[str]:
    """Return the report lines."""
    tender, rules = data["tender"], data["rules"]
    lines = [f"Tender {tender['id']}: {tender['title']}",
             f"Bid date {tender['bid_date']}; preference margin "
             f"{rules['preference_margin']:.0%}; prices in price units",
             ""]
    for res in results:
        bid = res["bid"]
        lines.append(f"{bid['id']:<4}{bid['bidder']:<38}{bid['origin']:<8}"
                     f"price {res['price']:>11,}")
        if res["findings"]:
            lines.append("    assurance floor: FAIL")
            lines += [f"      {item}" for item in res["findings"]]
        else:
            lines.append("    assurance floor: pass")
        if res["reasons"]:
            lines.append("    preference: not eligible ("
                         + "; ".join(res["reasons"]) + ")")
        else:
            lines.append(f"    preference: eligible (local share "
                         f"{bid['local_share']:.0%}, local content "
                         f"{bid['local_content']:.0%})")
        if res["evaluated"] is None:
            lines.append("    evaluated: not compared (failed the floor)")
        else:
            lines.append(f"    evaluated: {res['evaluated']:,}")
    lines.append("")
    with_pref = award(results, "evaluated")
    without = award(results, "price")
    failed = sum(1 for r in results if r["findings"])
    if with_pref is None or without is None:
        lines.append("Award: none; no bid cleared the assurance floor.")
    else:
        lines.append(f"Award with preference:    {with_pref['bid']['id']} "
                     f"at {with_pref['price']:,}")
        lines.append(f"Award without preference: {without['bid']['id']} "
                     f"at {without['price']:,}")
        cost = with_pref["price"] - without["price"]
        share = Decimal(cost * 100) / Decimal(without["price"])
        share = share.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
        lines.append(f"Cost of preference: {cost:,} ({share}% above the "
                     f"lowest responsive price)")
    lines.append(f"Summary: {len(results)} bids; "
                 f"{len(results) - failed} cleared the floor, "
                 f"{failed} failed it.")
    return lines


def main(argv: list[str]) -> int:
    """Run the check and return the exit code."""
    if len(argv) != 2:
        print("usage: preference_check.py TENDER.json", file=sys.stderr)
        return 2
    try:
        data = load(argv[1])
        results = evaluate(data)
    except InputError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    for line in report(data, results):
        print(line)
    return 1 if any(r["findings"] for r in results) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
