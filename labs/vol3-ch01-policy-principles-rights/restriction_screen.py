#!/usr/bin/env python3
"""Screen draft provisions that restrict expression (teaching model).

Reads a JSON file that describes the provisions of a draft instrument and
runs each provision that restricts freedom of expression through seven
screens drawn from international sources:

LAW           undefined key terms or unfettered discretion
              (UN Human Rights Committee, General Comment 34, para 25)
AIM           an aim outside ICCPR article 19(3), or no aim stated
              (ICCPR art. 19(3); General Comment 34, para 22)
SCOPE         a measure aimed at a whole site, service or network rather
              than specific content (General Comment 34, para 43)
OVERSIGHT     an executive decision with no independent review, or review
              later than the policy maximum (OHCHR technical note on the
              Digital Security Act, 2022, para 17)
DEFAMATION    imprisonment for defamation (General Comment 34, para 47)
BLASPHEMY     an offence of insulting religion that does not require
              incitement (General Comment 34, para 48; ICCPR art. 20(2))
TRANSPARENCY  a power whose use is not publicly reported (OECD
              Recommendation on Digital Security Risk Management, 2022,
              principle 3)

Provisions that restrict other rights are listed as "not screened". The
screens flag questions for a drafter; they are not a legal opinion, and
necessity and proportionality still need human judgement.

Standard library only. Exit codes: 0 = no findings, 1 = findings,
2 = invalid input.
"""
from __future__ import annotations

import json
import sys
import textwrap
from pathlib import Path

WIDTH = 78
PERMITTED_AIMS = (
    "rights_or_reputations_of_others",
    "national_security",
    "public_order",
    "public_health",
    "public_morals",
)
KINDS = ("offence", "power")
RIGHTS = ("expression", "privacy", "other")
DISCRETION = ("bounded", "unfettered")
SCOPES = ("content", "site", "service", "network")
DECIDERS = ("executive", "court", "independent_body")
CATEGORIES = ("defamation", "religious_insult", "incitement", "other")

SRC_LAW = "GC34 para 25"
SRC_AIM = "ICCPR 19(3); GC34 para 22"
SRC_SCOPE = "GC34 para 43"
SRC_OVERSIGHT = "OHCHR DSA note para 17"
SRC_DEFAMATION = "GC34 para 47"
SRC_BLASPHEMY = "GC34 para 48; ICCPR 20(2)"
SRC_TRANSPARENCY = "OECD/LEGAL/0479 principle 3"


class ScreenError(ValueError):
    """Raised when the input cannot be screened."""


def need(obj: dict, key: str, kind: type | tuple[type, ...]):
    if not isinstance(obj, dict):
        raise ScreenError(f"expected an object holding {key!r}")
    value = obj.get(key)
    if isinstance(value, bool) and kind is not bool:
        raise ScreenError(f"{key!r} is missing or has the wrong type")
    if not isinstance(value, kind):
        raise ScreenError(f"{key!r} is missing or has the wrong type")
    return value


def text(obj: dict, key: str) -> str:
    value = need(obj, key, str).strip()
    if not value:
        raise ScreenError(f"{key!r} must not be empty")
    return value


def choice(obj: dict, key: str, allowed: tuple[str, ...]) -> str:
    value = text(obj, key)
    if value not in allowed:
        raise ScreenError(f"{key!r} must be one of {', '.join(allowed)}")
    return value


def words(obj: dict, key: str) -> list[str]:
    items = need(obj, key, list)
    out = []
    for item in items:
        if not isinstance(item, str) or not item.strip():
            raise ScreenError(f"{key!r} must hold non-empty text items")
        out.append(item.strip())
    return out


def screen(p: dict, max_days: int) -> list[tuple[str, str, str]]:
    """Return (tag, message, source) findings for one provision."""
    out = []
    terms = words(p, "undefined_terms")
    if terms:
        out.append(("LAW", "undefined key term(s): " + ", ".join(terms),
                    SRC_LAW))
    if choice(p, "discretion", DISCRETION) == "unfettered":
        out.append(("LAW", "unfettered discretion for those applying it",
                    SRC_LAW))
    aims = words(p, "aims")
    if not aims:
        out.append(("AIM", "no aim stated", SRC_AIM))
    bad = [a for a in aims if a not in PERMITTED_AIMS]
    if bad:
        out.append(("AIM", "not an article 19(3) aim: " + ", ".join(bad),
                    SRC_AIM))
    if p["kind"] == "power":
        scope = choice(p, "scope", SCOPES)
        if scope != "content":
            out.append(("SCOPE", f"acts on a whole {scope}, not on "
                        "specific content", SRC_SCOPE))
        decider = choice(p, "decided_by", DECIDERS)
        days = p.get("review_days")
        if days is not None and (isinstance(days, bool)
                                 or not isinstance(days, int) or days < 0):
            raise ScreenError("'review_days' must be a whole number or null")
        if decider == "executive":
            if days is None:
                out.append(("OVERSIGHT", "executive decision with no "
                            "independent review", SRC_OVERSIGHT))
            elif days > max_days:
                out.append(("OVERSIGHT", f"independent review after {days} "
                            f"days; policy maximum is {max_days}",
                            SRC_OVERSIGHT))
        if not need(p, "public_reporting", bool):
            out.append(("TRANSPARENCY", "use of the power is not publicly "
                        "reported", SRC_TRANSPARENCY))
    else:
        category = choice(p, "category", CATEGORIES)
        years = need(p, "imprisonment_max_years", (int, float))
        if years < 0:
            raise ScreenError("'imprisonment_max_years' must not be negative")
        incitement = need(p, "requires_incitement", bool)
        if category == "defamation" and years > 0:
            out.append(("DEFAMATION", f"imprisonment of up to {years:g} "
                        "years for defamation", SRC_DEFAMATION))
        if category == "religious_insult" and not incitement:
            out.append(("BLASPHEMY", "punishes insult to religion without "
                        "requiring incitement", SRC_BLASPHEMY))
    return out


def evaluate(data: dict) -> tuple[str, list[dict]]:
    instrument = text(data, "instrument")
    policy = need(data, "policy", dict)
    max_days = need(policy, "max_review_days", int)
    if max_days < 0:
        raise ScreenError("'max_review_days' must not be negative")
    provisions = need(data, "provisions", list)
    if not provisions:
        raise ScreenError("'provisions' must not be empty")
    seen = set()
    results = []
    for p in provisions:
        pid = text(p, "id")
        if pid in seen:
            raise ScreenError(f"duplicate provision id {pid!r}")
        seen.add(pid)
        row = {"id": pid, "title": text(p, "title"),
               "kind": choice(p, "kind", KINDS),
               "right": choice(p, "right", RIGHTS), "findings": None}
        if row["right"] == "expression":
            row["findings"] = screen(p, max_days)
        results.append(row)
    return instrument, results


def wrap(line: str, indent: str) -> list[str]:
    return textwrap.wrap(line, WIDTH, initial_indent=indent,
                         subsequent_indent=indent + "    ")


def report(instrument: str, results: list[dict], max_days: int) -> str:
    lines = wrap(f"Restriction screen: {instrument}", "")
    lines += wrap("Teaching screen, not legal advice. Policy maximum for "
                  f"independent review: {max_days} days.", "")
    total = flagged = unscreened = 0
    for row in results:
        lines.append("")
        lines += wrap(f"{row['id']} {row['title']} ({row['kind']}, "
                      f"{row['right']})", "")
        if row["findings"] is None:
            unscreened += 1
            lines += wrap("not screened: this model screens expression "
                          "only", "  ")
            continue
        if not row["findings"]:
            lines += wrap("no findings", "  ")
            continue
        flagged += 1
        for tag, message, source in row["findings"]:
            total += 1
            lines += wrap(f"[{tag}] {message} ({source})", "  ")
    lines.append("")
    lines += wrap(f"Summary: {len(results)} provisions; "
                  f"{len(results) - unscreened} screened, {unscreened} not "
                  f"screened; {flagged} with findings; {total} findings.", "")
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: restriction_screen.py PROVISIONS.json", file=sys.stderr)
        return 2
    try:
        data = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
        instrument, results = evaluate(data)
        max_days = data["policy"]["max_review_days"]
    except (OSError, json.JSONDecodeError, ScreenError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(report(instrument, results, max_days))
    return 1 if any(r["findings"] for r in results) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
