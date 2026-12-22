#!/usr/bin/env python3
"""Unit tests for baseline_audit.py using substituted inputs.

The tests never touch the host's real configuration: file reads are redirected
to temporary files, /proc/net/tcp content is simulated, and subprocess calls
are replaced. Run from this directory with:

    python3 -m unittest test_baseline_audit -v
"""

from __future__ import annotations

import importlib.util
import io
import os
import pathlib
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from types import SimpleNamespace
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("baseline_audit", HERE / "baseline_audit.py")
ba = importlib.util.module_from_spec(_spec)
sys.modules["baseline_audit"] = ba
_spec.loader.exec_module(ba)

RealPath = pathlib.Path
SSHD_CONFIG = "/etc/ssh/sshd_config"
AUTO_UPGRADES = "/etc/apt/apt.conf.d/20auto-upgrades"
MISSING = "/nonexistent/baseline-audit-test"


def redirect_path(target: str, replacement: str):
    """Make baseline_audit.Path(target) open `replacement` instead."""

    def fake(path):
        return RealPath(replacement if str(path) == target else path)

    return mock.patch.object(ba, "Path", side_effect=fake)


def write_temp(text: str) -> str:
    handle = tempfile.NamedTemporaryFile("w", delete=False, suffix=".conf")
    handle.write(text)
    handle.close()
    return handle.name


class SshHardeningTests(unittest.TestCase):
    def run_check(self, text: str | None):
        path = MISSING if text is None else write_temp(text)
        try:
            with redirect_path(SSHD_CONFIG, path):
                return ba.check_ssh_hardening()
        finally:
            if text is not None:
                os.unlink(path)

    def test_both_settings_no_passes(self):
        self.assertEqual(
            self.run_check("PermitRootLogin no\nPasswordAuthentication no\n").status, "PASS"
        )

    def test_keywords_are_case_insensitive_and_indentation_tolerant(self):
        text = "   permitrootlogin NO\n\tPASSWORDAUTHENTICATION No\n"
        self.assertEqual(self.run_check(text).status, "PASS")

    def test_only_root_login_disabled_warns(self):
        self.assertEqual(self.run_check("PermitRootLogin no\n").status, "WARN")

    def test_commented_settings_fail(self):
        text = "#PermitRootLogin no\n#PasswordAuthentication no\n"
        self.assertEqual(self.run_check(text).status, "FAIL")

    def test_include_line_alone_is_not_followed(self):
        text = "Include /etc/ssh/sshd_config.d/*.conf\n"
        self.assertEqual(self.run_check(text).status, "FAIL")

    def test_prohibit_password_is_not_treated_as_no(self):
        text = "PermitRootLogin prohibit-password\nPasswordAuthentication no\n"
        self.assertEqual(self.run_check(text).status, "WARN")

    def test_missing_config_passes_vacuously(self):
        result = self.run_check(None)
        self.assertEqual(result.status, "PASS")
        self.assertIn("not installed", result.detail)


class TelnetListenerTests(unittest.TestCase):
    HEADER = "  sl  local_address rem_address   st tx_queue rx_queue\n"

    def run_check(self, rows: str):
        content = self.HEADER + rows
        with mock.patch.object(pathlib.Path, "exists", return_value=True), mock.patch.object(
            pathlib.Path, "read_text", return_value=content
        ):
            return ba.check_no_telnet_listener()

    def test_listener_on_port_23_fails(self):
        row = "   0: 00000000:0017 00000000:0000 0A 00000000:00000000\n"
        self.assertEqual(self.run_check(row).status, "FAIL")

    def test_other_listening_port_passes(self):
        row = "   0: 0100007F:1F90 00000000:0000 0A 00000000:00000000\n"
        self.assertEqual(self.run_check(row).status, "PASS")

    def test_port_23_in_non_listen_state_passes(self):
        row = "   0: 00000000:0017 00000000:0000 01 00000000:00000000\n"
        self.assertEqual(self.run_check(row).status, "PASS")


class TimeSyncTests(unittest.TestCase):
    def run_check(self, **kwargs):
        with mock.patch.object(ba.subprocess, "run", **kwargs):
            return ba.check_time_sync()

    def test_synchronized_passes(self):
        result = self.run_check(return_value=SimpleNamespace(stdout="yes\n", returncode=0))
        self.assertEqual(result.status, "PASS")

    def test_not_synchronized_warns(self):
        result = self.run_check(return_value=SimpleNamespace(stdout="no\n", returncode=0))
        self.assertEqual(result.status, "WARN")

    def test_missing_timedatectl_warns(self):
        self.assertEqual(self.run_check(side_effect=FileNotFoundError).status, "WARN")


class SshDirectoryPermissionTests(unittest.TestCase):
    def run_check(self, dir_mode=None, key_mode=None):
        with tempfile.TemporaryDirectory() as home:
            if dir_mode is not None:
                ssh_dir = RealPath(home) / ".ssh"
                ssh_dir.mkdir()
                if key_mode is not None:
                    key_file = ssh_dir / "authorized_keys"
                    key_file.write_text("ssh-ed25519 AAAA test\n")
                    os.chmod(key_file, key_mode)
                os.chmod(ssh_dir, dir_mode)
            with mock.patch.object(pathlib.Path, "home", return_value=RealPath(home)):
                return ba.check_ssh_key_permissions()

    def test_owner_only_passes(self):
        self.assertEqual(self.run_check(0o700, 0o600).status, "PASS")

    def test_group_readable_directory_fails(self):
        self.assertEqual(self.run_check(0o750, 0o600).status, "FAIL")

    def test_world_readable_authorized_keys_fails(self):
        self.assertEqual(self.run_check(0o700, 0o644).status, "FAIL")

    def test_no_ssh_directory_passes(self):
        self.assertEqual(self.run_check().status, "PASS")


class UnattendedUpgradesTests(unittest.TestCase):
    def run_check(self, text: str | None):
        path = MISSING if text is None else write_temp(text)
        try:
            with redirect_path(AUTO_UPGRADES, path):
                return ba.check_unattended_upgrades()
        finally:
            if text is not None:
                os.unlink(path)

    def test_enabled_passes(self):
        text = 'APT::Periodic::Update-Package-Lists "1";\nAPT::Periodic::Unattended-Upgrade "1";\n'
        self.assertEqual(self.run_check(text).status, "PASS")

    def test_disabled_fails(self):
        self.assertEqual(self.run_check('APT::Periodic::Unattended-Upgrade "0";\n').status, "FAIL")

    def test_missing_file_warns(self):
        self.assertEqual(self.run_check(None).status, "WARN")


class WeightedScoreTests(unittest.TestCase):
    def run_main(self, statuses):
        scores = {"PASS": 1.0, "WARN": 0.5, "FAIL": 0.0}
        weights = [3.0, 3.0, 2.0, 2.0, 2.0]
        names = [
            "check_ssh_hardening",
            "check_no_telnet_listener",
            "check_time_sync",
            "check_ssh_key_permissions",
            "check_unattended_upgrades",
        ]
        patches = [
            mock.patch.object(
                ba,
                name,
                return_value=ba.CheckResult(f"T{i}", name, weights[i], s, scores[s], "test"),
            )
            for i, (name, s) in enumerate(zip(names, statuses))
        ]
        buffer = io.StringIO()
        for p in patches:
            p.start()
        try:
            with redirect_stdout(buffer):
                code = ba.main()
        finally:
            mock.patch.stopall()
        return code, buffer.getvalue()

    def test_all_pass_scores_100(self):
        code, out = self.run_main(["PASS"] * 5)
        self.assertEqual(code, 0)
        self.assertIn("100.0%", out)

    def test_one_fail_and_one_warn_scores_66_7(self):
        _, out = self.run_main(["FAIL", "PASS", "WARN", "PASS", "PASS"])
        self.assertIn("66.7%", out)


if __name__ == "__main__":
    unittest.main()
