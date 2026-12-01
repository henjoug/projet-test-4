"""Fully synthetic tests. Never fetch real Drive contents on GitHub CI."""
import hashlib
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from channel.replay_ledger import SQLiteReplayLedger
from channel.private_broker import (
    BrokerDenied, DriveItem, GoogleDriveReader, PrivateDriveBroker, Tenant, make_ticket,
)

A = b"synthetic payload A\n"
B = b"synthetic payload B\n"
KEY_A = b"synthetic-test-key-A-only-xxxxxxxxxxxxxxxxxxx"
KEY_B = b"synthetic-test-key-B-only-yyyyyyyyyyyyyyyyyyy"


class FakeReader:
    def __init__(self):
        self.reads = []
        self.mapping = {"synthetic_a": A, "synthetic_b": B}

    def read(self, tenant_id, item):
        self.reads.append((tenant_id, item.file_id))
        return self.mapping[item.file_id]


class BrokerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.reader = FakeReader()
        self.entries = {
            "a": DriveItem("synthetic_a", hashlib.sha256(A).hexdigest()),
            "b": DriveItem("synthetic_b", hashlib.sha256(B).hexdigest()),
        }
        self.broker = PrivateDriveBroker({
            "tenant-a": Tenant(KEY_A, {"fixture": self.entries["a"]}),
            "tenant-b": Tenant(KEY_B, {"fixture": self.entries["b"]}),
        }, self.reader, Path(self.tmp.name), clock=lambda: 1000)
        self.counter = 0

    def ticket(self, tenant="tenant-a", key=KEY_A, alias="fixture", expiry=1100):
        self.counter += 1
        return make_ticket(tenant, alias, expiry, "test-nonce-%016d" % self.counter, key)

    def test_valid_a_and_b_are_separate(self):
        for tenant, expected in (("tenant-a", A), ("tenant-b", B)):
            with self.broker.stage(self.ticket(tenant, KEY_A if tenant == "tenant-a" else KEY_B)) as path:
                self.assertEqual(path.read_bytes(), expected)
                self.assertEqual(path.name, "payload.bin")
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertFalse(path.exists())
        self.assertEqual(self.reader.reads, [("tenant-a", "synthetic_a"), ("tenant-b", "synthetic_b")])

    def test_cross_tenant_signature_rejected_before_read(self):
        with self.assertRaises(BrokerDenied):
            with self.broker.stage(self.ticket("tenant-b", KEY_A)):
                pass
        self.assertEqual(self.reader.reads, [])

    def test_unknown_tenant_rejected_before_read(self):
        with self.assertRaises(BrokerDenied):
            with self.broker.stage(self.ticket("unknown", KEY_A)):
                pass
        self.assertEqual(self.reader.reads, [])

    def test_unknown_alias_rejected_before_read(self):
        with self.assertRaises(BrokerDenied):
            with self.broker.stage(self.ticket(alias="unknown")):
                pass
        self.assertEqual(self.reader.reads, [])

    def test_expired_ticket_rejected_before_read(self):
        with self.assertRaises(BrokerDenied):
            with self.broker.stage(self.ticket(expiry=999)):
                pass
        self.assertEqual(self.reader.reads, [])

    def test_far_future_ticket_rejected_before_read(self):
        with self.assertRaises(BrokerDenied):
            with self.broker.stage(self.ticket(expiry=9999)):
                pass
        self.assertEqual(self.reader.reads, [])

    def test_tampered_ticket_rejected_before_read(self):
        token = self.ticket()
        with self.assertRaises(BrokerDenied):
            with self.broker.stage(token[:-1] + ("A" if token[-1] != "A" else "B")):
                pass
        self.assertEqual(self.reader.reads, [])

    def test_replay_rejected_before_second_read(self):
        token = self.ticket()
        with self.broker.stage(token):
            pass
        with self.assertRaises(BrokerDenied):
            with self.broker.stage(token):
                pass
        self.assertEqual(len(self.reader.reads), 1)

    def test_integrity_failure_never_writes_file(self):
        self.reader.mapping["synthetic_a"] = b"modified synthetic data"
        with self.assertRaisesRegex(BrokerDenied, "integrity"):
            with self.broker.stage(self.ticket()):
                pass
        self.assertEqual(list(Path(self.tmp.name).iterdir()), [])

    def test_max_size_failure_never_writes_file(self):
        self.reader.mapping["synthetic_a"] = b"x" * (1024 * 1024 + 1)
        with self.assertRaises(BrokerDenied):
            with self.broker.stage(self.ticket()):
                pass
        self.assertEqual(list(Path(self.tmp.name).iterdir()), [])

    def test_purge_after_caller_exception(self):
        token = self.ticket()
        with self.assertRaisesRegex(RuntimeError, "synthetic failure"):
            with self.broker.stage(token) as path:
                self.assertTrue(path.exists())
                raise RuntimeError("synthetic failure")
        self.assertEqual(list(Path(self.tmp.name).iterdir()), [])

    def test_insecure_private_root_rejected(self):
        os.chmod(self.tmp.name, 0o755)
        with self.assertRaises(ValueError):
            PrivateDriveBroker({"tenant-a": Tenant(KEY_A, {"fixture": self.entries["a"]})},
                               self.reader, Path(self.tmp.name))

    def test_google_drive_adapter_refuses_github_actions_before_token_lookup(self):
        called = []
        reader = GoogleDriveReader(lambda tenant: called.append(tenant) or "secret")
        with patch.dict(os.environ, {"GITHUB_ACTIONS": "true"}):
            with self.assertRaises(BrokerDenied):
                reader.read("tenant-a", self.entries["a"])
        self.assertEqual(called, [])

    def test_ticket_input_validation(self):
        with self.assertRaises(ValueError):
            make_ticket("../tenant", "fixture", 1100, "test-nonce-0123456789", KEY_A)
        with self.assertRaises(ValueError):
            make_ticket("tenant-a", "fixture", 1100, "too-short", KEY_A)

    def test_bounded_intake_refuses_excess_without_reading_drive(self):
        broker = PrivateDriveBroker({
            "tenant-a": Tenant(KEY_A, {"fixture": self.entries["a"]}),
        }, self.reader, Path(self.tmp.name), clock=lambda: 1000,
            max_active_stages=1)
        with broker.stage(self.ticket()) as active:
            self.assertTrue(active.exists())
            with self.assertRaisesRegex(BrokerDenied, "capacity"):
                with broker.stage(self.ticket()):
                    pass
            self.assertEqual(len(self.reader.reads), 1)
        with broker.stage(self.ticket()) as next_stage:
            self.assertEqual(next_stage.read_bytes(), A)
        self.assertEqual(len(self.reader.reads), 2)
        self.assertEqual(list(Path(self.tmp.name).iterdir()), [])

    def test_bounded_intake_slot_released_after_drive_failure(self):
        class FailOnceReader:
            def __init__(self):
                self.calls = 0

            def read(self, tenant_id, item):
                self.calls += 1
                if self.calls == 1:
                    raise BrokerDenied("synthetic Drive failure")
                return A

        reader = FailOnceReader()
        broker = PrivateDriveBroker({
            "tenant-a": Tenant(KEY_A, {"fixture": self.entries["a"]}),
        }, reader, Path(self.tmp.name), clock=lambda: 1000,
            max_active_stages=1)
        with self.assertRaisesRegex(BrokerDenied, "synthetic Drive failure"):
            with broker.stage(self.ticket()):
                pass
        with broker.stage(self.ticket()) as path:
            self.assertEqual(path.read_bytes(), A)
        self.assertEqual(reader.calls, 2)

    def test_bounded_intake_configuration_rejects_invalid_capacity(self):
        for capacity in (0, -1, 33, True, "2"):
            with self.subTest(capacity=capacity), self.assertRaises(ValueError):
                PrivateDriveBroker({
                    "tenant-a": Tenant(KEY_A, {"fixture": self.entries["a"]}),
                }, self.reader, Path(self.tmp.name), max_active_stages=capacity)

    def test_sqlite_ledger_prevents_replay_between_broker_instances(self):
        """Two independent broker instances cannot reuse one signed ticket."""
        ledger_path = Path(self.tmp.name) / "nonces.sqlite"
        first = PrivateDriveBroker({
            "tenant-a": Tenant(KEY_A, {"fixture": self.entries["a"]}),
        }, self.reader, Path(self.tmp.name), clock=lambda: 1000,
            replay_ledger=SQLiteReplayLedger(ledger_path))
        second = PrivateDriveBroker({
            "tenant-a": Tenant(KEY_A, {"fixture": self.entries["a"]}),
        }, self.reader, Path(self.tmp.name), clock=lambda: 1000,
            replay_ledger=SQLiteReplayLedger(ledger_path))
        token = self.ticket()
        with first.stage(token):
            pass
        with self.assertRaises(BrokerDenied):
            with second.stage(token):
                pass
        self.assertEqual(len(self.reader.reads), 1)
        self.assertEqual(ledger_path.stat().st_mode & 0o777, 0o600)

    def test_sqlite_ledger_namespaces_tenants(self):
        ledger = SQLiteReplayLedger(Path(self.tmp.name) / "replay.sqlite")
        self.assertTrue(ledger.claim("tenant-a", "same-nonce-123456", 1100, 1000))
        self.assertTrue(ledger.claim("tenant-b", "same-nonce-123456", 1100, 1000))
        self.assertFalse(ledger.claim("tenant-a", "same-nonce-123456", 1100, 1000))

    def test_sqlite_ledger_expires_and_reuses_nonce(self):
        ledger = SQLiteReplayLedger(Path(self.tmp.name) / "replay.sqlite", max_entries=1)
        self.assertTrue(ledger.claim("tenant-a", "nonce000000000001", 1100, 1000))
        self.assertFalse(ledger.claim("tenant-a", "nonce000000000002", 1100, 1000))
        self.assertTrue(ledger.claim("tenant-a", "nonce000000000002", 1300, 1100))

    def test_sqlite_ledger_refuses_insecure_location(self):
        os.chmod(self.tmp.name, 0o755)
        with self.assertRaises(ValueError):
            SQLiteReplayLedger(Path(self.tmp.name) / "nonces.sqlite")


    def test_per_tenant_quota_preserves_other_tenant_capacity(self):
        broker = PrivateDriveBroker({
            "tenant-a": Tenant(KEY_A, {"fixture": self.entries["a"]}),
            "tenant-b": Tenant(KEY_B, {"fixture": self.entries["b"]}),
        }, self.reader, Path(self.tmp.name), clock=lambda: 1000,
            max_active_stages=2, max_active_stages_per_tenant=1)
        with broker.stage(self.ticket("tenant-a", KEY_A)) as first:
            self.assertEqual(first.read_bytes(), A)
            with self.assertRaisesRegex(BrokerDenied, "tenant intake capacity"):
                with broker.stage(self.ticket("tenant-a", KEY_A)):
                    pass
            self.assertEqual(self.reader.reads, [("tenant-a", "synthetic_a")])
            with broker.stage(self.ticket("tenant-b", KEY_B)) as second:
                self.assertEqual(second.read_bytes(), B)
                self.assertTrue(first.exists())
                self.assertTrue(second.exists())
        with broker.stage(self.ticket("tenant-a", KEY_A)) as recovered:
            self.assertEqual(recovered.read_bytes(), A)
        self.assertEqual(len(self.reader.reads), 3)
        self.assertEqual(list(Path(self.tmp.name).iterdir()), [])

    def test_configured_tenant_limit_allows_two_same_tenant_stages(self):
        broker = PrivateDriveBroker({
            "tenant-a": Tenant(KEY_A, {"fixture": self.entries["a"]}),
        }, self.reader, Path(self.tmp.name), clock=lambda: 1000,
            max_active_stages=2, max_active_stages_per_tenant=2)
        with broker.stage(self.ticket()) as first:
            with broker.stage(self.ticket()) as second:
                self.assertEqual(first.read_bytes(), second.read_bytes())
        self.assertEqual(len(self.reader.reads), 2)
        self.assertEqual(list(Path(self.tmp.name).iterdir()), [])

    def test_invalid_per_tenant_limit_rejected(self):
        for capacity in (0, -1, 3, True, None, "1"):
            with self.subTest(capacity=capacity), self.assertRaises(ValueError):
                PrivateDriveBroker({
                    "tenant-a": Tenant(KEY_A, {"fixture": self.entries["a"]}),
                }, self.reader, Path(self.tmp.name),
                    max_active_stages=2, max_active_stages_per_tenant=capacity)


if __name__ == "__main__":
    unittest.main()
