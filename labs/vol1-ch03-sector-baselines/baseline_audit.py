#!/usr/bin/env python3
"""Read-Only Local Linux Cyber-Hygiene Baseline Auditor (Vol. 1, Ch. 3).

Checks five operational hygiene controls mapped to Bangladesh Bank CSF v1.0,
NIST SP 1300, and BGD e-GOV CIRT server-hardening guidance, then computes a
weighted baseline compliance score (S_baseline). Uses Python stdlib only.
"""

from __future__ import annotations

import os
import re
import stat
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class CheckResult:
    control_id: str
    name: str
    weight: float
    status: str  # PASS, WARN, FAIL
    score: float  # 1.0, 0.5, 0.0
    detail: str


def check_ssh_hardening() -> CheckResult:
    cfg = Path("/etc/ssh/sshd_config")
    if not cfg.exists():
        return CheckResult(
            "HYG-01",
            "SSH Hardening (Root/Password)",
            3.0,
            "PASS",
            1.0,
            "OpenSSH server config absent (sshd not installed)",
        )
    try:
        text = cfg.read_text(encoding="utf-8", errors="ignore")
    except PermissionError:
        return CheckResult(
            "HYG-01",
            "SSH Hardening (Root/Password)",
            3.0,
            "WARN",
            0.5,
            "Cannot read /etc/ssh/sshd_config without elevated privileges",
        )

    active_lines = [
        line.strip()
        for line in text.splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]
    root_no = any(re.match(r"^PermitRootLogin\s+no\b", l, re.I) for l in active_lines)
    pw_no = any(
        re.match(r"^PasswordAuthentication\s+no\b", l, re.I) for l in active_lines
    )
    if root_no and pw_no:
        return CheckResult(
            "HYG-01",
            "SSH Hardening (Root/Password)",
            3.0,
            "PASS",
            1.0,
            "PermitRootLogin=no and PasswordAuthentication=no",
        )
    if root_no or pw_no:
        return CheckResult(
            "HYG-01",
            "SSH Hardening (Root/Password)",
            3.0,
            "WARN",
            0.5,
            f"Partial hardening (PermitRootLogin=no:{root_no}, PasswordAuth=no:{pw_no})",
        )
    return CheckResult(
        "HYG-01",
        "SSH Hardening (Root/Password)",
        3.0,
        "FAIL",
        0.0,
        "Neither PermitRootLogin=no nor PasswordAuthentication=no set explicitly",
    )


def check_no_telnet_listener() -> CheckResult:
    telnet_listening = False
    for proc_file in (Path("/proc/net/tcp"), Path("/proc/net/tcp6")):
        if not proc_file.exists():
            continue
        for line in proc_file.read_text(encoding="utf-8", errors="ignore").splitlines()[1:]:
            parts = line.split()
            if len(parts) < 4:
                continue
            local_port_hex = parts[1].split(":")[-1]
            state = parts[3]
            # 0x0017 == port 23 (Telnet), state 0A == TCP_LISTEN
            if int(local_port_hex, 16) == 23 and state == "0A":
                telnet_listening = True
    if telnet_listening:
        return CheckResult(
            "HYG-02",
            "No Unencrypted Telnet (TCP/23)",
            3.0,
            "FAIL",
            0.0,
            "Active listener detected on TCP port 23 (Telnet)",
        )
    return CheckResult(
        "HYG-02",
        "No Unencrypted Telnet (TCP/23)",
        3.0,
        "PASS",
        1.0,
        "No listener on TCP port 23",
    )


def check_time_sync() -> CheckResult:
    try:
        proc = subprocess.run(
            ["timedatectl", "show", "-p", "NTPSynchronized", "--value"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except FileNotFoundError:
        return CheckResult(
            "HYG-03",
            "Clock Synchronization (NTP)",
            2.0,
            "WARN",
            0.5,
            "timedatectl not available in this environment",
        )
    val = proc.stdout.strip().lower()
    if proc.returncode == 0 and val == "yes":
        return CheckResult(
            "HYG-03",
            "Clock Synchronization (NTP)",
            2.0,
            "PASS",
            1.0,
            "NTPSynchronized=yes",
        )
    return CheckResult(
        "HYG-03",
        "Clock Synchronization (NTP)",
        2.0,
        "WARN",
        0.5,
        f"NTP sync not confirmed (stdout={val or 'empty'}, rc={proc.returncode})",
    )


def check_ssh_key_permissions() -> CheckResult:
    ssh_dir = Path.home() / ".ssh"
    if not ssh_dir.exists():
        return CheckResult(
            "HYG-04",
            "SSH Directory & Key Permissions",
            2.0,
            "PASS",
            1.0,
            "~/.ssh directory not present",
        )
    issues: list[str] = []
    dir_mode = stat.S_IMODE(os.stat(ssh_dir).st_mode)
    if dir_mode & 0o077:
        issues.append(f"~/.ssh mode {oct(dir_mode)} (expected 0o700)")
    auth_keys = ssh_dir / "authorized_keys"
    if auth_keys.exists():
        key_mode = stat.S_IMODE(os.stat(auth_keys).st_mode)
        if key_mode & 0o077:
            issues.append(f"authorized_keys mode {oct(key_mode)} (expected 0o600)")
    if issues:
        return CheckResult(
            "HYG-04",
            "SSH Directory & Key Permissions",
            2.0,
            "FAIL",
            0.0,
            "; ".join(issues),
        )
    return CheckResult(
        "HYG-04",
        "SSH Directory & Key Permissions",
        2.0,
        "PASS",
        1.0,
        f"~/.ssh mode {oct(dir_mode)} is owner-only",
    )


def check_unattended_upgrades() -> CheckResult:
    cfg = Path("/etc/apt/apt.conf.d/20auto-upgrades")
    if not cfg.exists():
        return CheckResult(
            "HYG-05",
            "Automated Security Updates",
            2.0,
            "WARN",
            0.5,
            "/etc/apt/apt.conf.d/20auto-upgrades not found",
        )
    text = cfg.read_text(encoding="utf-8", errors="ignore")
    enabled = bool(re.search(r'Unattended-Upgrade\s+"1"', text))
    if enabled:
        return CheckResult(
            "HYG-05",
            "Automated Security Updates",
            2.0,
            "PASS",
            1.0,
            'APT::Periodic::Unattended-Upgrade "1" enabled',
        )
    return CheckResult(
        "HYG-05",
        "Automated Security Updates",
        2.0,
        "FAIL",
        0.0,
        "Unattended-Upgrade is not enabled in 20auto-upgrades",
    )


def main() -> int:
    results = [
        check_ssh_hardening(),
        check_no_telnet_listener(),
        check_time_sync(),
        check_ssh_key_permissions(),
        check_unattended_upgrades(),
    ]

    total_weight = sum(r.weight for r in results)
    weighted_score = sum(r.weight * r.score for r in results) / total_weight * 100.0

    header = f"{'ID':<6} | {'Control':<32} | {'Wt':>3} | {'Status':<4} | {'Detail'}"
    print(header)
    print("-" * 92)
    for r in results:
        print(
            f"{r.control_id:<6} | {r.name:<32} | {r.weight:>3.0f} | {r.status:<4} | {r.detail}"
        )
    print("-" * 92)
    print(f"Weighted Baseline Compliance Score (S_baseline): {weighted_score:.1f}%")
    return 0


if __name__ == "__main__":
    sys.exit(main())
