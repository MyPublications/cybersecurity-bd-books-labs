#!/usr/bin/env python3
"""STRIDE-per-element threat-model checker for a data flow diagram (DFD).

Reads a DFD described in JSON and:

1. checks two DFD construction rules from Hernan et al. (MSDN Magazine, 2006):
   every data flow must have a process at one end, and every data store must
   be both written and read (no "magic" sources or sinks);
2. enumerates threats with the STRIDE-per-element chart from the same
   article (Figure 5, "Threats Affecting Elements");
3. flags data flows that cross a trust boundary (their endpoints sit in
   different trust zones) without both authentication and encryption;
4. measures how many enumerated threats have an implemented mitigation.

Standard library only. Exit codes: 0 = no findings, 1 = findings reported,
2 = invalid input.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

STRIDE = ("S", "T", "R", "I", "D", "E")
STRIDE_NAMES = {
    "S": "Spoofing",
    "T": "Tampering",
    "R": "Repudiation",
    "I": "Information disclosure",
    "D": "Denial of service",
    "E": "Elevation of privilege",
}
# Hernan, Lambert, Ostwald and Shostack (2006), Figure 5.
THREATS_BY_TYPE: dict[str, tuple[str, ...]] = {
    "data_flow": ("T", "I", "D"),
    "data_store": ("T", "I", "D"),
    "process": ("S", "T", "R", "I", "D", "E"),
    "interactor": ("S", "R"),
}
NODE_TYPES = ("process", "data_store", "interactor")
MITIGATION_STATUSES = ("implemented", "planned")


class ModelError(ValueError):
    """Raised when the DFD file is invalid."""


def load_model(raw: dict) -> tuple[dict[str, dict], dict[str, dict]]:
    """Return (nodes, flows) keyed by element id after validation."""
    try:
        nodes = {n["id"]: n for n in raw["nodes"]}
        flows = {f["id"]: f for f in raw["flows"]}
    except (KeyError, TypeError) as exc:
        raise ModelError(f"missing nodes/flows or element id: {exc}") from exc
    if set(nodes) & set(flows):
        raise ModelError("element ids must be unique across nodes and flows")
    for nid, node in nodes.items():
        if node.get("type") not in NODE_TYPES:
            raise ModelError(f"{nid}: type must be one of {NODE_TYPES}")
        if not node.get("zone"):
            raise ModelError(f"{nid}: zone is required")
    for fid, flow in flows.items():
        for end in ("source", "target"):
            if flow.get(end) not in nodes:
                raise ModelError(f"{fid}: unknown {end} {flow.get(end)!r}")
        if flow["source"] == flow["target"]:
            raise ModelError(f"{fid}: source and target must differ")
    return nodes, flows


def rule_violations(nodes: dict[str, dict], flows: dict[str, dict]) -> list[str]:
    """DFD construction rules (Hernan et al., 2006)."""
    problems: list[str] = []
    for fid, flow in flows.items():
        types = {nodes[flow["source"]]["type"], nodes[flow["target"]]["type"]}
        if "process" not in types:
            problems.append(f"{fid}: data moves without a process "
                            f"({flow['source']} -> {flow['target']})")
    for nid, node in nodes.items():
        if node["type"] != "data_store":
            continue
        written = any(f["target"] == nid for f in flows.values())
        read = any(f["source"] == nid for f in flows.values())
        if not written:
            problems.append(f"{nid}: data store is never written (magic source)")
        if not read:
            problems.append(f"{nid}: data store is never read (magic sink)")
    return problems


def element_type(eid: str, nodes: dict[str, dict]) -> str:
    return nodes[eid]["type"] if eid in nodes else "data_flow"


def enumerate_threats(nodes: dict[str, dict], flows: dict[str, dict]) -> list[tuple[str, str]]:
    """(element id, STRIDE letter) pairs in element order."""
    threats: list[tuple[str, str]] = []
    for eid in list(nodes) + list(flows):
        for letter in THREATS_BY_TYPE[element_type(eid, nodes)]:
            threats.append((eid, letter))
    return threats


def crossing_flows(nodes: dict[str, dict], flows: dict[str, dict]) -> list[str]:
    return [fid for fid, f in flows.items()
            if nodes[f["source"]]["zone"] != nodes[f["target"]]["zone"]]


def unprotected(flow: dict) -> bool:
    return not (flow.get("authenticated") is True and flow.get("encrypted") is True)


def mitigation_lookup(raw: dict, threats: list[tuple[str, str]]) -> dict[tuple[str, str], dict]:
    """Validate mitigations; every entry must match an enumerated threat."""
    valid = set(threats)
    table: dict[tuple[str, str], dict] = {}
    for eid, per_letter in raw.get("mitigations", {}).items():
        for letter, entry in per_letter.items():
            if (eid, letter) not in valid:
                raise ModelError(f"mitigation {eid}/{letter} matches no "
                                 f"STRIDE-per-element threat")
            if entry.get("status") not in MITIGATION_STATUSES:
                raise ModelError(f"mitigation {eid}/{letter}: status must be "
                                 f"one of {MITIGATION_STATUSES}")
            table[(eid, letter)] = entry
    return table


def label(eid: str, nodes: dict[str, dict], flows: dict[str, dict]) -> str:
    if eid in nodes:
        return nodes[eid]["name"]
    f = flows[eid]
    return f"{nodes[f['source']]['name']} -> {nodes[f['target']]['name']}"


def run(raw: dict) -> tuple[list[str], bool]:
    nodes, flows = load_model(raw)
    threats = enumerate_threats(nodes, flows)
    mitigations = mitigation_lookup(raw, threats)
    problems = rule_violations(nodes, flows)
    crossings = crossing_flows(nodes, flows)
    zones = sorted({n["zone"] for n in nodes.values()})

    rule = "-" * 70
    lines = [f"DFD {raw.get('model_id', '?')} | {len(nodes)} nodes, {len(flows)} "
             f"flows | {len(zones)} trust zones", rule]
    lines.append("Rule check: OK" if not problems else
                 f"Rule check: {len(problems)} problem(s)")
    lines += [f"  - {p}" for p in problems]

    counts = {s: sum(1 for _, x in threats if x == s) for s in STRIDE}
    lines.append(f"STRIDE-per-element threats: {len(threats)} ("
                 + ", ".join(f"{s} {counts[s]}" for s in STRIDE) + ")")
    done = [t for t in threats if mitigations.get(t, {}).get("status") == "implemented"]
    lines.append(f"Implemented mitigations: {len(done)}/{len(threats)} "
                 f"({len(done) / len(threats):.1%})")

    lines.append(f"Trust-boundary crossings: {len(crossings)}")
    exposed: list[str] = []
    for fid in crossings:
        f = flows[fid]
        flag = "  <- UNPROTECTED" if unprotected(f) else ""
        if flag:
            exposed.append(fid)
        lines.append(
            f"  {fid} {label(fid, nodes, flows)} "
            f"[{nodes[f['source']]['zone']} -> {nodes[f['target']]['zone']}] "
            f"auth={'yes' if f.get('authenticated') is True else 'NO'} "
            f"enc={'yes' if f.get('encrypted') is True else 'NO'}{flag}")

    open_threats = [t for t in threats if t not in done]
    crossing_set = set(crossings)
    open_threats.sort(key=lambda t: (t[0] not in crossing_set, threats.index(t)))
    lines.append(f"Open threats: {len(open_threats)} (boundary-crossing flows first)")
    for eid, letter in open_threats:
        entry = mitigations.get((eid, letter))
        note = f" [planned: {entry['control']}]" if entry else ""
        lines.append(f"  {eid:<3} {letter} {STRIDE_NAMES[letter]:<22} "
                     f"{label(eid, nodes, flows)}{note}")

    findings = bool(problems or exposed or open_threats)
    lines.append(rule)
    lines.append("Result: FINDINGS REPORTED" if findings else "Result: NO FINDINGS")
    return lines, findings


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: threat_model.py DFD_FILE.json", file=sys.stderr)
        return 2
    try:
        raw = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
        lines, findings = run(raw)
    except (OSError, json.JSONDecodeError, ModelError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print("\n".join(lines))
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
