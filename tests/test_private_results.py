"""Fully synthetic private-result tests: never write a real Drive file."""
import io
import json
import os
import unittest
from unittest.mock import patch

from channel.private_broker import BrokerDenied
from channel.private_results import PrivateDriveResultWriter, PrivateResultFolder


FOLDER_A = "synthetic-folder-a"
FOLDER_B = "synthetic-folder-b"


class FakeOpener:
    def __init__(self):
        self.calls = []
        self.response = None

    def open(self, request, timeout):
        self.calls.append((request, timeout))
        folder = FOLDER_A if FOLDER_A.encode() in request.data else FOLDER_B
        result = self.response
        if result is None:
            result = {
                "id": "synthetic-result-file-1",
                "parents": [folder],
                "mimeType": "application/json",
            }
        return io.BytesIO(result if isinstance(result, bytes)
                          else json.dumps(result).encode("ascii"))


class PrivateResultsTests(unittest.TestCase):
    def setUp(self):
        patcher = patch.dict(os.environ, {"GITHUB_ACTIONS": "false"})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.opener = FakeOpener()
        self.requested_tokens = []

        def provide_token(tenant):
            self.requested_tokens.append(tenant)
            return "synthetic-token-for-" + tenant

        self.writer = PrivateDriveResultWriter({
            "tenant-a": PrivateResultFolder(FOLDER_A),
            "tenant-b": PrivateResultFolder(FOLDER_B),
        }, provide_token, opener=self.opener)

    def test_two_tenants_upload_to_distinct_private_folders(self):
        for tenant, folder in (("tenant-a", FOLDER_A), ("tenant-b", FOLDER_B)):
            self.assertEqual(
                self.writer.publish(tenant, "pass", 3, 0),
                "synthetic-result-file-1",
            )
            request, timeout = self.opener.calls[-1]
            self.assertEqual(timeout, 20)
            self.assertEqual(request.get_method(), "POST")
            self.assertEqual(request.full_url,
                             "https://www.googleapis.com/upload/drive/v3/files"
                             "?uploadType=multipart&fields=id%2Cparents%2CmimeType")
            self.assertIn(folder.encode(), request.data)
            self.assertIn(b'"schema":"canal-result-v1"', request.data)
            self.assertIn(b'"checks_passed":3', request.data)
            self.assertIn(b'"checks_failed":0', request.data)
            self.assertIn(b'"status":"pass"', request.data)
            self.assertNotIn(b"synthetic-token-for", request.data)
            self.assertNotIn(b"stdout", request.data)
            self.assertEqual(request.get_header("Authorization"),
                             "Bearer synthetic-token-for-" + tenant)
        self.assertEqual(self.requested_tokens, ["tenant-a", "tenant-b"])

    def test_unknown_or_malformed_tenant_denied_before_token(self):
        for tenant in ("tenant-c", "../tenant-a", "", None):
            with self.subTest(tenant=tenant), self.assertRaises(BrokerDenied):
                self.writer.publish(tenant, "pass", 1, 0)
        self.assertEqual(self.requested_tokens, [])
        self.assertEqual(self.opener.calls, [])

    def test_result_schema_rejects_unbounded_or_inconsistent_values(self):
        cases = [
            ("pass", 1, 1), ("fail", 1, 0), ("pass", -1, 0),
            ("error", 1.5, 0), ("pass", True, 0),
            ("pass", 1000001, 0), ("other", 0, 0),
        ]
        for status, passed, failed in cases:
            with self.subTest(status=status, passed=passed, failed=failed):
                with self.assertRaises(BrokerDenied):
                    self.writer.publish("tenant-a", status, passed, failed)
        self.assertEqual(self.requested_tokens, [])
        self.assertEqual(self.opener.calls, [])

    def test_github_actions_denied_before_token_or_network(self):
        with patch.dict(os.environ, {"GITHUB_ACTIONS": "true"}):
            with self.assertRaisesRegex(BrokerDenied, "GitHub Actions"):
                self.writer.publish("tenant-a", "pass", 0, 0)
        self.assertEqual(self.requested_tokens, [])
        self.assertEqual(self.opener.calls, [])

    def test_invalid_token_is_denied_without_network(self):
        writer = PrivateDriveResultWriter(
            {"tenant-a": PrivateResultFolder(FOLDER_A)},
            lambda tenant: "bad\r\nsecret",
            opener=self.opener,
        )
        with self.assertRaisesRegex(BrokerDenied, "credentials"):
            writer.publish("tenant-a", "pass", 0, 0)
        self.assertEqual(self.opener.calls, [])

    def test_token_provider_failure_is_redacted(self):
        def unavailable(_):
            raise RuntimeError("synthetic secret must never be logged")
        writer = PrivateDriveResultWriter(
            {"tenant-a": PrivateResultFolder(FOLDER_A)},
            unavailable, opener=self.opener,
        )
        with self.assertRaises(BrokerDenied) as captured:
            writer.publish("tenant-a", "pass", 0, 0)
        self.assertEqual(str(captured.exception), "Drive credentials unavailable")
        self.assertEqual(self.opener.calls, [])

    def test_rejects_response_with_wrong_parent_or_mime_type(self):
        for result in (
            {"id": "synthetic-result-file-1", "parents": [FOLDER_B],
             "mimeType": "application/json"},
            {"id": "synthetic-result-file-1", "parents": [FOLDER_A],
             "mimeType": "text/plain"},
            {"id": "../wrong", "parents": [FOLDER_A],
             "mimeType": "application/json"},
        ):
            with self.subTest(result=result), self.assertRaises(BrokerDenied):
                self.opener.response = result
                self.writer.publish("tenant-a", "pass", 0, 0)

    def test_malformed_or_oversized_response_denied(self):
        for response in (b"not-json", b"x" * 4097):
            with self.subTest(length=len(response)), self.assertRaises(BrokerDenied):
                self.opener.response = response
                self.writer.publish("tenant-a", "pass", 0, 0)

    def test_error_status_has_no_freeform_error_text(self):
        self.writer.publish("tenant-b", "error", 0, 0)
        body = self.opener.calls[-1][0].data
        self.assertIn(b'"status":"error"', body)
        self.assertNotIn(b'"details"', body)
        self.assertNotIn(b'"message"', body)

    def test_invalid_trusted_folder_configuration_is_rejected(self):
        for folder in ("../private", "a", ""):
            with self.subTest(folder=folder), self.assertRaises(ValueError):
                PrivateResultFolder(folder)


if __name__ == "__main__":
    unittest.main()
