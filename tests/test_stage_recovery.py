"""Synthetic-only recovery tests; no external Drive, real tenants or hosting."""
import hashlib
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from channel.private_broker import DriveItem, PrivateDriveBroker, Tenant, make_ticket
from channel.stage_recovery import (
    MARKER, PREFIX, RecoveryDenied, recover_abandoned_stages, write_stage_marker,
)


class StageRecoveryTests(unittest.TestCase):
    def setUp(self):
        if os.name != "posix" or not hasattr(os, "O_NOFOLLOW"):
            self.skipTest("private recovery requires POSIX nofollow")
        env = patch.dict(os.environ, {"GITHUB_ACTIONS": "false"})
        env.start()
        self.addCleanup(env.stop)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.root.chmod(0o700)

    def make_stage(self, suffix="orphan", *, aged=True, payload=True):
        directory = self.root / (PREFIX + suffix)
        directory.mkdir(mode=0o700)
        write_stage_marker(directory)
        if payload:
            (directory / "payload.bin").write_bytes(b"synthetic-payload")
            (directory / "payload.bin").chmod(0o600)
        if aged:
            old = time.time() - 7200
            os.utime(directory / MARKER, (old, old))
        return directory

    def run_recovery(self):
        return recover_abandoned_stages(self.root, confirm_exclusive_startup=True)

    def test_exclusive_startup_opt_in_required(self):
        stage = self.make_stage()
        with self.assertRaisesRegex(RecoveryDenied, "exclusive"):
            recover_abandoned_stages(self.root)
        self.assertTrue(stage.exists())

    def test_purges_only_old_marked_stages_and_preserves_other_files(self):
        a = self.make_stage("a")
        b = self.make_stage("b", payload=False)
        young = self.make_stage("young", aged=False)
        unrelated = self.root / "consumer-important.txt"
        unrelated.write_text("synthetic-keep")
        self.assertEqual(self.run_recovery(), 2)
        self.assertFalse(a.exists())
        self.assertFalse(b.exists())
        self.assertTrue(young.exists())
        self.assertEqual(unrelated.read_text(), "synthetic-keep")

    def test_refuses_unmarked_directory_without_deleting_valid_stage(self):
        valid = self.make_stage("a")
        unknown = self.root / (PREFIX + "z")
        unknown.mkdir(mode=0o700)
        (unknown / "payload.bin").write_bytes(b"not-trusted")
        with self.assertRaisesRegex(RecoveryDenied, "unrecognized"):
            self.run_recovery()
        self.assertTrue(valid.exists())
        self.assertTrue(unknown.exists())

    def test_refuses_additional_files(self):
        stage = self.make_stage()
        (stage / "unexpected.txt").write_text("synthetic")
        with self.assertRaisesRegex(RecoveryDenied, "unrecognized"):
            self.run_recovery()
        self.assertTrue(stage.exists())

    def test_refuses_invalid_marker_and_preserves_contents(self):
        stage = self.make_stage()
        (stage / MARKER).write_bytes(b"wrong")
        with self.assertRaisesRegex(RecoveryDenied, "marker"):
            self.run_recovery()
        self.assertTrue(stage.exists())

    def test_refuses_symlink_stage_or_payload(self):
        outside = self.root / "keep.txt"
        outside.write_text("keep")
        stage = self.make_stage()
        (stage / "payload.bin").unlink()
        (stage / "payload.bin").symlink_to(outside)
        with self.assertRaisesRegex(RecoveryDenied, "unsafe stage payload"):
            self.run_recovery()
        self.assertEqual(outside.read_text(), "keep")
        (stage / "payload.bin").unlink()
        stage2 = self.root / (PREFIX + "link")
        stage2.symlink_to(stage, target_is_directory=True)
        with self.assertRaises(RecoveryDenied):
            self.run_recovery()
        self.assertTrue(stage.exists())

    def test_refuses_insecure_private_root(self):
        stage = self.make_stage()
        self.root.chmod(0o755)
        with self.assertRaisesRegex(RecoveryDenied, "owner-only"):
            self.run_recovery()
        self.assertTrue(stage.exists())

    def test_github_actions_refused_even_with_explicit_confirmation(self):
        with patch.dict(os.environ, {"GITHUB_ACTIONS": "true"}):
            with self.assertRaisesRegex(RecoveryDenied, "GitHub Actions"):
                self.run_recovery()

    def test_invalid_bounds_fail_without_cleanup(self):
        stage = self.make_stage()
        for count in (0, True, 1025):
            with self.subTest(count=count), self.assertRaises(ValueError):
                recover_abandoned_stages(self.root, confirm_exclusive_startup=True,
                                         max_candidates=count)
        self.assertTrue(stage.exists())

    def test_broker_marks_active_stage_and_removes_marker_on_normal_exit(self):
        payload = b"fixture-synthetic-only"
        key = b"k" * 32
        item = DriveItem("synthetic-fixture-id", hashlib.sha256(payload).hexdigest())
        class FakeReader:
            def read(self, tenant_id, item):
                return payload
        broker = PrivateDriveBroker(
            {"tenant-a": Tenant(key, {"fixture": item})},
            FakeReader(), self.root, clock=lambda: 1000,
        )
        ticket = make_ticket("tenant-a", "fixture", 1100,
                             "test-nonce-01234567", key)
        with broker.stage(ticket) as path:
            self.assertEqual(path.read_bytes(), payload)
            self.assertEqual((path.parent / MARKER).read_bytes(),
                             b"canal-private-stage-v1\n")
        self.assertEqual(list(self.root.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
