"""Synthetic unit tests only. NO Podman execution and NO Google Drive access."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from channel.sandbox_contract import SandboxDenied, build_rootless_podman_plan
from channel.stage_recovery import MARKER, PREFIX, write_stage_marker

IMAGE = "registry.invalid/canal/verifier@sha256:" + "a" * 64
HOST = {"host": {"security": {"rootless": True}}}


class SandboxContractTests(unittest.TestCase):
    def setUp(self):
        if os.name != "posix" or not hasattr(os, "O_NOFOLLOW"):
            self.skipTest("POSIX only")
        env = patch.dict(os.environ, {"GITHUB_ACTIONS": "false"})
        env.start()
        self.addCleanup(env.stop)
        uid = patch("channel.sandbox_contract.os.geteuid", return_value=os.geteuid() or 1000)
        uid.start()
        self.addCleanup(uid.stop)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        root.chmod(0o700)
        self.stage = root / (PREFIX + "synthetic")
        self.stage.mkdir(mode=0o700)
        write_stage_marker(self.stage)
        self.file = self.stage / "payload.bin"
        self.file.write_bytes(b"synthetic-fixture-only")
        self.file.chmod(0o600)

    def plan(self, **kwargs):
        return build_rootless_podman_plan(
            kwargs.pop("file", self.file),
            approved_image=kwargs.pop("image", IMAGE),
            trusted_host_info=kwargs.pop("info", HOST),
        )

    def test_plan_is_pinned_offline_read_only_and_unprivileged(self):
        plan = self.plan()
        cmd = plan.argv
        self.assertEqual(plan.image_digest, IMAGE)
        self.assertEqual(cmd[:3], ("/usr/bin/podman", "--remote=false", "run"))
        for opt in ("--pull=never", "--network=none", "--read-only",
                    "--cap-drop=all", "--security-opt=no-new-privileges",
                    "--log-driver=none", "--pids-limit=64",
                    "--memory=268435456", "--user=65534:65534"):
            self.assertIn(opt, cmd)
        self.assertTrue(any("readonly=true" in x for x in cmd))
        self.assertEqual(cmd[-1], IMAGE)

    def test_github_actions_always_denied(self):
        with patch.dict(os.environ, {"GITHUB_ACTIONS": "true"}):
            with self.assertRaises(SandboxDenied):
                self.plan()

    def test_unverified_rootless_state_denied(self):
        for info in ({}, {"host": {}}, {"host": {"security": {"rootless": False}}}):
            with self.subTest(info=info), self.assertRaises(SandboxDenied):
                self.plan(info=info)

    def test_root_user_denied(self):
        with patch("channel.sandbox_contract.os.geteuid", return_value=0):
            with self.assertRaises(SandboxDenied):
                self.plan()

    def test_mutable_image_tag_denied(self):
        for image in ("python:latest", "registry.invalid/x@sha256:bad", "", "hello;world"):
            with self.subTest(image=image), self.assertRaises(SandboxDenied):
                self.plan(image=image)

    def test_unmarked_or_modified_stage_denied(self):
        (self.stage / MARKER).write_bytes(b"invalid")
        with self.assertRaises(SandboxDenied):
            self.plan()

    def test_world_accessible_root_or_file_denied(self):
        root = self.stage.parent
        root.chmod(0o755)
        with self.assertRaises(SandboxDenied):
            self.plan()
        root.chmod(0o700)
        self.file.chmod(0o644)
        with self.assertRaises(SandboxDenied):
            self.plan()

    def test_file_symlink_denied(self):
        outside = self.stage.parent / "outside"
        outside.write_bytes(b"keep")
        self.file.unlink()
        self.file.symlink_to(outside)
        with self.assertRaises(SandboxDenied):
            self.plan()
        self.assertEqual(outside.read_bytes(), b"keep")

    def test_stage_must_be_broker_named(self):
        with self.assertRaises(SandboxDenied):
            self.plan(file=self.stage / "another-file.bin")

    def test_missing_payload_denied(self):
        self.file.unlink()
        with self.assertRaises(SandboxDenied):
            self.plan()


if __name__ == "__main__":
    unittest.main()
