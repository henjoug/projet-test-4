"""Synthetic private-host preflight tests. Never contact Podman or Drive."""
import json
import os
from pathlib import Path
import subprocess
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from channel.host_preflight import (
    build_verified_local_podman_plan, probe_local_rootless_podman,
)
from channel.sandbox_contract import SandboxDenied

ROOTLESS = json.dumps({"host": {"security": {"rootless": True}}})
NONROOTLESS = json.dumps({"host": {"security": {"rootless": False}}})


class LocalPodmanPreflightTests(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {"GITHUB_ACTIONS": "false"}, clear=True)
        self.env.start()
        self.addCleanup(self.env.stop)
        uid = patch("channel.host_preflight.os.geteuid", return_value=1234)
        uid.start()
        self.addCleanup(uid.stop)
        user = patch("channel.host_preflight.pwd.getpwuid", return_value=SimpleNamespace(pw_dir="/home/canal"))
        user.start()
        self.addCleanup(user.stop)
        self.runner = patch("channel.host_preflight.subprocess.run")
        self.run = self.runner.start()
        self.addCleanup(self.runner.stop)
        self.run.return_value = subprocess.CompletedProcess([], 0, ROOTLESS)

    def test_local_probe_uses_fixed_command_and_sanitized_env(self):
        info = probe_local_rootless_podman()
        self.assertIs(info["host"]["security"]["rootless"], True)
        args, kwargs = self.run.call_args
        self.assertEqual(args[0], ("/usr/bin/podman", "--remote=false", "info", "--format=json"))
        self.assertFalse(kwargs.get("shell", False))
        self.assertEqual(kwargs["timeout"], 4)
        self.assertEqual(kwargs["stdin"], subprocess.DEVNULL)
        self.assertEqual(kwargs["env"]["XDG_RUNTIME_DIR"], "/run/user/1234")
        self.assertNotIn("CONTAINER_HOST", kwargs["env"])
        self.assertNotIn("PODMAN_CONNECTION", kwargs["env"])

    def test_remote_environment_never_reaches_probe(self):
        with patch.dict(os.environ, {"CONTAINER_HOST": "ssh://attacker.invalid",
                                     "PODMAN_CONNECTION": "unsafe", "XDG_RUNTIME_DIR": "/run/user/1234"}):
            probe_local_rootless_podman()
            self.assertNotIn("CONTAINER_HOST", self.run.call_args.kwargs["env"])
            self.assertNotIn("PODMAN_CONNECTION", self.run.call_args.kwargs["env"])

    def test_github_actions_denied_before_process(self):
        with patch.dict(os.environ, {"GITHUB_ACTIONS": "true"}):
            with self.assertRaises(SandboxDenied):
                probe_local_rootless_podman()
        self.run.assert_not_called()

    def test_root_host_denied_before_process(self):
        with patch("channel.host_preflight.os.geteuid", return_value=0):
            with self.assertRaises(SandboxDenied):
                probe_local_rootless_podman()
        self.run.assert_not_called()

    def test_ambiguous_runtime_directory_denied(self):
        with patch.dict(os.environ, {"XDG_RUNTIME_DIR": "/tmp/mismatch"}):
            with self.assertRaises(SandboxDenied):
                probe_local_rootless_podman()
        self.run.assert_not_called()

    def test_not_rootless_denied(self):
        self.run.return_value = subprocess.CompletedProcess([], 0, NONROOTLESS)
        with self.assertRaises(SandboxDenied):
            probe_local_rootless_podman()

    def test_exit_failure_denied(self):
        self.run.return_value = subprocess.CompletedProcess([], 125, ROOTLESS)
        with self.assertRaises(SandboxDenied):
            probe_local_rootless_podman()

    def test_malformed_or_oversized_response_denied(self):
        for value in ("not-json", "null", "{}", "x" * 131073):
            with self.subTest(value=value[:12]):
                self.run.return_value = subprocess.CompletedProcess([], 0, value)
                with self.assertRaises(SandboxDenied):
                    probe_local_rootless_podman()

    def test_timeout_denied_without_stderr_leak(self):
        self.run.side_effect = subprocess.TimeoutExpired(cmd=["podman"], timeout=4)
        with self.assertRaisesRegex(SandboxDenied, "^private runtime unavailable$"):
            probe_local_rootless_podman()

    def test_private_plan_consumes_own_probe_only(self):
        with patch("channel.host_preflight.build_rootless_podman_plan", return_value="candidate") as planner:
            result = build_verified_local_podman_plan(
                Path("/private/canal-private-fixture/payload.bin"),
                approved_image="registry.invalid/a@sha256:" + "a" * 64,
            )
        self.assertEqual(result, "candidate")
        self.assertTrue(planner.call_args.kwargs["trusted_host_info"]["host"]["security"]["rootless"])


if __name__ == "__main__":
    unittest.main()
