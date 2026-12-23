#!/usr/bin/env python3
"""Release security gate for a CI/CD pipeline (teaching model).

Reads a release candidate described in JSON and:

1. computes CVSS v3.1 Base scores from vector strings with the FIRST
   specification's equations, metric values and Roundup function, and maps
   them to the optional qualitative scale (None/Low/Medium/High/Critical);
2. checks each SBOM component against the NTIA minimum data fields and
   lists "known unknowns" (dependencies not affirmed complete);
3. derives an indicative SLSA v1.2 Build level from three build facts;
4. applies the gate policy in the input file and prints PASS or FAIL.

The policy thresholds (EPSS cut-off, which rules allow exceptions) are the
input's own choices; FIRST, NTIA and SLSA do not prescribe them.

Standard library only. Exit codes: 0 = PASS, 1 = FAIL, 2 = invalid input.
"""
from __future__ import annotations

import json
import math
import sys
from datetime import date
from pathlib import Path

# FIRST CVSS v3.1 specification, Section 7.4, Table 16.
WEIGHTS: dict[str, dict[str, float]] = {
    "AV": {"N": 0.85, "A": 0.62, "L": 0.55, "P": 0.2},
    "AC": {"L": 0.77, "H": 0.44},
    "UI": {"N": 0.85, "R": 0.62},
    "C": {"H": 0.56, "L": 0.22, "N": 0.0},
    "I": {"H": 0.56, "L": 0.22, "N": 0.0},
    "A": {"H": 0.56, "L": 0.22, "N": 0.0},
}
PR_WEIGHTS = {"U": {"N": 0.85, "L": 0.62, "H": 0.27},
              "C": {"N": 0.85, "L": 0.68, "H": 0.5}}
BASE_KEYS = ("AV", "AC", "PR", "UI", "S", "C", "I", "A")
OTHER_KEYS = {"E", "RL", "RC", "CR", "IR", "AR",
              "MAV", "MAC", "MPR", "MUI", "MS", "MC", "MI", "MA"}
NTIA_FIELDS = ("supplier", "name", "version", "unique_id", "depends_on")
TOOLS = ("sast", "dast", "sca", "secrets")


class GateError(ValueError):
    """Raised when the release file cannot be evaluated."""


def roundup(value: float) -> float:
    """CVSS v3.1 Appendix A: smallest one-decimal number >= value."""
    int_input = round(value * 100000)
    if int_input % 10000 == 0:
        return int_input / 100000.0
    return (math.floor(int_input / 10000) + 1) / 10.0


def parse_vector(vector: str) -> dict[str, str]:
    parts = vector.split("/")
    if parts[0] != "CVSS:3.1":
        raise GateError(f"{vector!r}: must start with 'CVSS:3.1/'")
    metrics: dict[str, str] = {}
    for part in parts[1:]:
        key, sep, val = part.partition(":")
        if not sep or key in metrics:
            raise GateError(f"{vector!r}: bad or repeated metric {part!r}")
        if key not in BASE_KEYS and key not in OTHER_KEYS:
            raise GateError(f"{vector!r}: unknown metric {key!r}")
        metrics[key] = val
    missing = [k for k in BASE_KEYS if k not in metrics]
    if missing:
        raise GateError(f"{vector!r}: missing base metric(s) {', '.join(missing)}")
    if metrics["S"] not in ("U", "C"):
        raise GateError(f"{vector!r}: S must be U or C")
    for key in BASE_KEYS:
        table = PR_WEIGHTS["U"] if key == "PR" else WEIGHTS.get(key, {"U": 0, "C": 0})
        if metrics[key] not in table:
            raise GateError(f"{vector!r}: invalid value {key}:{metrics[key]}")
    return metrics


def base_score(vector: str) -> float:
    """CVSS v3.1 Base score (Section 7.1); Temporal/Environmental ignored."""
    m = parse_vector(vector)
    changed = m["S"] == "C"
    iss = 1 - ((1 - WEIGHTS["C"][m["C"]]) * (1 - WEIGHTS["I"][m["I"]])
               * (1 - WEIGHTS["A"][m["A"]]))
    if changed:
        impact = 7.52 * (iss - 0.029) - 3.25 * (iss - 0.02) ** 15
    else:
        impact = 6.42 * iss
    exploitability = (8.22 * WEIGHTS["AV"][m["AV"]] * WEIGHTS["AC"][m["AC"]]
                      * PR_WEIGHTS[m["S"]][m["PR"]] * WEIGHTS["UI"][m["UI"]])
    if impact <= 0:
        return 0.0
    if changed:
        return roundup(min(1.08 * (impact + exploitability), 10))
    return roundup(min(impact + exploitability, 10))


def severity(score: float) -> str:
    """CVSS v3.1 Section 5, Table 14 (optional qualitative scale)."""
    if score == 0.0:
        return "None"
    if score < 4.0:
        return "Low"
    if score < 7.0:
        return "Medium"
    if score < 9.0:
        return "High"
    return "Critical"


def sbom_gaps(sbom: dict) -> tuple[list[str], list[str]]:
    """NTIA minimum data fields per component, plus known unknowns."""
    gaps = [f"SBOM {field} missing" for field in ("author", "timestamp")
            if not sbom.get(field)]
    unknowns: list[str] = []
    names = {c.get("name") for c in sbom.get("components", [])}
    for comp in sbom.get("components", []):
        cid = comp.get("name") or "?"
        missing = [f for f in NTIA_FIELDS if f not in comp
                   or comp[f] in (None, "") or (f != "depends_on" and comp[f] == [])]
        if missing:
            gaps.append(f"{cid}: missing {', '.join(missing)}")
        for dep in comp.get("depends_on") or []:
            if dep not in names:
                gaps.append(f"{cid}: depends_on {dep!r} not listed in SBOM")
        if comp.get("dependencies_complete") is not True:
            unknowns.append(cid)
    return gaps, unknowns


def slsa_build_level(build: dict) -> int:
    """Indicative SLSA v1.2 Build level from three facts (not a conformance test)."""
    if build.get("provenance") not in ("unsigned", "signed"):
        return 0
    if not (build.get("provenance") == "signed" and build.get("hosted_platform") is True):
        return 1
    if build.get("isolated_runs") is True and build.get("signing_key_isolated") is True:
        return 3
    return 2


def load(raw: dict) -> tuple[dict, list[dict], dict, date]:
    for key in ("release", "policy", "sbom", "build", "findings", "as_of"):
        if key not in raw:
            raise GateError(f"missing top-level key {key!r}")
    try:
        as_of = date.fromisoformat(raw["as_of"])
        exceptions = {e["finding"]: (date.fromisoformat(e["expires"]), e["approver"])
                      for e in raw.get("exceptions", [])}
    except (KeyError, TypeError, ValueError) as exc:
        raise GateError(f"bad date or exception entry: {exc}") from exc
    ids = set()
    for f in raw["findings"]:
        if f.get("id") in ids or f.get("tool") not in TOOLS:
            raise GateError(f"finding {f.get('id')!r}: duplicate id or unknown tool")
        ids.add(f["id"])
        if f["tool"] != "secrets" and "cvss" not in f:
            raise GateError(f"finding {f['id']!r}: needs a 'cvss' vector")
    unknown = set(exceptions) - ids
    if unknown:
        raise GateError(f"exception for unknown finding(s): {', '.join(sorted(unknown))}")
    return raw["policy"], raw["findings"], exceptions, as_of


def decide(f: dict, policy: dict, kev: set[str], exc: tuple | None,
           as_of: date) -> tuple[str, str]:
    """Return (decision, reason) for one finding under the input policy."""
    if f["tool"] == "secrets":
        return "BLOCK", "secret in code: rotate it; no exception allowed"
    if f.get("cve") in kev:
        return "BLOCK", "listed in KEV catalog; no exception allowed"
    score = base_score(f["cvss"])
    epss = float(f.get("epss", 0.0))
    if score >= policy["block_cvss_at_or_above"]:
        rule = f"CVSS {score} >= {policy['block_cvss_at_or_above']}"
    elif score >= policy["epss_rule_min_cvss"] and epss >= policy["block_epss_at_or_above"]:
        rule = (f"CVSS {score} with EPSS {epss:.2f} >= "
                f"{policy['block_epss_at_or_above']:.2f}")
    elif score >= policy["warn_cvss_at_or_above"]:
        return "WARN", f"CVSS {score}; fix within SLA"
    else:
        return "TRACK", f"CVSS {score}; backlog"
    if exc is None:
        return "BLOCK", rule
    expires, approver = exc
    if expires < as_of:
        return "BLOCK", f"{rule}; exception expired {expires.isoformat()}"
    return "WAIVED", f"{rule}; exception by {approver} until {expires.isoformat()}"


def run(raw: dict) -> tuple[list[str], bool]:
    policy, findings, exceptions, as_of = load(raw)
    kev = {entry["cveID"] for entry in raw.get("kev_catalog", [])}
    rel = raw["release"]
    rule = "-" * 72
    lines = [f"Release {rel.get('name', '?')} {rel.get('version', '?')} | "
             f"as of {as_of.isoformat()} | {len(findings)} findings", rule]

    blocked: list[str] = []
    lines.append(f"{'ID':<4} {'TOOL':<7} {'CVE':<15} {'SCORE':>5} {'SEVERITY':<9} "
                 f"{'EPSS':>5}  DECISION")
    for f in findings:
        decision, reason = decide(f, policy, kev, exceptions.get(f["id"]), as_of)
        if decision == "BLOCK":
            blocked.append(f["id"])
        if f["tool"] == "secrets":
            score_txt, sev, epss_txt = "-", "-", "-"
        else:
            s = base_score(f["cvss"])
            score_txt, sev = f"{s:.1f}", severity(s)
            epss_txt = f"{float(f['epss']):.2f}" if "epss" in f else "-"
        lines.append(f"{f['id']:<4} {f['tool']:<7} {f.get('cve', '-'):<15} "
                     f"{score_txt:>5} {sev:<9} {epss_txt:>5}  {decision}: {reason}")

    gaps, unknowns = sbom_gaps(raw["sbom"])
    comps = raw["sbom"].get("components", [])
    lines.append(rule)
    lines.append(f"SBOM: {len(comps)} components, {len(gaps)} NTIA field gap(s), "
                 f"{len(unknowns)} known unknown(s)")
    lines += [f"  - {g}" for g in gaps]
    if unknowns:
        lines.append(f"  known unknowns (dependencies not affirmed complete): "
                     f"{', '.join(unknowns)}")

    level = slsa_build_level(raw["build"])
    need = int(policy["min_slsa_build_level"])
    lines.append(f"SLSA Build level (indicative): L{level}; policy requires L{need}")

    reasons = [f"{len(blocked)} blocking finding(s): {', '.join(blocked)}"] if blocked else []
    if gaps and policy.get("require_complete_sbom") is True:
        reasons.append(f"SBOM incomplete ({len(gaps)} gap(s))")
    if level < need:
        reasons.append(f"SLSA Build L{level} below required L{need}")
    lines.append(rule)
    lines.append("Gate: FAIL" if reasons else "Gate: PASS")
    lines += [f"  - {r}" for r in reasons]
    return lines, bool(reasons)


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: security_gate.py RELEASE_FILE.json", file=sys.stderr)
        return 2
    try:
        raw = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
        lines, failed = run(raw)
    except (OSError, json.JSONDecodeError, KeyError, TypeError, GateError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print("\n".join(lines))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
